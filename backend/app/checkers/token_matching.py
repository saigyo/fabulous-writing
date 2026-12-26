import _sre
import re
import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterable, Sequence
from functools import lru_cache
from re._casefix import _EXTRA_CASES
from typing import Any, NamedTuple, TypeVar

T = TypeVar("T")

_WORD = re.compile(r"\w+|[^\w\s]")


class Word(NamedTuple):
    text: str
    start: int
    end: int


def plain_words(text: str) -> list[Word]:
    return [Word(match.group(), match.start(), match.end()) for match in _WORD.finditer(text)]


def ignore_case(text: str) -> str:
    """One spelling per group of characters that `re.IGNORECASE` treats as equal.

    `str.lower` is not that: the old per-term pattern found "sign in" in a text
    with a dotless i, a sigma in its final form, and "s" for a long s.
    """
    return "".join(map(_same_case, text))


@lru_cache(maxsize=4096)
def _same_case(char: str) -> str:
    lower = _sre.unicode_tolower(ord(char))
    return chr(min((lower, *_EXTRA_CASES.get(lower, ()))))


def _vocab(lower: Callable[[str], str]) -> Any:
    from spacy.attrs import LOWER
    from spacy.vocab import Vocab

    return Vocab(lex_attr_getters={LOWER: lower})


def words_doc(words: Sequence[str], lower: Callable[[str], str] = str.lower) -> Any:
    """On a vocabulary of its own, so that a cached matcher does not collect the words."""
    from spacy.tokens import Doc

    return Doc(_vocab(lower), words=list(words))


class TokenMatchers:
    def __init__(
        self,
        groups: Sequence[tuple[str, Sequence[Sequence[str]]]],
        lower: Callable[[str], str] = str.lower,
    ) -> None:
        from spacy.matcher import PhraseMatcher
        from spacy.tokens import Doc

        self._vocab = _vocab(lower)
        self._matchers = []
        for attr, terms in groups:
            matcher = PhraseMatcher(self._vocab, attr=attr)
            for index, words in enumerate(terms):
                if words:
                    matcher.add(str(index), [Doc(self._vocab, words=list(words))])
            self._matchers.append(matcher)

    def matches(self, group: int, doc: Any) -> list[tuple[int, int, int]]:
        strings = self._vocab.strings
        return sorted(
            (int(strings[match_id]), start, end)
            for match_id, start, end in self._matchers[group](doc)
        )


def without_overlaps(
    hits: Iterable[T], place: Callable[[T], tuple[Hashable, int, int]]
) -> list[T]:
    """Of overlapping hits of one term the first; `place` gives term, start and end."""
    kept = []
    last_end: dict[Hashable, int] = {}
    for hit in hits:
        term, start, end = place(hit)
        if start >= last_end.get(term, 0):
            last_end[term] = end
            kept.append(hit)
    return kept


MAX_OVERLAPPING_WORDS = 10


class PlainMatchers:
    def __init__(self, groups: Sequence[tuple[str, Sequence[str]]]) -> None:
        words = [[plain_words(text) for text in texts] for _, texts in groups]
        self._gaps = [
            [tuple(b.start != a.end for a, b in zip(w, w[1:])) for w in group] for group in words
        ]
        self._tokens = TokenMatchers(
            [
                (attr, [[word.text for word in w] for w in group])
                for (attr, _), group in zip(groups, words)
            ],
            ignore_case,
        )

    def hits(self, text: str) -> list[list[tuple[int, int, int]]]:
        """Per group (term, start, end), sorted; hits of a short term can overlap."""
        words = plain_words(text)
        if not words:
            return [[] for _ in self._gaps]
        doc = words_doc([word.text for word in words], ignore_case)
        spaced = [b.start != a.end for a, b in zip(words, words[1:])]
        result = []
        for group, gaps in enumerate(self._gaps):
            hits = []
            last_end: dict[int, int] = {}
            for term, start, end in self._tokens.matches(group, doc):
                # A long term of one repeated word matches at every position: without
                # this test first, time and memory would be quadratic.
                if end - start > MAX_OVERLAPPING_WORDS and start < last_end.get(term, 0):
                    continue
                if gaps[term] != tuple(spaced[start : end - 1]):
                    continue
                last_end[term] = end
                hits.append((term, words[start].start, words[end - 1].end))
            result.append(hits)
        return result


class MatcherCache:
    def __init__(self, max_terms: int = 50_000) -> None:
        self._max_terms = max_terms
        self._entries: OrderedDict[Hashable, tuple[Any, int]] = OrderedDict()
        self._terms = 0
        self._lock = threading.Lock()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._terms = 0

    def get(self, key: Hashable, terms: int, build: Callable[[], T]) -> T:
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
                return entry[0]
        value = build()
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
                return entry[0]
            self._entries[key] = (value, terms)
            self._terms += terms
            while self._terms > self._max_terms and len(self._entries) > 1:
                _, (_, dropped) = self._entries.popitem(last=False)
                self._terms -= dropped
        return value


MATCHERS = MatcherCache()


def phrase_matches(
    vocab: Any, haystack: Any, needles: Sequence[Any], attr: str
) -> list[tuple[int, int, int]]:
    """(index into needles, start token, end token) for every occurrence, from one PhraseMatcher pass."""
    from spacy.matcher import PhraseMatcher

    matcher = PhraseMatcher(vocab, attr=attr)
    for index, needle in enumerate(needles):
        matcher.add(str(index), [needle])
    return [
        (int(vocab.strings[match_id]), start, end) for match_id, start, end in matcher(haystack)
    ]

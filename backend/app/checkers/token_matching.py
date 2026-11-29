import re
import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Sequence
from typing import Any, NamedTuple, TypeVar

T = TypeVar("T")

_WORD = re.compile(r"\w+|[^\w\s]")


class Word(NamedTuple):
    text: str
    start: int
    end: int


def plain_words(text: str) -> list[Word]:
    return [Word(match.group(), match.start(), match.end()) for match in _WORD.finditer(text)]


def _vocab() -> Any:
    from spacy.attrs import LOWER
    from spacy.vocab import Vocab

    return Vocab(lex_attr_getters={LOWER: str.lower})


class TokenMatchers:
    def __init__(self, groups: Sequence[tuple[str, Sequence[Sequence[str]]]]) -> None:
        from spacy.matcher import PhraseMatcher
        from spacy.tokens import Doc

        self._vocab = _vocab()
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
            ]
        )

    def hits(self, text: str) -> list[list[tuple[int, int, int]]]:
        from spacy.tokens import Doc

        words = plain_words(text)
        if not words:
            return [[] for _ in self._gaps]
        doc = Doc(_vocab(), words=[word.text for word in words])
        result = []
        for group, gaps in enumerate(self._gaps):
            hits = []
            last_end: dict[int, int] = {}
            for term, start, end in self._tokens.matches(group, doc):
                if gaps[term] != tuple(
                    words[i + 1].start != words[i].end for i in range(start, end - 1)
                ):
                    continue
                if start < last_end.get(term, 0):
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

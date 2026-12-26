"""Other spellings of a Japanese word: サーバ for サーバー, 引越し for 引っ越し.

Spec: docs/superpowers/specs/2026-12-26-terminology-t2-2-japanese-spellings-design.md,
section 3.
"""

import re
from collections.abc import Sequence
from typing import Any, NamedTuple

from app.checkers.cjk_compounds import finest_parts

_KATAKANA = re.compile(r"[\u30a1-\u30fa\u30fc\u30fb]+")
# the last one is 々
_KANJI = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3005]")
_LATIN_OR_DIGIT = re.compile(r"[a-z0-9]")


class SpellingHit(NamedTuple):
    term: int
    start: int
    end: int
    text: str
    lemma: str
    inside: bool
    same_form: bool


class _Word(NamedTuple):
    text: str
    lemma: str
    norm: str
    reading: str
    token: int


class _Entry(NamedTuple):
    term: int
    words: tuple[_Word, ...]
    # of the dictionary forms
    readings: tuple[str, ...]


class SpellingIndex:
    """The prepared terms, not changed after it is built."""

    def __init__(self, entries: dict[tuple[str, ...], list[_Entry]], in_units: bool) -> None:
        self.in_units = in_units
        self.lengths = sorted({len(keys) for keys in entries})
        self._entries = {keys: tuple(found) for keys, found in entries.items()}

    def entries(self, keys: tuple[str, ...]) -> tuple[_Entry, ...]:
        return self._entries.get(keys, ())


def spelling_index(pipeline: Any, texts: Sequence[str], *, in_units: bool) -> SpellingIndex:
    entries: dict[tuple[str, ...], list[_Entry]] = {}
    readings: dict[str, str] = {}
    for term, text in enumerate(texts):
        for words in _term_readings(pipeline, text, in_units):
            entry = _Entry(
                term, words, tuple(_dictionary_reading(pipeline, w, readings) for w in words)
            )
            entries.setdefault(tuple(_key(w) for w in words), []).append(entry)
    return SpellingIndex(entries, in_units)


def spelling_hits(pipeline: Any, index: SpellingIndex, doc: Any) -> list[SpellingHit]:
    words = _words(doc, index.in_units)
    keys = [_key(word) for word in words]
    readings: dict[str, str] = {}
    hits = set()
    for start in range(len(words)):
        for length in index.lengths:
            end = start + length
            if end > len(words):
                break
            for entry in index.entries(tuple(keys[start:end])):
                run = words[start:end]
                text, lemma = _joined(run)
                term_text, term_lemma = _joined(entry.words)
                if text.casefold() == term_text.casefold():
                    continue
                if lemma.casefold() == term_lemma.casefold():
                    continue
                if not all(
                    _same_word(pipeline, term_word, reading, word, readings)
                    for term_word, reading, word in zip(entry.words, entry.readings, run)
                ):
                    continue
                first, last = run[0].token, run[-1].token
                begins_inside = start > 0 and words[start - 1].token == first
                ends_inside = end < len(words) and words[end].token == last
                same_form = all(map(_same_form, entry.words, run))
                hits.add(
                    SpellingHit(
                        entry.term,
                        first,
                        last + 1,
                        text,
                        lemma,
                        begins_inside or ends_inside,
                        same_form,
                    )
                )
    return sorted(hits)


def _words(doc: Any, in_units: bool) -> list[_Word]:
    words = []
    for index, token in enumerate(doc):
        parts = finest_parts(doc, index) if in_units else []
        words += [
            _Word(part.surface, part.lemma, part.norm, part.reading, index) for part in parts
        ] or [
            _Word(
                token.text, token.lemma_, token.norm_, "".join(token.morph.get("Reading")), index
            )
        ]
    return words


def _term_readings(pipeline: Any, text: str, in_units: bool) -> list[tuple[_Word, ...]]:
    doc = pipeline.make_doc(text)
    found = [tuple(_words(doc, in_units))]
    # The tokenizer takes nouns such as 読み取り for verb forms when they stand alone.
    if len(doc) and doc[-1].tag_.startswith("動詞"):
        sentence = pipeline.make_doc(text + "が必要だ")
        for token in sentence:
            if token.idx + len(token) == len(text) and token.tag_.startswith("名詞"):
                words = _words(sentence, in_units)
                found.append(tuple(w for w in words if w.token <= token.i))
    return found


def _key(word: _Word) -> str:
    norm = word.norm.casefold()
    if len(norm) > 3 and norm.endswith("ー") and _KATAKANA.fullmatch(norm):
        return norm[:-1]
    return norm


def _joined(words: Sequence[_Word]) -> tuple[str, str]:
    return "".join(w.text for w in words), "".join(w.lemma for w in words)


def _without_long_marks(reading: str) -> str:
    return reading.replace("ー", "")


def _dictionary_reading(pipeline: Any, word: _Word, readings: dict[str, str]) -> str:
    if word.text == word.lemma:
        return _without_long_marks(word.reading)
    if word.lemma not in readings:
        readings[word.lemma] = _without_long_marks(
            "".join(w.reading for w in _words(pipeline.make_doc(word.lemma), False))
        )
    return readings[word.lemma]


def _same_word(
    pipeline: Any, term: _Word, term_reading: str, word: _Word, readings: dict[str, str]
) -> bool:
    """Conditions 2 to 4, on the dictionary forms; condition 1 is the key of the index."""
    a, b = term.lemma.casefold(), word.lemma.casefold()
    if _LATIN_OR_DIGIT.findall(a) != _LATIN_OR_DIGIT.findall(b):
        return False
    if _KATAKANA.fullmatch(a) and _KATAKANA.fullmatch(b):
        return True
    if term_reading != _dictionary_reading(pipeline, word, readings):
        return False
    kanji_a, kanji_b = "".join(_KANJI.findall(a)), "".join(_KANJI.findall(b))
    if kanji_a == a and kanji_b == b:
        return True
    return _occurs_in(kanji_a, kanji_b) or _occurs_in(kanji_b, kanji_a)


def _occurs_in(part: str, whole: str) -> bool:
    """Every character of `part` is in `whole`, in the same order."""
    rest = iter(whole)
    return all(char in rest for char in part)


def _same_form(term: _Word, word: _Word) -> bool:
    if _KATAKANA.fullmatch(term.lemma) and _KATAKANA.fullmatch(word.lemma):
        return True
    return _without_long_marks(term.reading) == _without_long_marks(word.reading)

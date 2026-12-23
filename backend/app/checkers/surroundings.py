import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from functools import cached_property
from typing import NamedTuple

_WORD = re.compile(r"\w+")
_WORD_CHAR = re.compile(r"[^\W_]")


def _is_capitals(text: str) -> bool:
    # "ß" has no usual capital: "STRAßE" is written in capitals.
    return text.replace("ß", "").isupper()


def _has_fixed_spelling(word: str) -> bool:
    letters = [char for char in word if char.isalpha() and char != "ß"]
    return any(c.isupper() for c in letters[1:]) and any(c.islower() for c in letters)


def in_capital_letters(text: str) -> str:
    if any(map(_has_fixed_spelling, _WORD.findall(text))):
        return text
    return text.upper()


def _is_word_char(char: str) -> bool:
    if _WORD_CHAR.match(char):
        return True
    return char != "" and unicodedata.category(char).startswith("M")


def equal_in_capitals(a: str, b: str) -> bool:
    def written(text: str) -> str:
        return text.replace("ẞ", "SS").replace("ß", "SS")

    return written(a) == written(b)


class _Word(NamedTuple):
    start: int
    end: int
    in_capitals: bool


class Surroundings:
    def __init__(self, text: str, addresses: Sequence[tuple[int, int]]) -> None:
        """`addresses` are sorted and do not overlap, as `address_spans` returns them."""
        self._text = text
        self._addresses = addresses

    @cached_property
    def _words(self) -> list[_Word]:
        starts = [start for start, _ in self._addresses]

        def in_address(start: int, end: int) -> bool:
            index = bisect_right(starts, end - 1) - 1
            return index >= 0 and self._addresses[index][1] > start

        return [
            _Word(*match.span(), _is_capitals(match.group()))
            for match in _WORD.finditer(self._text)
            if sum(map(str.isalpha, match.group())) >= 2
            and not _has_fixed_spelling(match.group())
            and not in_address(*match.span())
        ]

    @cached_property
    def _starts(self) -> list[int]:
        return [word.start for word in self._words]

    @cached_property
    def _ends(self) -> list[int]:
        return [word.end for word in self._words]

    @cached_property
    def _line_breaks(self) -> list[int]:
        return [match.start() for match in re.finditer("\n", self._text)]

    def _line(self, position: int) -> int:
        return bisect_left(self._line_breaks, position)

    def in_capitals(self, start: int, end: int, stored: str) -> bool:
        hit = self._text[start:end]
        lettered = any(map(str.isalpha, hit))
        if lettered and not _is_capitals(hit):
            return False
        # An abbreviation or a symbol needs more evidence than a word.
        alone_counts = lettered and not _is_capitals(stored)
        reach = 1 if alone_counts else 2
        left = bisect_right(self._ends, start)
        right = bisect_left(self._starts, end)
        first, last = self._line(start), self._line(end)
        found = [w for w in self._words[max(left - reach, 0) : left] if self._line(w.start) == first]
        found += [w for w in self._words[right : right + reach] if self._line(w.start) == last]
        return all(w.in_capitals for w in found) if found else alone_counts

    def spaced(self, start: int, end: int, suggestion: str) -> str:
        word = _is_word_char
        text = self._text
        if word(suggestion[:1]) and word(text[max(start - 1, 0) : start]) and not word(text[start]):
            suggestion = f" {suggestion}"
        if word(suggestion[-1:]) and word(text[end : end + 1]) and not word(text[end - 1]):
            suggestion = f"{suggestion} "
        return suggestion

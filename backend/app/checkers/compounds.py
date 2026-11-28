from collections.abc import Callable
from typing import Any

LINKING_ELEMENTS: tuple[str, ...] = ("", "s", "es", "n", "en", "e", "er", "ens")

_MIN_WORD_LENGTH = 3


def is_word(dictionary: Any) -> Callable[[str], bool]:
    known: dict[str, bool] = {}

    def word_test(part: str) -> bool:
        if len(part) < _MIN_WORD_LENGTH:
            return False
        if part not in known:
            known[part] = bool(dictionary.lookup(part.capitalize()))
        return known[part]

    return word_test


def _word_before(part: str, word_test: Callable[[str], bool]) -> bool:
    return any(
        word_test(part[: len(part) - len(link)]) for link in LINKING_ELEMENTS if part.endswith(link)
    )


def _word_after(part: str, word_test: Callable[[str], bool]) -> bool:
    return any(word_test(part[len(link) :]) for link in LINKING_ELEMENTS if part.startswith(link))


def is_compound_of(term: str, word: str, word_test: Callable[[str], bool]) -> bool:
    word, term = word.casefold(), term.casefold()
    stems = [(term, False)]
    if term.endswith("e") and len(term) > 4:
        stems.append((term[:-1], True))
    for stem, shortened in stems:
        if word == stem:
            continue
        start = word.find(stem)
        while start != -1:
            before, after = word[:start], word[start + len(stem) :]
            before_word = bool(before) and _word_before(before, word_test)
            after_word = bool(after) and _word_after(after, word_test)
            if (
                (not before or before_word)
                and (not after or after in LINKING_ELEMENTS or after_word)
                and (before_word or after_word)
                and (after_word or not shortened)
            ):
                return True
            start = word.find(stem, start + 1)
    return False

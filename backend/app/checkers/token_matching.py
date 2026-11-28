from collections.abc import Sequence
from typing import Any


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

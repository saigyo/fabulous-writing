"""Terms inside Japanese and Chinese words that the tokenizer keeps as one token."""

import re
from collections.abc import Sequence
from typing import Any, NamedTuple

from app.checkers.token_matching import TokenMatchers, words_doc
from app.core.models import Language

# A run of letters and digits outside the East Asian scripts, or one character.
_CHINESE_UNIT = re.compile(r"[^\W_\u2e80-\U0003ffff]+|.", re.DOTALL)


class Unit(NamedTuple):
    text: str
    token: int


class Match(NamedTuple):
    """The tokens around a hit. Without `inside` they are the term itself, which the
    tokenizer may cut differently on its own."""

    group: int
    term: int
    start: int
    end: int
    inside: bool


def finest_parts(doc: Any, index: int) -> list[Any]:
    """The smallest units of a Japanese token, none where the tokenizer reports no split."""
    # one entry per token: None, or lists of parts, the finest first and possibly empty
    splits = doc.user_data.get("sub_tokens")
    return splits[index][0] if splits and splits[index] else []


def _finest_split(doc: Any, index: int) -> list[str]:
    return [part.surface for part in finest_parts(doc, index)] or [doc[index].text]


def units(doc: Any, language: Language) -> list[Unit]:
    return [
        Unit(part, index)
        for index, token in enumerate(doc)
        for part in (
            _CHINESE_UNIT.findall(token.text)
            if language == Language.ZH
            else _finest_split(doc, index)
        )
    ]


def compound_matchers(
    pipeline: Any, language: Language, exact: Sequence[str], folded: Sequence[str]
) -> TokenMatchers:
    def cut(texts: Sequence[str]) -> list[list[str]]:
        return [[unit.text for unit in units(pipeline.make_doc(t), language)] for t in texts]

    return TokenMatchers([("ORTH", cut(exact)), ("LOWER", cut(folded))])


def compound_matches(matchers: TokenMatchers, doc: Any, language: Language) -> list[Match]:
    cut = units(doc, language)
    unit_doc = words_doc([unit.text for unit in cut])
    found = set()
    for group in (0, 1):
        for term, start, end in matchers.matches(group, unit_doc):
            first, last = cut[start].token, cut[end - 1].token
            begins_inside = start > 0 and cut[start - 1].token == first
            ends_inside = end < len(cut) and cut[end].token == last
            inside = begins_inside or ends_inside
            # Chinese has no finer split to confirm a hit that is not inside one word
            if language == Language.ZH and (first != last or not inside):
                continue
            found.add(Match(group, term, first, last + 1, inside))
    return sorted(found)

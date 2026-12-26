from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.checkers.replacement_en import generate_english, with_article
from app.checkers.replacement_ja import generate_japanese
from app.checkers.term_forms import TERM_FORMS, accepts_pos, head, part_of_speech_of
from app.core.models import Language
from app.services.terminology import ConceptTerm, PartOfSpeech

if TYPE_CHECKING:
    from app.nlp.registry import NlpRegistry


@dataclass(frozen=True)
class Generated:
    text: str
    start: int
    end: int


def article_adjusted(text: str, start: int, end: int, suggestion: str) -> Generated:
    grown = with_article(text, start, suggestion)
    if grown is None:
        return Generated(suggestion, start, end)
    begin, with_its_article = grown
    return Generated(with_its_article, begin, end)


def _part_of_speech(
    replacement: ConceptTerm, head_token: Any, language: Language
) -> PartOfSpeech | None:
    stored = replacement.part_of_speech
    if stored is None or stored == PartOfSpeech.OTHER:
        return part_of_speech_of(head_token.pos_)
    return stored if accepts_pos(stored, head_token.pos_, language) else None


def _with_capital_of(hit_text: str, suggestion: str) -> str:
    if hit_text[:1].isupper() and suggestion[:1].islower():
        return suggestion[0].upper() + suggestion[1:]
    return suggestion


def generate(
    hit: Any,
    replacement: ConceptTerm,
    *,
    text: str,
    language: Language,
    nlp: "NlpRegistry",
    dictionary: Any | None,
    same_word: bool = False,
) -> Generated | None:
    if language not in (Language.EN, Language.JA):
        return None
    span = hit.span
    head_token = head(span, language)
    part = _part_of_speech(replacement, head_token, language)
    if part is None:
        return None
    if language == Language.JA:
        japanese = generate_japanese(hit, replacement, text=text, nlp=nlp, same_word=same_word)
        if japanese is None:
            return None
        suggestion, end = japanese
        return Generated(_with_capital_of(span.text, suggestion), span.start_char, end)
    lone = TERM_FORMS.get(nlp, language, replacement, dictionary).lone
    if lone is None:
        return None
    form = generate_english(head_token, part, lone, dictionary)
    if form is None:
        return None
    return article_adjusted(text, span.start_char, span.end_char, _with_capital_of(span.text, form))

from typing import Any

from app.checkers.term_forms import LoneAnalysis, part_of_speech_of
from app.nlp import english_forms
from app.nlp.dictionaries import STEMS
from app.services.terminology import PartOfSpeech

_FORM_TAGS: dict[PartOfSpeech, frozenset[str]] = {
    PartOfSpeech.NOUN: frozenset({"NNS"}),
    PartOfSpeech.PROPER_NOUN: frozenset({"NNS"}),
    PartOfSpeech.VERB: frozenset({"VBD", "VBN", "VBG", "VBZ"}),
    PartOfSpeech.ADJECTIVE: frozenset({"JJR", "JJS"}),
}

_VOWEL_SOUNDING_EXCEPTIONS = (
    "unic", "unif", "unio", "uniq", "unis", "unit", "univ", "use", "usu", "usa", "uti", "ubi",
    "ura", "uri", "uto", "eu", "one", "once",
)
_SILENT_H = ("hour", "honest", "honor", "honour", "heir")


def _plain(token: str) -> bool:
    return all(char.isalpha() or char == "'" for char in token)


def _reduces_to(
    form: str, head_text: str, part: PartOfSpeech, dictionary: Any | None
) -> bool:
    wanted = head_text.casefold()
    return wanted in english_forms.lemmas(form, part) or (
        dictionary is not None and wanted in STEMS.get(dictionary, form)
    )


def generate_english(
    head_token: Any, part: PartOfSpeech, lone: LoneAnalysis, dictionary: Any | None
) -> str | None:
    tag = "NNS" if head_token.tag_ == "NNPS" else head_token.tag_
    if tag not in _FORM_TAGS.get(part, ()) or not all(map(_plain, lone.tokens)):
        return None
    if len(lone.tokens) > 1 and part_of_speech_of(lone.head_tag) not in _FORM_TAGS:
        return None
    head_text = lone.tokens[lone.head_index]
    form = english_forms.inflect(head_text.lower(), tag)
    if form is None or not _reduces_to(form, head_text, part, dictionary):
        return None
    if head_text[0].isupper():
        form = form[0].upper() + form[1:]
    tokens = list(lone.tokens)
    tokens[lone.head_index] = form
    return "".join(token + space for token, space in zip(tokens, lone.spaces))


def needed_article(word: str) -> str | None:
    if word.isupper():
        return None
    folded = word.lower()
    if folded.startswith(tuple("aeiou")):
        return "a" if folded.startswith(_VOWEL_SOUNDING_EXCEPTIONS) else "an"
    return "an" if folded.startswith(_SILENT_H) else "a"


def _article_before(text: str, start: int) -> tuple[int, str] | None:
    index = start
    while index > 0 and text[index - 1].isspace():
        index -= 1
    if index == start:
        return None
    for article in ("an", "a"):
        begin = index - len(article)
        if (
            begin >= 0
            and text[begin:index].lower() == article
            and (begin == 0 or not (text[begin - 1].isalnum() or text[begin - 1] == "_"))
        ):
            return begin, text[begin:index]
    return None


def with_article(text: str, start: int, suggestion: str) -> tuple[int, str] | None:
    found = _article_before(text, start)
    if found is None:
        return None
    begin, written = found
    needed = needed_article(suggestion.split(maxsplit=1)[0])
    if needed is None or needed == written.lower():
        return None
    if written[0].isupper():
        needed = needed.capitalize()
    return begin, f"{needed} {suggestion}"

from typing import TYPE_CHECKING, Any

from app.checkers.term_forms import TERM_FORMS, LoneAnalysis, part_of_speech_of
from app.core.models import Language
from app.nlp import english_forms
from app.nlp.dictionaries import STEMS
from app.services.terminology import ConceptTerm, PartOfSpeech

if TYPE_CHECKING:
    from app.nlp.registry import NlpRegistry

_VOWEL_SOUNDING_EXCEPTIONS = (
    "unic", "unif", "unio", "uniq", "unis", "unit", "univ", "use", "usu", "usa", "uti", "ubi",
    "ura", "uri", "uto", "eu", "one", "once",
    "unary", "unanim", "uniax", "unidirect", "unidimension", "unilat", "unilingual", "unimodal",
    "unipolar", "unix",
)
# "onerous", "oneiric": not the number.
_ONE_AS_A_VOWEL = ("oner", "onei")
_SILENT_H = ("hour", "honest", "honor", "honour", "heir")


def _reduces_to(
    form: str, head_text: str, part: PartOfSpeech, dictionary: Any | None
) -> bool:
    wanted = head_text.casefold()
    return wanted in english_forms.lemmas(form, part) or (
        dictionary is not None and wanted in STEMS.get(dictionary, form)
    )


def _readable(lone: LoneAnalysis) -> bool:
    if not all(map(english_forms.plain_word, lone.tokens)):
        return False
    return len(lone.tokens) == 1 or part_of_speech_of(lone.head_tag) in english_forms.FORM_TAGS_OF


def _candidate_parts(lone: LoneAnalysis, stored: PartOfSpeech | None) -> list[PartOfSpeech]:
    if stored not in (None, PartOfSpeech.OTHER):
        return [stored]
    lone_part = part_of_speech_of(lone.head_tag)
    if len(lone.tokens) > 1:
        return [lone_part]
    if lone_part not in english_forms.FORM_TAGS_OF:
        return list(english_forms.FORM_TAGS_OF)
    if lone_part != PartOfSpeech.ADJECTIVE:
        return [lone_part]
    # A word on its own is often read as an adjective ("delete", "open").
    word = lone.tokens[lone.head_index]
    return [lone_part] + [
        known for known in (PartOfSpeech.VERB, PartOfSpeech.NOUN) if english_forms.known_as(word, known)
    ]


def can_generate(nlp: "NlpRegistry", term: ConceptTerm, dictionary: Any | None = None) -> bool:
    lone = TERM_FORMS.get(nlp, Language.EN, term, dictionary).lone
    if lone is None or not _readable(lone):
        return False
    return any(
        _form(lone, tag, part, dictionary) is not None
        for part in _candidate_parts(lone, term.part_of_speech)
        for tag in english_forms.FORM_TAGS_OF.get(part, ())
    )


def generate_english(
    head_token: Any, part: PartOfSpeech, lone: LoneAnalysis, dictionary: Any | None
) -> str | None:
    tag = "NNS" if head_token.tag_ == "NNPS" else head_token.tag_
    if tag not in english_forms.FORM_TAGS_OF.get(part, ()) or not _readable(lone):
        return None
    written = _form(lone, tag, part, dictionary)
    if written is None:
        return None
    tokens = list(lone.tokens)
    tokens[lone.head_index] = written
    return "".join(token + space for token, space in zip(tokens, lone.spaces))


def _form(lone: LoneAnalysis, tag: str, part: PartOfSpeech, dictionary: Any | None) -> str | None:
    head_text = lone.tokens[lone.head_index]
    form = english_forms.inflect(head_text.lower(), tag)
    if form is not None and tag == "NNS" and english_forms.plural_may_be_the_lemma(head_text):
        form = _counted_or_not(head_text.lower(), form, dictionary)
    if form is None or not _reduces_to(form, head_text, part, dictionary):
        return None
    return _in_the_spelling_of(head_text, form)


def _counted_or_not(lemma: str, plural: str, dictionary: Any | None) -> str | None:
    # The library lists "information" and "part" alike as their own plurals;
    # the spelling dictionary knows "parts" but not "informations".
    if dictionary is None:
        return None
    return plural if dictionary.lookup(plural) else lemma


def _in_the_spelling_of(head_text: str, form: str) -> str | None:
    if form.startswith(head_text.lower()):
        return head_text + form[len(head_text) :]
    if any(char.isupper() for char in head_text[1:]):
        return None
    return form[0].upper() + form[1:] if head_text[0].isupper() else form


def needed_article(word: str) -> str | None:
    if not word[:1].isalpha() or word.isupper() or word[1:2] in ("", "-"):
        return None
    folded = word.lower()
    if folded.startswith(tuple("aeiou")):
        consonant = folded.startswith(_VOWEL_SOUNDING_EXCEPTIONS) and not folded.startswith(_ONE_AS_A_VOWEL)
        return "a" if consonant else "an"
    return "an" if folded.startswith(_SILENT_H) else "a"


def _article_before(text: str, start: int) -> tuple[int, str, str] | None:
    index = start
    while index > 0 and text[index - 1] in " \t":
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
            return begin, text[begin:index], text[index:start]
    return None


def with_article(text: str, start: int, suggestion: str) -> tuple[int, str] | None:
    found = _article_before(text, start)
    if found is None:
        return None
    begin, written, gap = found
    needed = needed_article(suggestion.split(maxsplit=1)[0])
    if needed is None or needed == written.lower():
        return None
    if written[0].isupper():
        needed = needed.capitalize()
    return begin, f"{needed}{gap}{suggestion}"

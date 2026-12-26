from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.checkers import replacement_en, replacement_ja
from app.checkers.term_forms import (
    INFLECTION_LANGUAGES,
    LoneAnalysis,
    analyse_lone,
    part_of_speech_of,
    stem_dictionary,
)
from app.checkers.terminology import CJK_LANGUAGES, COMPOUND_LANGUAGES, find_term
from app.core.models import Language
from app.nlp.dictionaries import hunspell
from app.services.terminology import (
    MAX_TERM_CONTEXT,
    MAX_TERM_TEXT,
    ConceptTerm,
    PartOfSpeech,
    ProcessStatus,
    UsageStatus,
)

if TYPE_CHECKING:
    from app.nlp.registry import NlpRegistry

# Measured on tests/data/lone_reading_*.json: German 84 %, Italian 90 % (spec 8.3).
LONE_READING_LANGUAGES: frozenset[Language] = frozenset()

_WORD_LIST_LANGUAGES = frozenset({Language.EN, Language.FR, Language.ES})
_KNOWN_LANGUAGES = frozenset({Language.EN, Language.JA})
_WORD_LIST_PARTS = {
    "noun": PartOfSpeech.NOUN,
    "verb": PartOfSpeech.VERB,
    "adj": PartOfSpeech.ADJECTIVE,
    "adv": PartOfSpeech.ADVERB,
}
_DICTIONARY_PARTS = frozenset(_WORD_LIST_PARTS.values())


class TermCheckRequest(BaseModel):
    language: Language
    text: str = Field(min_length=1, max_length=MAX_TERM_TEXT)
    part_of_speech: PartOfSpeech | None = None
    context: str = Field(default="", max_length=MAX_TERM_CONTEXT)
    usage_status: UsageStatus
    match_inflections: bool = False
    match_compounds: bool = False
    match_spellings: bool = False

    @field_validator("text")
    @classmethod
    def _text_is_visible(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a term needs at least one visible character")
        return value


class Recognised(BaseModel):
    part_of_speech: PartOfSpeech
    source: Literal["dictionary", "example", "phrase"]


class ExampleResult(BaseModel):
    found: bool
    matched: str = ""
    part_of_speech: PartOfSpeech | None = None
    base_form: str = ""
    spelling: str = ""


class TermCheckResult(BaseModel):
    recognised: list[Recognised]
    known: bool | None
    base_form: str | None
    example: ExampleResult | None
    needs_example: bool
    inflections: Literal["supported", "no_model", "unsupported"]
    compounds: Literal["supported", "no_dictionary", "unsupported"]
    spellings: Literal["supported", "no_model", "unsupported"]
    replacement: Literal["generated", "base_form"] | None = None


_word_lists: dict[tuple[Language, str | None], dict[PartOfSpeech, frozenset[str]]] = {}


def _word_lists_of(
    pipeline: Any, nlp: "NlpRegistry", language: Language
) -> dict[PartOfSpeech, frozenset[str]]:
    key = (language, nlp.model_name(language.value))
    if key not in _word_lists:
        from spacy.strings import hash_string

        table = pipeline.get_pipe("lemmatizer").lookups.get_table("lemma_index")
        _word_lists[key] = {
            part: frozenset(table[hash_string(name)])
            for name, part in _WORD_LIST_PARTS.items()
            if hash_string(name) in table
        }
    return _word_lists[key]


def _changed(base: str, text: str) -> str | None:
    return base if base != text.casefold() else None


def _from_word_lists(
    pipeline: Any, nlp: "NlpRegistry", language: Language, text: str, lone: LoneAnalysis
) -> tuple[list[PartOfSpeech], str | None]:
    lists = _word_lists_of(pipeline, nlp, language)
    word = text.lower()
    parts = [part for part, words in lists.items() if word in words]
    if parts:
        return parts, None
    base = lone.base_forms[0]
    return [], base if any(base in words for words in lists.values()) else None


def _advice(
    nlp: "NlpRegistry", language: Language, text: str
) -> tuple[list[Recognised], bool | None, str | None]:
    lone = analyse_lone(nlp, language, text)
    if lone is None:
        return [], None, None
    pipeline = nlp.get(language.value)
    reading = part_of_speech_of(lone.head_tag)
    if len(lone.base_forms) > 1:
        return [Recognised(part_of_speech=reading, source="phrase")], None, None
    if language in _WORD_LIST_LANGUAGES:
        parts, base = _from_word_lists(pipeline, nlp, language, text, lone)
        known = bool(parts) or base is not None
    elif language == Language.JA:
        morphemes = pipeline.tokenizer.tokenizer.tokenize(text)
        known = len(morphemes) == 1 and not morphemes[0].is_oov()
        part = PartOfSpeech.NOUN if reading == PartOfSpeech.PROPER_NOUN else reading
        parts = [part] if known and part in _DICTIONARY_PARTS else []
        base = _changed(lone.base_forms[0], text)
    elif language in LONE_READING_LANGUAGES:
        phrase = [Recognised(part_of_speech=reading, source="phrase")]
        return phrase, None, _changed(lone.base_forms[0], text)
    else:
        return [], None, None
    recognised = [Recognised(part_of_speech=part, source="dictionary") for part in parts]
    return recognised, known if language in _KNOWN_LANGUAGES else None, base


def _draft(request: TermCheckRequest) -> ConceptTerm:
    return ConceptTerm(
        id=0,
        uid="",
        text=request.text,
        usage_status=request.usage_status,
        process_status=ProcessStatus.CANDIDATE,
        context=request.context,
        part_of_speech=request.part_of_speech,
        match_inflections=True,
        match_compounds=True,
        match_spellings=True,
    )


def _replacement(
    request: TermCheckRequest, nlp: "NlpRegistry", dictionaries_dir: Path | None
) -> Literal["generated", "base_form"] | None:
    if request.usage_status not in (UsageStatus.PREFERRED, UsageStatus.ADMITTED):
        return None
    if request.language == Language.EN:
        can = replacement_en.can_generate(nlp, _draft(request), stem_dictionary(Language.EN, dictionaries_dir))
    elif request.language == Language.JA:
        can = replacement_ja.can_generate(nlp, request.text, request.part_of_speech)
    else:
        return None
    return "generated" if can else "base_form"


def _example(
    request: TermCheckRequest, nlp: "NlpRegistry", dictionaries_dir: Path | None
) -> ExampleResult | None:
    if not request.context:
        return None
    hits = find_term(
        request.context, request.language, _draft(request), nlp=nlp, dictionaries_dir=dictionaries_dir
    )
    if not hits:
        return ExampleResult(found=False)
    hit = hits[0]
    return ExampleResult(
        found=True,
        matched=hit.text,
        part_of_speech=hit.part_of_speech,
        base_form=hit.base_form,
        spelling=hit.spelling,
    )


def check_term(
    request: TermCheckRequest, *, nlp: "NlpRegistry", dictionaries_dir: Path | None
) -> TermCheckResult:
    language = request.language
    example = _example(request, nlp, dictionaries_dir)
    if language not in INFLECTION_LANGUAGES:
        inflections = "unsupported"
    elif nlp.get(language.value) is None:
        inflections = "no_model"
    else:
        inflections = "supported"
    if language not in COMPOUND_LANGUAGES:
        compounds = "unsupported"
    elif language not in CJK_LANGUAGES and hunspell("de", dictionaries_dir) is None:
        compounds = "no_dictionary"
    else:
        compounds = "supported"
    if language != Language.JA:
        spellings = "unsupported"
    elif nlp.get(language.value) is None:
        spellings = "no_model"
    else:
        spellings = "supported"
    if language == Language.ZH:
        return TermCheckResult(
            recognised=[],
            known=None,
            base_form=None,
            example=example,
            needs_example=False,
            inflections=inflections,
            compounds=compounds,
            spellings=spellings,
        )
    advice, known, base = _advice(nlp, language, request.text)
    found = (
        [Recognised(part_of_speech=example.part_of_speech, source="example")]
        if example is not None and example.part_of_speech is not None
        else []
    )
    recognised = found + advice
    return TermCheckResult(
        recognised=recognised,
        known=known,
        base_form=base,
        example=example,
        needs_example=not any(entry.source in ("dictionary", "example") for entry in recognised),
        inflections=inflections,
        compounds=compounds,
        spellings=spellings,
        replacement=_replacement(request, nlp, dictionaries_dir),
    )

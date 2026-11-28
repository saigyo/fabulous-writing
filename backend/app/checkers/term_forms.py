import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.checkers.token_matching import phrase_matches
from app.core.models import Language
from app.services.terminology import ConceptTerm, PartOfSpeech

if TYPE_CHECKING:
    from app.nlp.registry import NlpRegistry

INFLECTION_LANGUAGES: frozenset[Language] = frozenset(
    {Language.EN, Language.DE, Language.FR, Language.ES, Language.IT, Language.JA}
)

MAX_TERM_TEXT = 200
MAX_TERM_CONTEXT = 1000

POS_TAGS: dict[PartOfSpeech, frozenset[str]] = {
    PartOfSpeech.NOUN: frozenset({"NOUN", "PROPN"}),
    PartOfSpeech.PROPER_NOUN: frozenset({"NOUN", "PROPN"}),
    PartOfSpeech.VERB: frozenset({"VERB", "AUX"}),
    PartOfSpeech.ADJECTIVE: frozenset({"ADJ"}),
    PartOfSpeech.ADVERB: frozenset({"ADV"}),
}

_PART_OF_SPEECH = {
    "NOUN": PartOfSpeech.NOUN,
    "PROPN": PartOfSpeech.PROPER_NOUN,
    "VERB": PartOfSpeech.VERB,
    "AUX": PartOfSpeech.VERB,
    "ADJ": PartOfSpeech.ADJECTIVE,
    "ADV": PartOfSpeech.ADVERB,
}


def accepts_pos(part_of_speech: PartOfSpeech | None, tag: str, language: Language) -> bool:
    if part_of_speech is None or part_of_speech == PartOfSpeech.OTHER:
        return True
    if part_of_speech == PartOfSpeech.ADJECTIVE and language == Language.DE and tag == "ADV":
        # The German pipeline tags a predicative adjective as an adverb.
        return True
    return tag in POS_TAGS[part_of_speech]


def part_of_speech_of(tag: str) -> PartOfSpeech:
    return _PART_OF_SPEECH.get(tag, PartOfSpeech.OTHER)


def head(span: Any, language: Language) -> Any:
    return span[-1] if language == Language.JA else span.root


def base_form(token: Any) -> str:
    # The German pipeline gives every punctuation token the lemma "--".
    if not token.lemma_ or not any(char.isalnum() for char in token.text):
        return token.text.casefold()
    return token.lemma_.casefold()


def _analyse(nlp: "NlpRegistry", language: Language, text: str) -> Any | None:
    if language == Language.JA:
        pipeline = nlp.get(language.value)
        return pipeline.make_doc(text) if pipeline is not None else None
    return nlp.analyze(text, language.value)


@dataclass(frozen=True)
class LoneAnalysis:
    base_forms: tuple[str, ...]
    head_tag: str


def analyse_lone(nlp: "NlpRegistry", language: Language, text: str) -> LoneAnalysis | None:
    doc = _analyse(nlp, language, text)
    if doc is None:
        return None
    return LoneAnalysis(tuple(map(base_form, doc)), head(doc[:], language).pos_)


@dataclass(frozen=True)
class TermForms:
    sequences: tuple[tuple[str, ...], ...]
    needles: tuple[Any, ...]


_NO_FORMS = TermForms((), ())


def _example_forms(
    nlp: "NlpRegistry", language: Language, pipeline: Any, term: ConceptTerm
) -> tuple[str, ...] | None:
    if not term.context:
        return None
    analysed = _analyse(nlp, language, term.context)
    if analysed is None:
        return None
    written = pipeline.make_doc(term.text)
    matches = phrase_matches(pipeline.vocab, analysed, [written], "LOWER")
    if not matches:
        return None
    _, start, end = min(matches, key=lambda match: match[1])
    return tuple(map(base_form, analysed[start:end]))


def compute_term_forms(nlp: "NlpRegistry", language: Language, term: ConceptTerm) -> TermForms:
    pipeline = nlp.get(language.value)
    if pipeline is None:
        return _NO_FORMS
    from spacy.tokens import Doc

    candidates = [tuple(token.text.casefold() for token in pipeline.make_doc(term.text))]
    lone = (
        analyse_lone(nlp, language, term.text) if len(term.text) <= MAX_TERM_TEXT else None
    )
    if lone is not None and accepts_pos(term.part_of_speech, lone.head_tag, language):
        candidates.append(lone.base_forms)
    example = (
        _example_forms(nlp, language, pipeline, term)
        if len(term.context) <= MAX_TERM_CONTEXT
        else None
    )
    if example is not None:
        candidates.append(example)
    sequences = tuple(dict.fromkeys(candidates))
    needles = tuple(Doc(pipeline.vocab, words=list(sequence)) for sequence in sequences)
    return TermForms(sequences, needles)


class TermFormsCache:
    def __init__(self, max_entries: int = 10_000) -> None:
        self._max_entries = max_entries
        self._entries: OrderedDict[tuple, TermForms] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def get(self, nlp: "NlpRegistry", language: Language, term: ConceptTerm) -> TermForms:
        key = (
            language,
            nlp.model_name(language.value),
            term.text,
            term.context,
            term.part_of_speech,
        )
        with self._lock:
            forms = self._entries.get(key)
            if forms is not None:
                self._entries.move_to_end(key)
                return forms
        forms = compute_term_forms(nlp, language, term)
        with self._lock:
            self._entries[key] = forms
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
        return forms


TERM_FORMS = TermFormsCache()

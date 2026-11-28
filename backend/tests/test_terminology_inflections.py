import pytest

from app.checkers.term_forms import TermFormsCache
from app.checkers.terminology import TerminologyChecker
from app.core.models import Finding, Language, Severity
from app.nlp.analysis import TextAnalysis
from app.nlp.registry import NlpRegistry
from app.services.terminology import (
    ConceptTerm,
    PartOfSpeech,
    ProcessStatus,
    TermInput,
    TerminologyStore,
    UsageStatus,
)
from tests.terminology_helpers import add_concept

P, D, F = UsageStatus.PREFERRED, UsageStatus.DEPRECATED, UsageStatus.FORBIDDEN
DE, ES = Language.DE, Language.ES


@pytest.fixture
def store(db) -> TerminologyStore:
    return TerminologyStore(db)


def domain(store: TerminologyStore, name: str = "Dev") -> int:
    return store.create_domain(name, owner_id=None).id


def term(text: str, usage: UsageStatus = F, **fields) -> TermInput:
    return TermInput(text=text, usage_status=usage, **fields)


def inflected(text: str, **fields) -> TermInput:
    return term(text, match_inflections=True, **fields)


def check(
    store: TerminologyStore, domain_id: int, text: str, language: Language, nlp
) -> list[Finding]:
    return TerminologyChecker(store, nlp=nlp).check(text, language, domain_id, owner_id=1)


def texts(findings: list[Finding]) -> list[str]:
    return [f.span.text for f in findings]


@pytest.mark.parametrize(
    ("language", "forbidden", "preferred", "text", "expected"),
    [
        (Language.EN, "file", "document", "We opened two files.", ["files"]),
        (Language.EN, "part of speech", "word class", "All parts of speech are listed.",
         ["parts of speech"]),
        (Language.EN, "log in", "sign in", "She logged in yesterday.", ["logged in"]),
        (DE, "Datei", "Dokument", "Wir prüfen die Dateien.", ["Dateien"]),
        (DE, "virtuelle Maschine", "VM", "Wir starten die virtuellen Maschinen.",
         ["virtuellen Maschinen"]),
        (Language.FR, "machine virtuelle", "VM", "Nous lançons des machines virtuelles.",
         ["machines virtuelles"]),
        (ES, "correo electrónico", "mensaje", "Envíe los correos electrónicos.",
         ["correos electrónicos"]),
        (Language.IT, "applicazione", "app", "Abbiamo due applicazioni.", ["applicazioni"]),
        (Language.JA, "読み込む", "ロードする", "設定を読み込みました。", ["読み込み"]),
        (Language.JA, "美しい", "きれい", "データが美しくなかった。", ["美しく"]),
    ],
)
def test_inflected_forms_are_found(
    store, nlp_registry, language, forbidden, preferred, text, expected
):
    d = domain(store)
    add_concept(store, d, language=language, terms=[term(preferred, P), inflected(forbidden)])
    assert texts(check(store, d, text, language, nlp_registry)) == expected


def test_switch_off_finds_nothing(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Dokument", P), term("Datei")])
    assert check(store, d, "Wir prüfen die Dateien.", DE, nlp_registry) == []


@pytest.mark.parametrize(("usage", "severity"), [(F, Severity.ERROR), (D, Severity.WARNING)])
def test_message_severity_and_flag(store, nlp_registry, usage, severity):
    d = domain(store)
    concept = add_concept(store, d, language=DE, terms=[
        term("Dokument", P), term("Datei", usage, match_inflections=True),
    ])
    uid = next(t.uid for t in concept.sections[0].terms if t.text == "Datei")
    (finding,) = check(store, d, "Wir prüfen die Dateien.", DE, nlp_registry)
    assert finding.message == "Use 'Dokument' instead of 'Dateien'."
    assert finding.severity == severity
    assert finding.suggestions == ["Dokument"]
    assert finding.suggestions_base_form is True
    assert finding.rule_id == f"terminology.{uid}"


def test_base_form_hit_is_left_to_the_exact_pass(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Dokument", P), inflected("Datei")])
    (finding,) = check(store, d, "Die Datei fehlt.", DE, nlp_registry)
    assert finding.span.text == "Datei"
    assert finding.suggestions_base_form is False


def test_uninflected_hit_is_not_flagged(store, nlp_registry):
    d = domain(store)
    add_concept(
        store, d, language=DE,
        terms=[term("Fehler", P), inflected("bug", case_sensitive=True)],
    )
    (finding,) = check(store, d, "Bug tritt auf.", DE, nlp_registry)
    assert finding.span.text == "Bug"
    assert finding.suggestions_base_form is False


def test_sharp_s_is_matched(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Weg", P), inflected("Straße")])
    assert texts(check(store, d, "Wir kennen die Straßen.", DE, nlp_registry)) == ["Straßen"]


def test_no_suggestion_no_flag(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[inflected("Datei")])
    (finding,) = check(store, d, "Wir prüfen die Dateien.", DE, nlp_registry)
    assert finding.span.text == "Dateien"
    assert finding.suggestions == []
    assert finding.suggestions_base_form is False


def test_candidate_and_preferred_terms_are_not_matched(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[
        inflected("Dokument", usage=P),
        inflected("Datei", process_status=ProcessStatus.CANDIDATE),
    ])
    assert check(store, d, "Wir prüfen die Dateien und die Dokumente.", DE, nlp_registry) == []


def test_span_survives_irregular_whitespace(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Dokument", P), inflected("Datei")])
    text = "Erstens:  \n\n🙂 Wir prüfen   die Dateien."
    (finding,) = check(store, d, text, DE, nlp_registry)
    assert finding.span.text == "Dateien"
    assert text[finding.span.start:finding.span.end] == "Dateien"


def test_missing_model_keeps_exact_matching(store):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Dokument", P), inflected("Datei")])
    missing = NlpRegistry({"de": "xx_bogus_model"})
    findings = check(store, d, "Die Datei und die Dateien.", DE, missing)
    assert [(f.span.text, f.span.start) for f in findings] == [("Datei", 4)]


def test_symbol_terms_do_not_break_the_pass(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[
        term("Sprache", P), inflected("C++"), inflected("a.b"), inflected("(x)"),
    ])
    findings = check(store, d, "Wir nutzen C++ und a.b und (x).", DE, nlp_registry)
    assert texts(findings) == ["C++", "a.b", "(x)"]
    assert check(store, d, "Wir nutzen a, x, b.", DE, nlp_registry) == []


class CountingRegistry:
    def __init__(self, inner: NlpRegistry) -> None:
        self.inner = inner
        self.analyze_calls = 0

    def get(self, language: str):
        return self.inner.get(language)

    def model_name(self, language: str) -> str | None:
        return self.inner.model_name(language)

    def analyze(self, text: str, language: str):
        self.analyze_calls += 1
        return self.inner.analyze(text, language)


def test_no_analysis_without_qualifying_term(store, nlp_registry):
    text = "Wir prüfen die Dateien."
    first, second = domain(store, "One"), domain(store, "Two")
    add_concept(store, first, language=DE, terms=[term("Dokument", P), term("Datei")])
    checker = TerminologyChecker(store, nlp=nlp_registry)

    counting = CountingRegistry(nlp_registry)
    checker.check(text, DE, first, owner_id=1, analysis=TextAnalysis(counting, text, DE))
    assert counting.analyze_calls == 0

    add_concept(store, second, language=DE, terms=[term("Dokument", P), inflected("Datei")])
    counting = CountingRegistry(nlp_registry)
    analysis = TextAnalysis(counting, text, DE)
    for domain_id in (first, second):
        checker.check(text, DE, domain_id, owner_id=1, analysis=analysis)
    assert counting.analyze_calls == 1


def test_japanese_requests_no_analysis(store, nlp_registry):
    text = "設定を読み込みました。"
    d = domain(store)
    add_concept(store, d, language=Language.JA, terms=[term("ロードする", P), inflected("読み込む")])
    counting = CountingRegistry(nlp_registry)
    findings = TerminologyChecker(store, nlp=nlp_registry).check(
        text, Language.JA, d, owner_id=1, analysis=TextAnalysis(counting, text, Language.JA)
    )
    assert texts(findings) == ["読み込み"]
    assert counting.analyze_calls == 0


def test_lone_reading_of_another_part_of_speech_is_dropped(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=ES, terms=[
        term("saldo", P), inflected("cuenta", part_of_speech=PartOfSpeech.NOUN),
    ])
    findings = check(store, d, "Las cuentas están bloqueadas.", ES, nlp_registry)
    assert texts(findings) == ["cuentas"]
    assert check(store, d, "Contamos los archivos.", ES, nlp_registry) == []


@pytest.mark.parametrize(
    ("context", "expected"), [("Abrimos los archivos.", ["archivo"]), ("", [])]
)
def test_example_sentence_supplies_base_forms(store, nlp_registry, context, expected):
    d = domain(store)
    add_concept(store, d, language=ES, terms=[
        term("ficheros", P),
        inflected("archivos", part_of_speech=PartOfSpeech.NOUN, context=context),
    ])
    findings = check(store, d, "El archivo está abierto.", ES, nlp_registry)
    assert texts(findings) == expected
    assert not any(f.suggestions_base_form for f in findings)


def _concept_term(index: int, text: str) -> ConceptTerm:
    return ConceptTerm(
        id=index, uid=f"u{index}", text=text, usage_status=F,
        process_status=ProcessStatus.ACTIVE, match_inflections=True,
    )


def test_cache_is_bounded(nlp_registry):
    cache = TermFormsCache(max_entries=2)
    counting = CountingRegistry(nlp_registry)
    first, second, third = (
        _concept_term(i, text) for i, text in enumerate(("Datei", "Ordner", "Laufwerk"))
    )
    for concept_term in (first, second, third):
        assert cache.get(counting, DE, concept_term).needles
    assert len(cache) == 2
    assert counting.analyze_calls == 3
    cache.get(counting, DE, third)
    assert counting.analyze_calls == 3
    cache.get(counting, DE, first)
    assert counting.analyze_calls == 4
    cache.get(counting, DE, third)
    cache.get(counting, DE, second)
    cache.get(counting, DE, third)
    assert counting.analyze_calls == 5

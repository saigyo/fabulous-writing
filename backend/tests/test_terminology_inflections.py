from pathlib import Path
from types import SimpleNamespace

import pytest

from app.checkers.term_forms import TermForms, TermFormsCache
from app.checkers.terminology import TerminologyChecker, _base_form_hits
from app.core.models import Finding, Language, Severity
from app.nlp.analysis import TextAnalysis
from app.nlp.registry import NlpRegistry
from app.services.terminology import (
    MAX_TERM_TEXT,
    ConceptTerm,
    PartOfSpeech,
    ProcessStatus,
    TermInput,
    TerminologyStore,
    UsageStatus,
)
from tests.terminology_helpers import add_concept, overwrite

P, D, F = UsageStatus.PREFERRED, UsageStatus.DEPRECATED, UsageStatus.FORBIDDEN
DE, ES = Language.DE, Language.ES
DICTIONARIES = Path(__file__).parent.parent / "dictionaries"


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
    store: TerminologyStore,
    domain_id: int,
    text: str,
    language: Language,
    nlp,
    dictionaries_dir: Path | None = None,
) -> list[Finding]:
    checker = TerminologyChecker(store, nlp=nlp, dictionaries_dir=dictionaries_dir)
    return checker.check(text, language, domain_id, owner_id=1)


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
        self.analysed: list[str] = []

    def get(self, language: str):
        return self.inner.get(language)

    def model_name(self, language: str) -> str | None:
        return self.inner.model_name(language)

    def analyze(self, text: str, language: str):
        self.analyze_calls += 1
        self.analysed.append(text)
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


def test_long_example_is_not_analysed(store, db, nlp_registry):
    context = "Wir prüfen die Dateien. " * 50_000
    assert len(context) > 1_000_000
    d = domain(store)
    added = add_concept(store, d, language=DE, terms=[term("Dokument", P), inflected("Datei")])
    overwrite(db, "concept_terms", added.sections[0].terms[1].id, context=context)
    counting = CountingRegistry(nlp_registry)
    text = "Die Datei und die Dateien."
    findings = TerminologyChecker(store, nlp=counting).check(text, DE, d, owner_id=1)
    assert texts(findings) == ["Datei", "Dateien"]
    assert context not in counting.analysed


def test_long_term_text_is_not_analysed_alone(store, db, nlp_registry):
    long_text = " ".join(["Datei"] * 60)
    assert len(long_text) > MAX_TERM_TEXT
    d = domain(store)
    added = add_concept(store, d, language=DE, terms=[term("Dokument", P), inflected("Datei")])
    overwrite(db, "concept_terms", added.sections[0].terms[1].id, text=long_text)
    counting = CountingRegistry(nlp_registry)
    findings = TerminologyChecker(store, nlp=counting).check(
        "Wir prüfen die Dateien.", DE, d, owner_id=1
    )
    assert findings == []
    assert long_text not in counting.analysed
    long_text_hit = TerminologyChecker(store, nlp=counting).check(
        f"Hier steht {long_text} wirklich.", DE, d, owner_id=1
    )
    assert len(long_text_hit) == 1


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


def test_chinese_requests_no_analysis(store, nlp_registry):
    text = "我们检查文件。"
    d = domain(store)
    add_concept(store, d, language=Language.ZH, terms=[term("文档", P), inflected("文件")])
    counting = CountingRegistry(nlp_registry)
    TerminologyChecker(store, nlp=nlp_registry).check(
        text, Language.ZH, d, owner_id=1, analysis=TextAnalysis(counting, text, Language.ZH)
    )
    assert counting.analyze_calls == 0


@pytest.mark.parametrize(
    ("part_of_speech", "expected"),
    [(PartOfSpeech.NOUN, ["読み込み中"]), (PartOfSpeech.VERB, [])],
)
def test_japanese_head_is_the_last_token(store, nlp_registry, part_of_speech, expected):
    # The tokenizer reads 読み込み中 as 読み込み (verb) + 中 (noun): only the last decides.
    d = domain(store)
    add_concept(
        store, d, language=Language.JA,
        terms=[term("ロード中", P), inflected("読み込む中", part_of_speech=part_of_speech)],
    )
    findings = check(store, d, "いま読み込み中です。", Language.JA, nlp_registry)
    assert texts(findings) == expected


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
        assert cache.get(counting, DE, concept_term).sequences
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


@pytest.mark.parametrize(
    ("part_of_speech", "expected_filed", "expected_files"),
    [
        (PartOfSpeech.NOUN, [], ["files"]),
        (None, ["filed"], ["files"]),
        (PartOfSpeech.OTHER, ["filed"], ["files"]),
    ],
)
def test_part_of_speech_limits_hits(
    store, nlp_registry, part_of_speech, expected_filed, expected_files
):
    d = domain(store)
    add_concept(
        store, d, language=Language.EN,
        terms=[term("document", P), inflected("file", part_of_speech=part_of_speech)],
    )
    filed = check(store, d, "She filed the report.", Language.EN, nlp_registry)
    files = check(store, d, "She lost the files.", Language.EN, nlp_registry)
    assert texts(filed) == expected_filed
    assert texts(files) == expected_files


def test_german_adjective_accepts_adverb_tag(store, nlp_registry):
    d = domain(store)
    add_concept(
        store, d, language=DE,
        terms=[term("abgeschlossen", P), inflected("fertig", part_of_speech=PartOfSpeech.ADJECTIVE)],
    )
    assert texts(check(store, d, "Das ist fertiger als gedacht.", DE, nlp_registry)) == ["fertiger"]
    assert texts(check(store, d, "Wir lesen die fertigen Berichte.", DE, nlp_registry)) == [
        "fertigen"
    ]


def test_head_of_a_multi_word_hit_decides(store, nlp_registry):
    d = domain(store)
    add_concept(
        store, d, language=Language.EN,
        terms=[term("sign in", P), inflected("log in", part_of_speech=PartOfSpeech.VERB)],
    )
    assert texts(check(store, d, "She logged in.", Language.EN, nlp_registry)) == ["logged in"]


@pytest.mark.parametrize(
    ("written", "text", "expected"),
    [
        ("Bug", "Wir beheben die Bugs.", ["Bugs"]),
        ("Bug", "wir beheben die bugs", []),
        ("bug", "Bugs treten auf.", ["Bugs"]),
        ("bug", "Die Bugs treten auf.", []),
    ],
)
def test_case_sensitive_term(store, nlp_registry, written, text, expected):
    d = domain(store)
    add_concept(
        store, d, language=DE,
        terms=[term("Fehler", P), inflected(written, case_sensitive=True)],
    )
    assert texts(check(store, d, text, DE, nlp_registry)) == expected


def test_accepted_wording_is_not_reported(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Information", P), inflected("Datum")])
    assert texts(check(store, d, "Die Daten fehlen.", DE, nlp_registry)) == ["Daten"]
    add_concept(store, d, language=DE, terms=[term("Daten", P)])
    assert check(store, d, "Die Daten fehlen.", DE, nlp_registry) == []


@pytest.mark.parametrize(("case_sensitive", "expected"), [(True, ["Daten"]), (False, [])])
def test_accepted_wording_respects_case_sensitivity(
    store, nlp_registry, case_sensitive, expected
):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Information", P), inflected("Datum")])
    add_concept(store, d, language=DE, terms=[term("daten", P, case_sensitive=case_sensitive)])
    assert texts(check(store, d, "Die Daten fehlen.", DE, nlp_registry)) == expected


def test_exact_hit_of_another_term_wins(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Dokument", P), inflected("Datei")])
    add_concept(store, d, language=DE, terms=[term("Unterlagen", P), term("Dateien")])
    (finding,) = check(store, d, "Die Dateien fehlen.", DE, nlp_registry)
    assert finding.rule_id == f"terminology.{_uid(store, d, 'Dateien')}"
    assert finding.span.text == "Dateien"
    assert finding.suggestions == ["Unterlagen"]


def test_error_beats_warning_across_passes(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Unterlagen", P), term("Dateien", D)])
    add_concept(store, d, language=DE, terms=[term("Dokument", P), inflected("Datei")])
    (finding,) = check(store, d, "Die Dateien fehlen.", DE, nlp_registry)
    assert finding.severity == Severity.ERROR
    assert finding.suggestions == ["Dokument"]


def test_two_base_form_hits_of_equal_severity_are_kept(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("VM", P), inflected("virtuelle Maschine")])
    add_concept(store, d, language=DE, terms=[term("Gerät", P), inflected("Maschine")])
    findings = check(store, d, "Wir starten die virtuellen Maschinen.", DE, nlp_registry)
    assert sorted(texts(findings)) == ["Maschinen", "virtuellen Maschinen"]


def _uid(store: TerminologyStore, domain_id: int, text: str) -> str:
    sections = store.list_sections(domain_id, owner_id=1, language=DE)
    return next(t.uid for s in sections for t in s.terms if t.text == text)


def test_same_term_higher_rank_yields_to_lower_rank_even_if_that_is_dropped():
    from app.checkers.terminology import _resolve_overlaps
    from app.core.models import Category, Source, Span

    def finding(rule_id: str, severity: Severity, start: int, end: int) -> Finding:
        return Finding(
            category=Category.TERMINOLOGY, severity=severity, source=Source.TERMINOLOGY,
            rule_id=rule_id, message="m", span=Span(start=start, end=end, text="x" * (end - start)),
        )

    exact = finding("a", Severity.WARNING, 0, 5)
    base_form = finding("a", Severity.WARNING, 3, 8)
    other = finding("b", Severity.ERROR, 0, 2)
    assert _resolve_overlaps([(exact, 0), (base_form, 1), (other, 0)], []) == [other]


DICTIONARY_ROWS = [
    ("löschen", PartOfSpeech.VERB, "Lösche die Datei.", ["Lösche"]),
    ("löschen", PartOfSpeech.VERB, "Du löschst die Datei.", ["löschst"]),
    ("löschen", PartOfSpeech.VERB, "Er hat die Datei gelöscht.", ["gelöscht"]),
    ("entfernen", PartOfSpeech.VERB, "Entferne den Aufkleber mit dem Messer.", ["Entferne"]),
    ("entfernen", PartOfSpeech.VERB, "Du entfernst den Aufkleber.", ["entfernst"]),
    ("speichern", None, "Sie speichert die Daten.", ["speichert"]),
    ("speichern", None, "Sie speicherten die Daten.", ["speicherten"]),
    ("Handy", PartOfSpeech.NOUN, "Die Handys sind neu.", ["Handys"]),
    ("Vertrag", PartOfSpeech.NOUN, "Wir sprechen von den Verträgen.", ["Verträgen"]),
]


@pytest.mark.parametrize(("forbidden", "part_of_speech", "text", "expected"), DICTIONARY_ROWS)
def test_dictionary_stems_are_base_forms(
    store, nlp_registry, forbidden, part_of_speech, text, expected
):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[
        term("Ersatz", P), inflected(forbidden, part_of_speech=part_of_speech),
    ])
    findings = check(store, d, text, DE, nlp_registry, DICTIONARIES)
    assert texts(findings) == expected
    assert all(f.suggestions_base_form for f in findings)


@pytest.mark.parametrize(
    ("text", "expected"), [("Lösche die Datei.", []), ("Er hat die Datei gelöscht.", ["gelöscht"])]
)
def test_without_dictionary_the_pipeline_is_the_only_source(
    store, nlp_registry, tmp_path, text, expected
):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[
        term("entfernen", P), inflected("löschen", part_of_speech=PartOfSpeech.VERB),
    ])
    assert texts(check(store, d, text, DE, nlp_registry, tmp_path)) == expected


@pytest.mark.parametrize(
    ("language", "forbidden", "part_of_speech", "text"),
    [
        (DE, "Datei", PartOfSpeech.VERB, "Wir prüfen die Dateien."),
        (Language.EN, "file", PartOfSpeech.NOUN, "She filed the report."),
    ],
)
def test_part_of_speech_limit_holds_where_the_pipeline_matches(
    store, nlp_registry, language, forbidden, part_of_speech, text
):
    d = domain(store)
    add_concept(store, d, language=language, terms=[
        term("Ersatz", P), inflected(forbidden, part_of_speech=part_of_speech),
    ])
    assert check(store, d, text, language, nlp_registry, DICTIONARIES) == []


def test_switch_off_is_not_matched_through_the_dictionary(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("entfernen", P), term("löschen")])
    assert check(store, d, "Lösche die Datei.", DE, nlp_registry, DICTIONARIES) == []


@pytest.mark.parametrize(
    ("language", "forbidden", "text", "expected"),
    [
        (Language.FR, "sauvegarder", "Il sauvegarde le document.", ["sauvegarde"]),
        (ES, "enviar", "Ellos envían los correos.", ["envían"]),
        (Language.IT, "eliminare", "Elimina il documento.", ["Elimina"]),
    ],
)
def test_dictionary_finds_what_the_pipeline_misses(
    store, nlp_registry, language, forbidden, text, expected
):
    d = domain(store)
    add_concept(store, d, language=language, terms=[
        term("sostituto", P), inflected(forbidden, part_of_speech=PartOfSpeech.VERB),
    ])
    assert check(store, d, text, language, nlp_registry) == []
    assert texts(check(store, d, text, language, nlp_registry, DICTIONARIES)) == expected


@pytest.mark.parametrize(
    ("language", "forbidden", "text"),
    [
        (ES, "guardar", "Tú guardas el texto."),  # tagged NOUN
        (Language.IT, "salvare", "Lei salva il testo."),  # tagged ADJ
    ],
)
def test_accepted_loss_dictionary_hit_with_a_wrong_tag(
    store, nlp_registry, language, forbidden, text
):
    d = domain(store)
    add_concept(store, d, language=language, terms=[
        term("sostituto", P), inflected(forbidden, part_of_speech=PartOfSpeech.VERB),
    ])
    assert check(store, d, text, language, nlp_registry, DICTIONARIES) == []


@pytest.mark.parametrize(
    ("language", "forbidden", "text", "expected"),
    [
        (Language.FR, "supprimer", "Supprime le fichier.", ["Supprime"]),  # tagged NOUN
        (Language.FR, "enregistrer", "Enregistre le document.", ["Enregistre"]),  # NOUN
        (ES, "eliminar", "Elimina el archivo.", ["Elimina"]),  # tagged PROPN
        (Language.IT, "salvare", "Salvate i file.", ["Salvate"]),  # tagged ADV
    ],
)
def test_dictionary_hit_at_a_sentence_start_skips_the_part_of_speech(
    store, nlp_registry, language, forbidden, text, expected
):
    d = domain(store)
    add_concept(store, d, language=language, terms=[
        term("sostituto", P), inflected(forbidden, part_of_speech=PartOfSpeech.VERB),
    ])
    assert check(store, d, text, language, nlp_registry) == []
    assert texts(check(store, d, text, language, nlp_registry, DICTIONARIES)) == expected


def test_accepted_false_hit_dictionary_stem_at_a_sentence_start_outside_german(
    store, nlp_registry
):
    d = domain(store)
    add_concept(store, d, language=Language.FR, terms=[term("garder", P), inflected("taire")])
    text = "Tu supprimes les fichiers."
    assert texts(check(store, d, text, Language.FR, nlp_registry, DICTIONARIES)) == ["Tu"]


@pytest.mark.parametrize(
    ("forbidden", "part_of_speech", "text"),
    [
        ("leiten", PartOfSpeech.VERB, "Die Leitung ist neu."),
        ("leiten", PartOfSpeech.VERB, "Wir prüfen die Leitung."),
        ("einstellen", PartOfSpeech.VERB, "Die Einstellungen fehlen."),
        ("bauen", None, "Die Bauten sind alt."),
        ("Band", PartOfSpeech.NOUN, "Sie banden das Seil."),
    ],
)
def test_german_derivation_of_another_case_is_not_a_hit(
    store, nlp_registry, forbidden, part_of_speech, text
):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[
        term("Ersatz", P), inflected(forbidden, part_of_speech=part_of_speech),
    ])
    assert check(store, d, text, DE, nlp_registry, DICTIONARIES) == []


def test_accepted_false_hit_derivation_at_a_sentence_start(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[
        term("führen", P), inflected("leiten", part_of_speech=PartOfSpeech.VERB),
    ])
    text = "Leitung ist wichtig."
    assert texts(check(store, d, text, DE, nlp_registry, DICTIONARIES)) == ["Leitung"]


@pytest.mark.parametrize(
    ("language", "forbidden", "part_of_speech", "text"),
    [
        (Language.FR, "donner", None, "Nous enregistrons les données."),
        (Language.FR, "taire", None, "Alors tu supprimes les fichiers."),
        (ES, "archivar", None, "Borra el archivo."),
        (Language.IT, "testare", None, "Lei salva il testo."),
        (Language.IT, "testare", PartOfSpeech.VERB, "Lei salva il testo."),
        (Language.IT, "documentare", None, "Il documento è pronto."),
        (Language.EN, "leave", None, "The leaves are green."),
    ],
)
def test_dictionary_hit_needs_the_part_of_speech_of_the_term(
    store, nlp_registry, language, forbidden, part_of_speech, text
):
    d = domain(store)
    add_concept(store, d, language=language, terms=[
        term("sostituto", P), inflected(forbidden, part_of_speech=part_of_speech),
    ])
    assert check(store, d, text, language, nlp_registry, DICTIONARIES) == []


def test_dictionary_hit_without_lone_analysis_is_rejected(nlp_registry):
    from dataclasses import replace

    from app.checkers.terminology import _dictionary_hit_ok

    text = "Il sauvegarde le document."
    doc = nlp_registry.analyze(text, "fr")
    forms = TermForms((("sauvegarder",),), ("sauvegarder",), PartOfSpeech.VERB)
    hit = next(_base_form_hits(
        doc, Language.FR, [_concept_term(0, "sauvegarder")], nlp_registry,
        dictionary=_fr_dictionary(), term_forms=lambda *_: forms,
    ))
    assert hit.via_dictionary and _dictionary_hit_ok(hit, text, Language.FR)
    without_lone = hit._replace(forms=replace(forms, lone_part=None))
    assert not _dictionary_hit_ok(without_lone, text, Language.FR)
    read_as_other = hit._replace(forms=replace(forms, lone_part=PartOfSpeech.OTHER))
    assert not _dictionary_hit_ok(read_as_other, text, Language.FR)


def _fr_dictionary():
    from app.nlp.dictionaries import hunspell

    return hunspell("fr", DICTIONARIES)


def test_a_span_matched_by_two_sequences_is_one_hit(nlp_registry):
    doc = nlp_registry.analyze("Lösche die Datei.", "de")
    forms = TermForms((("löschen",), ("lösche",)), ("Lösche",), PartOfSpeech.NOUN)
    hits = list(_base_form_hits(
        doc, DE, [_concept_term(0, "Lösche")], nlp_registry,
        dictionary=_dictionary(), term_forms=lambda *_: forms,
    ))
    assert [(hit.span.text, hit.sequence, hit.via_dictionary) for hit in hits] == [
        ("Lösche", ("lösche",), False)
    ]


def _dictionary():
    from app.nlp.dictionaries import hunspell

    return hunspell("de", DICTIONARIES)


class CountingDictionary:
    def __init__(self, fail: bool = False) -> None:
        self.lookups: list[str] = []
        self.lookuper = self
        self.aff = SimpleNamespace(ICONV=None)
        self.fail = fail

    def good_forms(self, word: str, **_):
        self.lookups.append(word)
        if self.fail:
            raise IndexError(word)
        return iter(())


def test_word_cache_is_bounded():
    from app.nlp.dictionaries import StemCache

    cache = StemCache(max_entries=2)
    dictionary = CountingDictionary()
    for word in ("eins", "zwei", "drei"):
        cache.get(dictionary, word)
    assert len(cache) == 2
    assert len(dictionary.lookups) == 3
    cache.get(dictionary, "drei")
    assert len(dictionary.lookups) == 3
    cache.get(dictionary, "eins")
    assert len(dictionary.lookups) == 4


def test_word_cache_looks_up_the_lower_cased_form_too():
    from app.nlp.dictionaries import StemCache

    dictionary = CountingDictionary()
    StemCache().get(dictionary, "Handys")
    assert dictionary.lookups == ["Handys", "handys"]


def test_failing_lookup_gives_no_stems():
    from app.nlp.dictionaries import StemCache

    assert StemCache().get(CountingDictionary(fail=True), "Lösche") == frozenset()


def test_long_term_text_is_not_stemmed(nlp_registry):
    from app.checkers.term_forms import compute_term_forms

    long_text = " ".join(["Datei"] * 60)
    dictionary = CountingDictionary()
    compute_term_forms(nlp_registry, DE, _concept_term(0, long_text), dictionary)
    assert dictionary.lookups == []
    compute_term_forms(nlp_registry, DE, _concept_term(1, "Dateien"), dictionary)
    assert dictionary.lookups == ["Dateien", "dateien"]


@pytest.mark.parametrize(
    ("code", "word", "expected"),
    [("de", "Einstellungen", {"einstellen"}), ("fr", "I", {"i"}), ("it", "E", {"e"})],
)
def test_stems_come_from_affix_forms_as_written_and_lower_cased(code, word, expected):
    from app.nlp.dictionaries import StemCache, hunspell

    assert StemCache().get(hunspell(code, DICTIONARIES), word) == expected


def test_stems_of_the_term_are_a_sequence(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Smartphone", P), inflected("Handys")])
    (finding,) = check(store, d, "Das Handy ist neu.", DE, nlp_registry, DICTIONARIES)
    assert finding.span.text == "Handy"
    assert finding.suggestions_base_form is False
    assert check(store, d, "Das Handy ist neu.", DE, nlp_registry) == []


@pytest.mark.parametrize(
    ("text", "added"), [("Handys", ("handy",)), ("entfernten", None), ("Zzzqx", None)]
)
def test_a_term_gets_a_stem_sequence_only_from_exactly_one_stem(nlp_registry, text, added):
    from app.checkers.term_forms import compute_term_forms

    concept_term = _concept_term(0, text)
    plain = compute_term_forms(nlp_registry, DE, concept_term).sequences
    stemmed = compute_term_forms(nlp_registry, DE, concept_term, _dictionary()).sequences
    assert stemmed == (plain if added is None else (*plain, added))


def test_long_word_is_not_looked_up_or_cached():
    from app.nlp.dictionaries import MAX_LOOKUP_WORD, StemCache

    cache = StemCache()
    dictionary = CountingDictionary()
    assert cache.get(dictionary, "A" * (MAX_LOOKUP_WORD + 1)) == frozenset()
    assert (dictionary.lookups, len(cache)) == ([], 0)
    cache.get(dictionary, "A" * MAX_LOOKUP_WORD)
    assert (len(dictionary.lookups), len(cache)) == (2, 1)


def test_input_conversion_of_the_dictionary_applies():
    from app.nlp.dictionaries import StemCache, hunspell

    french = hunspell("fr", DICTIONARIES)
    assert StemCache().get(french, "aujourd’hui") == {"aujourd'hui"}


class CountingForms(frozenset):
    operations = [0]

    def __contains__(self, element) -> bool:
        CountingForms.operations[0] += 1
        return super().__contains__(element)

    def __iter__(self):
        CountingForms.operations[0] += 1
        return super().__iter__()


def _shared_first_word_hits(nlp_registry, monkeypatch, count: int):
    from app.checkers import terminology

    original = terminology.base_forms
    monkeypatch.setattr(
        terminology, "base_forms", lambda token, d: CountingForms(original(token, d))
    )
    doc = nlp_registry.analyze(" ".join(["the cat sat"] * 300) + " the zork7", "en")
    terms = [_concept_term(index, f"the zork{index}") for index in range(count)]
    forms = {t.uid: TermForms((("the", t.text[4:]),), ("the", t.text[4:]), None) for t in terms}
    CountingForms.operations[0] = 0
    hits = list(_base_form_hits(
        doc, Language.EN, terms, nlp_registry, None, lambda *a: forms[a[2].uid]
    ))
    return [hit.span.text for hit in hits], CountingForms.operations[0]


def test_work_per_token_does_not_grow_with_terms_that_share_a_first_word(
    nlp_registry, monkeypatch
):
    few_hits, few = _shared_first_word_hits(nlp_registry, monkeypatch, 10)
    many_hits, many = _shared_first_word_hits(nlp_registry, monkeypatch, 2_000)
    assert few_hits == many_hits == ["the zork7"]
    assert many < 2 * few

import json
from pathlib import Path

import pytest

from app.checkers.compounds import is_compound_of, is_word
from app.checkers import terminology
from app.checkers.terminology import TerminologyChecker, _compound_hits
from app.checkers.token_matching import MATCHERS
from app.core.models import Finding, Language, Severity
from app.nlp.analysis import TextAnalysis
from app.nlp.dictionaries import hunspell
from app.nlp.registry import NlpRegistry
from app.services.terminology import (
    ConceptTerm,
    ProcessStatus,
    TermInput,
    TerminologyStore,
    UsageStatus,
)
from tests.terminology_helpers import add_concept

P, D, F = UsageStatus.PREFERRED, UsageStatus.DEPRECATED, UsageStatus.FORBIDDEN
DE, EN, JA, ZH = Language.DE, Language.EN, Language.JA, Language.ZH
DICTIONARIES = Path(__file__).parent.parent / "dictionaries"
PAIRS = json.loads((Path(__file__).parent / "data" / "compound_pairs.json").read_text("utf-8"))


@pytest.fixture
def store(db) -> TerminologyStore:
    return TerminologyStore(db)


def domain(store: TerminologyStore, name: str = "Dev") -> int:
    return store.create_domain(name, owner_id=None).id


def term(text: str, usage: UsageStatus = F, **fields) -> TermInput:
    return TermInput(text=text, usage_status=usage, **fields)


def compound(text: str, usage: UsageStatus = F, **fields) -> TermInput:
    return term(text, usage, match_compounds=True, **fields)


def check(
    store: TerminologyStore,
    domain_id: int,
    text: str,
    language: Language = DE,
    nlp=None,
    dictionaries_dir: Path | None = DICTIONARIES,
) -> list[Finding]:
    checker = TerminologyChecker(store, nlp=nlp, dictionaries_dir=dictionaries_dir)
    return checker.check(text, language, domain_id, owner_id=1)


def texts(findings: list[Finding]) -> list[str]:
    return [f.span.text for f in findings]


def test_rule_on_the_measured_pairs():
    word_test = is_word(hunspell("de", DICTIONARIES))
    wrong = [
        (p["term"], p["word"])
        for p in PAIRS
        if is_compound_of(p["term"], p["word"], word_test) != p["rule"]
    ]
    assert wrong == []
    assert sum(p["rule"] != p["compound"] for p in PAIRS) == 7


def test_compound_finding(store):
    d = domain(store)
    add_concept(
        store,
        d,
        language=DE,
        definition="Tragbares Telefon.",
        terms=[
            term("Mobiltelefon", P),
            compound("Handy", status_reason="Umgangssprache."),
        ],
    )
    [finding] = check(store, d, "Der Handyvertrag läuft aus.")
    assert finding.span.text == "Handyvertrag"
    assert (finding.span.start, finding.span.end) == (4, 16)
    assert finding.message == (
        "'Handyvertrag' contains 'Handy'. Use 'Mobiltelefon' instead. "
        "Umgangssprache. Tragbares Telefon."
    )
    assert finding.suggestions == []
    assert finding.suggestions_base_form is False
    assert finding.severity == Severity.ERROR
    assert finding.rule_id.startswith("terminology.")

    other = domain(store, "Other")
    add_concept(store, other, language=DE, terms=[compound("Handy")])
    [bare] = check(store, other, "Der Handyvertrag läuft aus.")
    assert bare.message == "'Handyvertrag' contains 'Handy'."


def test_hyphen_parts_are_candidates(store):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[compound("Handy")])
    assert texts(check(store, d, "Der Premium-Handyvertrag.")) == ["Handyvertrag"]
    assert texts(check(store, d, "Der Handy-Vertrag.")) == ["Handy"]


@pytest.mark.parametrize(
    ("forbidden", "text", "expected"),
    [
        ("Speicher", "Die Arbeitsspeicherverwaltung ist neu.", ["Arbeitsspeicherverwaltung"]),
        ("Datei", "Die Konfigurationsdateien fehlen.", ["Konfigurationsdateien"]),
    ],
)
def test_middle_part_and_inflected_compound(store, forbidden, text, expected):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[compound(forbidden)])
    assert texts(check(store, d, text)) == expected


def test_plain_inflection_is_not_a_compound(store):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[compound("Datei")])
    assert check(store, d, "Wir prüfen die Dateien.") == []


def test_switch_off_finds_no_compound(store):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Handy")])
    assert check(store, d, "Der Handyvertrag läuft aus.") == []


@pytest.mark.parametrize(
    ("language", "forbidden", "text"),
    [
        (EN, "phone", "The phonebook is old."),
        (DE, "virtuelle Maschine", "Die virtuelle Maschinenverwaltung."),
        (DE, "Web-Server", "Der Web-Serverraum."),
    ],
)
def test_language_and_shape_limit_the_pass(store, language, forbidden, text):
    d = domain(store)
    add_concept(store, d, language=language, terms=[compound(forbidden)])
    assert check(store, d, text, language) == []


def test_accepted_compound_is_not_reported(store):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[compound("Handy")])
    add_concept(store, d, language=DE, terms=[term("Handyvertrag", P)])
    assert check(store, d, "Der Handyvertrag läuft aus.") == []
    assert texts(check(store, d, "Der Handyvertrag und das Handyspiel.")) == ["Handyspiel"]


def test_both_switches_give_one_finding(store, nlp_registry):
    d = domain(store)
    add_concept(
        store,
        d,
        language=DE,
        terms=[term("Dokument", P), compound("Datei", match_inflections=True)],
    )
    findings = check(store, d, "Die Konfigurationsdateien fehlen.", nlp=nlp_registry)
    assert texts(findings) == ["Konfigurationsdateien"]


def test_exact_hit_of_another_term_hides_the_compound_hit(store):
    text = "Der Handyvertrag läuft aus."
    d = domain(store)
    add_concept(store, d, language=DE, terms=[term("Handyvertrag")])
    add_concept(store, d, language=DE, terms=[compound("Handy")])
    [finding] = check(store, d, text)
    assert "'Handyvertrag' is forbidden" in finding.message

    other = domain(store, "Other")
    add_concept(store, other, language=DE, terms=[term("Handyvertrag", D)])
    add_concept(store, other, language=DE, terms=[compound("Handy")])
    [finding] = check(store, other, text)
    assert finding.severity == Severity.ERROR
    assert finding.message == "'Handyvertrag' contains 'Handy'."


def test_missing_dictionary_skips_the_pass(store, tmp_path):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[compound("Handy")])
    assert check(store, d, "Der Handyvertrag.", dictionaries_dir=tmp_path) == []
    assert check(store, d, "Der Handyvertrag.", dictionaries_dir=None) == []


def test_symbol_terms_do_not_break_the_pass(store):
    d = domain(store)
    add_concept(
        store, d, language=DE, terms=[compound("C++"), compound("a.b"), compound("(x)")]
    )
    switched_off = domain(store, "Off")
    add_concept(store, switched_off, language=DE, terms=[term("C++"), term("a.b"), term("(x)")])
    text = "Wir nutzen C++ und a.b und (x)."
    assert texts(check(store, d, text)) == texts(check(store, switched_off, text))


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


@pytest.mark.parametrize(
    ("language", "forbidden", "text", "word"),
    [
        (DE, "Handy", "Der Handyvertrag läuft aus.", "Handyvertrag"),
        (JA, "委員会", "選挙管理委員会が発表した。", "選挙管理委員会"),
        (ZH, "经理", "请联系总经理。", "总经理"),
    ],
)
def test_compound_pass_requests_no_analysis(store, nlp_registry, language, forbidden, text, word):
    d = domain(store)
    add_concept(store, d, language=language, terms=[compound(forbidden)])
    counting = CountingRegistry(nlp_registry)
    findings = TerminologyChecker(
        store, nlp=counting, dictionaries_dir=DICTIONARIES
    ).check(text, language, d, owner_id=1, analysis=TextAnalysis(counting, text, language))
    assert texts(findings) == [word]
    assert counting.analyze_calls == 0


def test_shortened_stem_finds_the_term_without_its_e(store):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[compound("Schule")])
    assert texts(check(store, d, "Das Schulbuch fehlt.")) == ["Schulbuch"]


def test_case_sensitive_is_ignored_in_the_compound_pass(store):
    d = domain(store)
    add_concept(store, d, language=DE, terms=[compound("Handy", case_sensitive=True)])
    assert texts(check(store, d, "Der Handyvertrag läuft aus.")) == ["Handyvertrag"]


class StubToken:
    def __init__(self, idx: int, text: str, lemma: str) -> None:
        self.idx, self.text, self.lemma_ = idx, text, lemma


def hits(term_text: str, text: str, doc) -> list[tuple[str, int, int]]:
    concept_term = ConceptTerm(
        id=1, uid="t1", text=term_text, usage_status=F, process_status=ProcessStatus.ACTIVE
    )
    word_test = is_word(hunspell("de", DICTIONARIES))
    return [
        (t.text, start, end)
        for t, start, end in _compound_hits(text, [concept_term], word_test, doc)
    ]


def test_many_terms_that_do_not_occur_leave_the_one_that_does():
    def concept(index: int, text: str) -> ConceptTerm:
        return ConceptTerm(
            id=index, uid=f"t{index}", text=text, usage_status=F, process_status=ProcessStatus.ACTIVE
        )

    absent = [concept(index, f"Zq{index}x") for index in range(2000)]
    present = concept(2000, "Handy")
    word_test = is_word(hunspell("de", DICTIONARIES))
    found = list(_compound_hits("Der Handyvertrag läuft aus.", [*absent, present], word_test, None))
    assert found == [(present, 4, 16)]


def test_base_form_route_uses_the_lemma_of_the_token_at_the_candidate():
    text = "Handyverträgen"
    token = StubToken(0, "Handyverträgen", "Handyvertrag")
    assert hits("Vertrag", text, [token]) == [("Vertrag", 0, 14)]
    assert hits("Vertrag", text, None) == []
    other = StubToken(0, "Handy", "Handyvertrag")
    assert hits("Vertrag", text, [other]) == []


def test_base_form_route_lowers_case_on_both_sides():
    token = StubToken(0, "Hauptstraßen", "Hauptstraße")
    assert hits("Straße", "Hauptstraßen", [token]) == [("Straße", 0, 12)]


def test_dictionary_sees_the_part_with_its_sharp_s():
    assert is_compound_of("Rechner", "Großrechner", lambda part: part == "groß")


@pytest.mark.parametrize("code", ["../de", "de/../de", "DE", "deu", "", "d e"])
def test_only_a_plain_language_code_names_a_dictionary(code):
    assert hunspell(code, DICTIONARIES) is None


def handy_term() -> ConceptTerm:
    return ConceptTerm(
        id=1, uid="t1", text="Handy", usage_status=F, process_status=ProcessStatus.ACTIVE
    )


class SpyDictionary:
    def __init__(self, dictionary) -> None:
        self.dictionary, self.lookups = dictionary, []

    def lookup(self, word: str):
        self.lookups.append(word)
        return self.dictionary.lookup(word)


def test_a_very_long_word_is_skipped_without_any_lookup():
    spy = SpyDictionary(hunspell("de", DICTIONARIES))
    text = "Handy" + "a" * 10_000
    assert list(_compound_hits(text, [handy_term()], is_word(spy), None)) == []
    assert spy.lookups == []


def test_dictionary_lookups_stay_within_the_bound():
    spy = SpyDictionary(hunspell("de", DICTIONARIES))
    text = " ".join(["Handyvertrag", "Handy" + "a" * 70, "Handy" + "a" * 5_000])
    found = list(_compound_hits(text, [handy_term()], is_word(spy), None))
    assert [(start, end) for _, start, end in found] == [(0, 12)]
    assert spy.lookups and max(map(len, spy.lookups)) <= 64


def test_a_part_is_tested_once_however_often_the_word_occurs():
    calls: list[str] = []

    def word_test(part: str) -> bool:
        calls.append(part)
        return part.startswith("vertrag")

    other = ConceptTerm(
        id=2, uid="t2", text="Telefon", usage_status=F, process_status=ProcessStatus.ACTIVE
    )
    text = " ".join(["Handyvertrag", "Telefonvertrag"] * 25)
    found = list(_compound_hits(text, [handy_term(), other], word_test, None))
    assert len(found) == 50
    assert len(calls) == len(set(calls))


def test_a_term_that_failed_is_not_tested_again_in_the_same_word():
    calls: list[str] = []

    def word_test(part: str) -> bool:
        calls.append(part)
        return False

    text = "Handy" + "xHandy" * 9
    assert list(_compound_hits(text, [handy_term()], word_test, None)) == []
    assert len(calls) == len(set(calls))
    assert calls


def test_the_bound_is_sixty_four_characters():
    def word_test(part: str) -> bool:
        return set(part) == {"x"}

    inside = "Handy" + "x" * 59
    outside = "Handy" + "x" * 60
    assert len(inside) == 64 and len(outside) == 65
    assert [(s, e) for _, s, e in _compound_hits(inside, [handy_term()], word_test, None)] == [
        (0, 64)
    ]
    assert list(_compound_hits(outside, [handy_term()], word_test, None)) == []


def test_each_term_and_form_is_evaluated_once(monkeypatch):
    import app.checkers.terminology as module

    evaluated: list[tuple[str, str]] = []
    original = module.is_compound_of

    def spy(term: str, word: str, word_test) -> bool:
        evaluated.append((term, word))
        return original(term, word, word_test)

    monkeypatch.setattr(module, "is_compound_of", spy)
    text = " ".join(["Handy" + "xHandy" * 9] * 5)
    assert list(_compound_hits(text, [handy_term()], lambda part: False, None)) == []
    assert len(evaluated) == 1


def cjk_domain(store, language: Language, *terms: TermInput, name: str = "Dev") -> int:
    """A domain with one concept per term."""
    d = domain(store, name)
    for entry in terms:
        add_concept(store, d, language=language, terms=[entry])
    return d


def test_cjk_compound_finding(store, nlp_registry):
    d = domain(store)
    add_concept(
        store,
        d,
        language=JA,
        definition="選挙を管理する組織。",
        terms=[term("コミッティ", P), compound("委員会", status_reason="曖昧。")],
    )
    [finding] = check(store, d, "A B\n\n 選挙管理委員会です。", JA, nlp_registry)
    assert (finding.span.text, finding.span.start) == ("選挙管理委員会", 6)
    assert finding.message == (
        "'選挙管理委員会' contains '委員会'. Use 'コミッティ' instead. 曖昧。 選挙を管理する組織。"
    )
    assert finding.suggestions == []
    assert finding.severity == Severity.ERROR


@pytest.mark.parametrize(
    ("language", "entry", "text", "expected"),
    [
        (JA, compound("管理"), "管理者が管理する。", ["管理者", "管理"]),
        (ZH, compound("经理"), "请联系总经理。", ["总经理"]),
        (JA, term("委員会"), "選挙管理委員会が発表した。", []),
        (ZH, term("经理"), "请联系总经理。", []),
        (JA, compound("メール-管理"), "電子メール-管理者", []),
        (ZH, compound("C++"), "打开C语言教程", []),
        (ZH, compound("（株）"), "株洲市", []),
        (JA, compound("委員会"), "", []),
        (ZH, compound("经理"), "\n", []),
    ],
)
def test_cjk_compounds_in_a_text(store, nlp_registry, language, entry, text, expected):
    d = cjk_domain(store, language, entry)
    assert texts(check(store, d, text, language, nlp_registry)) == expected


@pytest.mark.parametrize("language", [JA, ZH])
def test_cjk_symbol_terms_are_found_as_without_the_switch(store, nlp_registry, language):
    text = "C++と（株）と C++。"
    on = cjk_domain(store, language, compound("C++"), compound("（株）"), name="On")
    off = cjk_domain(store, language, term("C++"), term("（株）"), name="Off")
    found = texts(check(store, on, text, language, nlp_registry))
    assert found == texts(check(store, off, text, language, nlp_registry))
    assert found.count("C++") == 2


@pytest.mark.parametrize(
    ("language", "forbidden", "approved", "text", "expected"),
    [
        (ZH, "数据", "数据库", "数据库和数据表", ["数据表"]),
        (JA, "処理技術者", "情報処理技術者試験", "情報処理技術者試験", []),
    ],
)
def test_an_approved_word_of_another_domain_protects_a_cjk_compound(
    store, nlp_registry, language, forbidden, approved, text, expected
):
    ids = [
        cjk_domain(store, language, compound(forbidden), name="Forbidden"),
        cjk_domain(store, language, term(approved, P), name="Approved"),
    ]
    checker = TerminologyChecker(store, nlp=nlp_registry, dictionaries_dir=DICTIONARIES)
    found, _ = checker.check_domains(text, language, ids, owner_id=1)
    assert texts(found) == expected


@pytest.mark.parametrize("text", ["女性正社員を募集する。", "正社員を募集する。"])
def test_a_japanese_term_of_whole_tokens_is_reported_as_itself(store, nlp_registry, text):
    # one token alone, two (正 + 社員) after 女性
    d = domain(store)
    add_concept(store, d, language=JA, terms=[term("常勤社員", P), compound("正社員")])
    [finding] = check(store, d, text, JA, nlp_registry)
    assert finding.span.text == "正社員"
    assert finding.message == "Use '常勤社員' instead of '正社員'."
    assert finding.suggestions == ["常勤社員"]


@pytest.mark.parametrize("text", ["女性正社員を募集する。", "この正社員を募集する。"])
def test_a_japanese_term_of_whole_tokens_follows_the_rules_of_an_exact_hit(
    store, nlp_registry, text
):
    # one token after この: there the exact pass finds 正社員 itself
    approved = cjk_domain(store, JA, compound("正社員"), term("正社員", P), name="Approved")
    assert texts(check(store, approved, text, JA, nlp_registry)) == ["正社員"]


def test_a_japanese_term_of_whole_tokens_is_not_displaced_by_a_shorter_term(store, nlp_registry):
    d = cjk_domain(store, JA, compound("正社員"), term("社員"))
    found = check(store, d, "女性正社員を募集する。", JA, nlp_registry)
    assert [f.message for f in found] == ["'正社員' is forbidden.", "'社員' is forbidden."]


def test_an_approved_word_that_is_cut_differently_alone(store, nlp_registry):
    d = cjk_domain(store, ZH, compound("数据"), term("数据包", P))
    assert check(store, d, "请查看数据包的说明。", ZH, nlp_registry) == []


def test_an_error_inside_wins_over_a_warning_for_the_whole_word(store, nlp_registry):
    d = cjk_domain(store, JA, compound("情報"), term("情報処理", D))
    found = check(store, d, "情報処理", JA, nlp_registry)
    assert [(f.severity, f.message) for f in found] == [
        (Severity.ERROR, "'情報処理' contains '情報'.")
    ]


def test_the_whole_word_wins_at_equal_severity(store, nlp_registry):
    d = cjk_domain(store, JA, compound("情報"), term("情報処理"))
    found = check(store, d, "情報処理", JA, nlp_registry)
    assert [f.message for f in found] == ["'情報処理' is forbidden."]


def test_two_terms_in_one_word_each_with_its_case_rule(store, nlp_registry):
    d = cjk_domain(store, ZH, compound("VIP", case_sensitive=True), compound("卡"))
    found = check(store, d, "超级VIP卡", ZH, nlp_registry)
    assert sorted(f.message for f in found) == ["'VIP卡' contains 'VIP'.", "'VIP卡' contains '卡'."]
    found = check(store, d, "超级vip卡", ZH, nlp_registry)
    assert [f.message for f in found] == ["'vip卡' contains '卡'."]


def test_without_a_model_the_cjk_switch_changes_nothing(store):
    for name, entry in (("On", compound("经理")), ("Off", term("经理"))):
        d = cjk_domain(store, ZH, entry, name=name)
        [finding] = check(store, d, "总经理", ZH, NlpRegistry({}))
        assert (finding.span.text, finding.message) == ("经理", "'经理' is forbidden.")


def test_no_cjk_compound_matcher_without_a_switched_on_term(store, nlp_registry, monkeypatch):
    def refuse(*args):
        raise AssertionError("built without need")

    monkeypatch.setattr(terminology, "compound_matchers", refuse)
    MATCHERS.clear()
    d = cjk_domain(store, ZH, term("经理"))
    assert check(store, d, "请联系总经理。", ZH, nlp_registry) == []


def test_the_cjk_compound_matcher_is_built_once(store, nlp_registry, monkeypatch):
    built = []
    original = terminology.compound_matchers

    def counted(*args):
        built.append(args)
        return original(*args)

    monkeypatch.setattr(terminology, "compound_matchers", counted)
    MATCHERS.clear()
    d = cjk_domain(store, ZH, compound("经理"))
    assert texts(check(store, d, "请联系总经理。", ZH, nlp_registry)) == ["总经理"]
    assert texts(check(store, d, "副总经理来了。", ZH, nlp_registry)) == ["副总经理"]
    assert len(built) == 1

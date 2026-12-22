import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.checkers import token_matching
from app.checkers.terminology import TerminologyChecker, find_term
from app.checkers.token_matching import MATCHERS, PlainMatchers
from app.core.models import Language, Severity
from app.nlp.analysis import TextAnalysis
from app.services.terminology import (
    Actor,
    Concept,
    ConceptTerm,
    ProcessStatus,
    SectionInput,
    TermInput,
    TerminologyStore,
    UsageStatus,
)
from tests.terminology_golden import compose, documents, golden_client, project, recorded
from tests.terminology_helpers import add_concept, add_term

ADMIN = Actor(user_id=1, is_admin=True)
F, P = UsageStatus.FORBIDDEN, UsageStatus.PREFERRED
A, D = UsageStatus.ADMITTED, UsageStatus.DEPRECATED
ACTIVE, CANDIDATE = ProcessStatus.ACTIVE, ProcessStatus.CANDIDATE


@pytest.fixture
def store(db) -> TerminologyStore:
    return TerminologyStore(db)


def _domain(store: TerminologyStore) -> int:
    return store.create_domain("Exact", owner_id=None).id


def _edit(store: TerminologyStore, concept: Concept, index: int, **changes) -> None:
    section = SectionInput.from_section(concept.sections[0])
    section.terms[index] = section.terms[index].model_copy(update=changes)
    assert store.save_section(concept.id, section, actor=ADMIN) is not None


def _found(store: TerminologyStore, text: str, language: Language, domain_id: int):
    findings = TerminologyChecker(store).check(text, language, domain_id, owner_id=1)
    return [(f.span.text, f.severity) for f in findings]


def test_same_term_in_two_concepts_keeps_the_order_of_the_entries(store) -> None:
    d = _domain(store)
    add_term(store, d, language=Language.DE, preferred="Zugang", forbidden_variants=["Login"],
             case_sensitive=True)
    add_term(store, d, language=Language.DE, preferred="Anmeldung", forbidden_variants=["Login"])
    findings = TerminologyChecker(store).check("Der Login fehlt.", Language.DE, d, owner_id=1)
    assert [(f.span.start, f.span.end, f.suggestions) for f in findings] == [
        (4, 9, ["Anmeldung"]),
        (4, 9, ["Zugang"]),
    ]


@pytest.mark.parametrize("text", ["", "   \n", "?!…", "👩\u200d💻 & \x00 Login"])
def test_texts_without_words_or_with_odd_characters(store, text: str) -> None:
    d = _domain(store)
    add_concept(store, d, language=Language.EN, terms=[("Login", F, ACTIVE)])
    findings = TerminologyChecker(store).check(text, Language.EN, d, owner_id=1)
    start = text.find("Login")
    expected = [] if start < 0 else [(start, start + 5, "Login")]
    assert [(f.span.start, f.span.end, f.span.text) for f in findings] == expected


@pytest.mark.parametrize(
    "terms",
    [[("Login", P, ACTIVE)], [("Login", F, CANDIDATE)]],
    ids=["preferred only", "candidate only"],
)
def test_sections_without_terms_to_match(store, terms) -> None:
    d = _domain(store)
    add_concept(store, d, language=Language.EN, terms=terms)
    assert _found(store, "Login here.", Language.EN, d) == []


def test_renamed_term(store) -> None:
    d = _domain(store)
    concept = add_concept(store, d, language=Language.EN, terms=[("Login", F, ACTIVE)])
    text = "Login or Logon."
    assert _found(store, text, Language.EN, d) == [("Login", Severity.ERROR)]
    _edit(store, concept, 0, text="Logon")
    assert _found(store, text, Language.EN, d) == [("Logon", Severity.ERROR)]


def test_case_flag_switched_on(store) -> None:
    d = _domain(store)
    concept = add_concept(store, d, language=Language.EN, terms=[("login", F, ACTIVE)])
    assert _found(store, "Login now.", Language.EN, d) == [("Login", Severity.ERROR)]
    _edit(store, concept, 0, case_sensitive=True)
    assert _found(store, "Login now.", Language.EN, d) == []


def test_case_sensitive_term_changed_from_forbidden_to_preferred(store) -> None:
    d = _domain(store)
    concept = add_concept(
        store,
        d,
        language=Language.EN,
        terms=[TermInput(text="Github", usage_status=F, case_sensitive=True)],
    )
    text = "Github, github."
    assert _found(store, text, Language.EN, d) == [("Github", Severity.ERROR)]
    _edit(store, concept, 0, usage_status=P)
    assert _found(store, text, Language.EN, d) == [("github", Severity.ERROR)]


def test_candidate_made_active(store) -> None:
    d = _domain(store)
    concept = add_concept(store, d, language=Language.EN, terms=[("Login", F, CANDIDATE)])
    assert _found(store, "Login now.", Language.EN, d) == []
    _edit(store, concept, 0, process_status=ACTIVE)
    assert _found(store, "Login now.", Language.EN, d) == [("Login", Severity.ERROR)]


@pytest.mark.parametrize(
    ("stored", "text"),
    [("sign\u00a0in", "Done. Sign in again."), ("sign in", "Done. Sign\nin again.")],
    ids=["no-break space in the term", "line break in the text"],
)
def test_other_whitespace_at_a_sentence_start(store, stored: str, text: str) -> None:
    d = _domain(store)
    add_term(store, d, language=Language.EN, preferred=stored, case_sensitive=True)
    assert _found(store, text, Language.EN, d) == []


def test_accepted_wording_with_a_no_break_space(store) -> None:
    d = _domain(store)
    add_concept(
        store,
        d,
        language=Language.DE,
        terms=[
            TermInput(text="ISO 9001", usage_status=P, case_sensitive=True),
            TermInput(text="Iso\u00a09001", usage_status=UsageStatus.ADMITTED),
        ],
    )
    assert _found(store, "Nach Iso 9001 geprüft.", Language.DE, d) == []


def _count_builds(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    MATCHERS.clear()
    built: list[object] = []
    build = PlainMatchers.__init__

    def counting(self, groups) -> None:
        built.append(groups)
        build(self, groups)

    monkeypatch.setattr(PlainMatchers, "__init__", counting)
    return built


def test_two_checks_of_one_domain_state_build_the_matchers_once(store, monkeypatch) -> None:
    built = _count_builds(monkeypatch)
    d = _domain(store)
    add_term(store, d, language=Language.EN, preferred="sign in", forbidden_variants=["login"])
    for _ in range(2):
        assert _found(store, "Please login.", Language.EN, d) == [("login", Severity.ERROR)]
    assert len(built) == 1


def test_two_domains_with_the_same_terms_share_the_matchers(store, monkeypatch) -> None:
    built = _count_builds(monkeypatch)
    domains = [store.create_domain(name, owner_id=None).id for name in ("One", "Two")]
    for d in domains:
        add_term(store, d, language=Language.EN, preferred="sign in", forbidden_variants=["login"])
    for d in domains:
        assert _found(store, "Please login.", Language.EN, d) == [("login", Severity.ERROR)]
    assert len(built) == 1
    assert len(MATCHERS) == 1


def test_no_terms_of_the_language_no_word_split(store, monkeypatch) -> None:
    MATCHERS.clear()
    calls: list[str] = []
    split = token_matching.plain_words

    def counting(text: str):
        calls.append(text)
        return split(text)

    monkeypatch.setattr(token_matching, "plain_words", counting)
    d = _domain(store)
    add_term(store, d, language=Language.EN, preferred="sign in", forbidden_variants=["login"])
    assert _found(store, "Bitte login.", Language.DE, d) == []
    assert calls == []
    assert _found(store, "Please login.", Language.EN, d) == [("login", Severity.ERROR)]
    assert "Please login." in calls


def test_checks_at_the_same_time_with_a_cold_cache(tmp_path, nlp_registry) -> None:
    MATCHERS.clear()
    client, ids = golden_client(tmp_path, nlp_registry)
    document = next(d for d in documents() if d["key"] == "de")
    text, _ = compose(document)
    checker = TerminologyChecker(
        client.app.state.terminology_store,
        nlp=nlp_registry,
        dictionaries_dir=client.app.state.settings.dictionaries_dir,
    )
    owner = client.get("/api/auth/me").json()["id"]
    barrier = threading.Barrier(8)

    def run(_: int) -> list:
        barrier.wait()
        return checker.check(text, Language.DE, ids[document["domain"]], owner_id=owner)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(run, range(8)))
    expected = recorded("findings-expected")["de"]
    for findings in results:
        assert project([f.model_dump(mode="json") for f in findings]) == expected


def _draft(text: str) -> ConceptTerm:
    return ConceptTerm(id=0, uid="draft", text=text, usage_status=F, process_status=ACTIVE)


@pytest.mark.parametrize(
    ("text", "term", "hit"),
    [
        ("Das gilt z.B. hier.", "z.B.", ("z.B.", 9, 13)),
        ("es in Gang\nsetzen.", "in Gang setzen", ("in Gang\nsetzen", 3, 17)),
    ],
)
def test_term_check(text: str, term: str, hit: tuple[str, int, int]) -> None:
    hits = find_term(text, Language.DE, _draft(term), nlp=None, dictionaries_dir=None)
    assert [(h.text, h.start, h.end) for h in hits] == [hit]


def _cjk_found(store, text: str, language: Language, d: int, nlp) -> list[str]:
    findings = TerminologyChecker(store, nlp=nlp).check(text, language, d, owner_id=1)
    return [f.span.text for f in findings]


@pytest.mark.parametrize("language", [Language.JA, Language.ZH])
def test_same_term_overlap_is_not_applied_for_ja_and_zh(store, nlp_registry, language) -> None:
    d = _domain(store)
    add_term(store, d, language=language, preferred="b", forbidden_variants=["a a"])
    assert _cjk_found(store, "a a a", language, d, nlp_registry) == ["a a", "a a"]


def test_japanese_without_a_model_uses_the_substring_fallback(store) -> None:
    d = _domain(store)
    add_term(store, d, language=Language.JA, preferred="ログイン", forbidden_variants=["サインイン"])
    text = "サインインは使わないでください。"
    assert _cjk_found(store, text, Language.JA, d, None) == ["サインイン"]


def test_japanese_takes_its_pipeline_from_the_analysis_not_the_checker(
    store, nlp_registry
) -> None:
    d = _domain(store)
    add_term(store, d, language=Language.JA, preferred="ログイン", forbidden_variants=["サインイン"])
    text = "サインインは使わないでください。"
    analysis = TextAnalysis(nlp_registry, text, Language.JA)
    findings = TerminologyChecker(store, nlp=None).check(
        text, Language.JA, d, owner_id=1, analysis=analysis
    )
    assert [f.span.text for f in findings] == ["サインイン"]


class _Renamed:
    def __init__(self, inner, name: str) -> None:
        self._inner = inner
        self._name = name

    def model_name(self, language: str) -> str:
        return self._name

    def __getattr__(self, name: str):
        return getattr(self._inner, name)


def test_japanese_terms_are_tokenized_once_per_domain_state(
    store, nlp_registry, monkeypatch
) -> None:
    MATCHERS.clear()
    d = _domain(store)
    add_term(store, d, language=Language.JA, preferred="ログイン", forbidden_variants=["サインイン"])
    pipeline = nlp_registry.get("ja")
    calls: list[str] = []
    make_doc = pipeline.make_doc

    def counting(text, *args, **kwargs):
        calls.append(text)
        return make_doc(text, *args, **kwargs)

    monkeypatch.setattr(pipeline, "make_doc", counting)
    terms = {"ログイン", "サインイン"}
    text = "サインインは使わないでください。"
    assert _cjk_found(store, text, Language.JA, d, nlp_registry) == ["サインイン"]
    first = [c for c in calls if c in terms]
    assert first
    assert _cjk_found(store, text, Language.JA, d, nlp_registry) == ["サインイン"]
    assert [c for c in calls if c in terms] == first


def test_the_model_name_is_part_of_the_japanese_cache_key(store, nlp_registry, monkeypatch) -> None:
    MATCHERS.clear()
    built: list[object] = []
    build = token_matching.TokenMatchers.__init__

    def counting(self, groups) -> None:
        built.append(groups)
        build(self, groups)

    monkeypatch.setattr(token_matching.TokenMatchers, "__init__", counting)
    d = _domain(store)
    add_term(store, d, language=Language.JA, preferred="ログイン", forbidden_variants=["サインイン"])
    text = "サインインは使わないでください。"
    for name in ("model-a", "model-b"):
        registry = _Renamed(nlp_registry, name)
        assert _cjk_found(store, text, Language.JA, d, registry) == ["サインイン"]
    assert len(built) == 2


def test_replacements_that_are_equal_in_capitals_are_one_suggestion(store) -> None:
    d = _domain(store)
    add_concept(
        store,
        d,
        language=Language.DE,
        terms=[("E-Mail", A, ACTIVE), ("e-mail", A, ACTIVE), ("Mail", F, ACTIVE)],
    )
    (finding,) = TerminologyChecker(store).check("MAIL PRÜFEN", Language.DE, d, owner_id=1)
    assert finding.suggestions == ["E-MAIL"]


def test_a_dropped_hit_does_not_displace_a_warning(store) -> None:
    d = _domain(store)
    add_concept(
        store,
        d,
        language=Language.DE,
        terms=[("Straße", P, ACTIVE), ("Strasse", F, ACTIVE)],
    )
    add_concept(
        store,
        d,
        language=Language.DE,
        terms=[("Weg", P, ACTIVE), ("die Strasse", D, ACTIVE)],
    )
    assert _found(store, "DIE STRASSE IST LANG.", Language.DE, d) == [
        ("DIE STRASSE", Severity.WARNING)
    ]


def test_a_span_grown_by_an_article_and_its_base_form_stand_in_capitals(
    store, nlp_registry
) -> None:
    d = _domain(store)
    add_concept(
        store,
        d,
        language=Language.EN,
        terms=[
            TermInput(text="archive", usage_status=P),
            TermInput(text="file", usage_status=F, match_inflections=True),
        ],
    )
    checker = TerminologyChecker(store, nlp=nlp_registry)
    text = "OPEN A FILE NOW"

    def found() -> list[tuple[str, list[str]]]:
        findings = checker.check(text, Language.EN, d, owner_id=1)
        return [(f.span.text, f.suggestions) for f in findings]

    assert found() == [("A FILE", ["AN ARCHIVE"])]
    # Capitals are decided on the hit, not on the span grown by the article.
    text = "OPEN a FILE NOW"
    assert found() == [("a FILE", ["AN ARCHIVE"])]
    text = "TWO FILES ARE OPEN"
    assert found() == [("FILES", ["ARCHIVES"])]
    text = "OPEN A FILE NOW"
    add_concept(store, d, language=Language.EN, terms=[("a", F, ACTIVE)])
    assert found() == [("A", []), ("FILE", ["ARCHIVE"])]


@pytest.mark.parametrize("language", [Language.JA, Language.ZH])
def test_japanese_and_chinese_suggestions_are_not_fitted(store, language: Language) -> None:
    d = _domain(store)
    add_concept(store, d, language=language, terms=[("和", P, ACTIVE), ("&", F, ACTIVE)])
    (finding,) = TerminologyChecker(store).check("AB&CD", language, d, owner_id=1)
    assert finding.suggestions == ["和"]

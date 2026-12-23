from pathlib import Path

import pytest

from app.checkers import term_forms
from app.checkers.surroundings import in_capital_letters
from app.checkers.terminology import TerminologyChecker, _cover_test, find_term
from app.core.models import Finding, Language
from app.nlp.analysis import TextAnalysis
from app.nlp.registry import NlpRegistry
from app.services.terminology import (
    Actor,
    PartOfSpeech,
    ProcessStatus,
    SectionInput,
    TermInput,
    TerminologyStore,
    UsageStatus,
)
from tests.terminology_helpers import add_concept

P, A = UsageStatus.PREFERRED, UsageStatus.ADMITTED
D, F = UsageStatus.DEPRECATED, UsageStatus.FORBIDDEN
DE, EN, JA, ZH = Language.DE, Language.EN, Language.JA, Language.ZH
DICTIONARIES = Path(__file__).parent.parent / "dictionaries"


@pytest.fixture
def store(db) -> TerminologyStore:
    return TerminologyStore(db)


def term(text: str, usage: UsageStatus = F, **fields) -> TermInput:
    return TermInput(text=text, usage_status=usage, **fields)


def domain(
    store: TerminologyStore, *terms: TermInput, language: Language = DE, name: str = "Dev"
) -> int:
    """A domain with one concept per term."""
    created = store.create_domain(name, owner_id=None).id
    for entry in terms:
        add_concept(store, created, language=language, terms=[entry])
    return created


def forbidding(store, *terms: TermInput, language: Language = DE) -> int:
    return domain(store, *terms, language=language, name="Forbidden")


def approving(store, *texts: str | TermInput, language: Language = DE) -> int:
    terms = [t if isinstance(t, TermInput) else term(t, P) for t in texts]
    return domain(store, *terms, language=language, name="Approved")


def findings(
    store: TerminologyStore,
    domain_ids: list[int],
    text: str,
    language: Language = DE,
    nlp: NlpRegistry | None = None,
) -> list[Finding]:
    checker = TerminologyChecker(store, nlp=nlp, dictionaries_dir=DICTIONARIES)
    per_domain = checker.check_domains(text, language, domain_ids, owner_id=1)
    assert len(per_domain) == len(domain_ids)
    found = [finding for group in per_domain for finding in group]
    for finding in found:
        assert finding.span.text == text[finding.span.start : finding.span.end]
    return sorted(found, key=lambda f: (f.span.start, f.span.end))


def hits(store, domain_ids, text, language=DE, nlp=None) -> list[str]:
    return [f.span.text for f in findings(store, domain_ids, text, language, nlp)]


def test_a_term_approved_elsewhere_is_still_reported(store) -> None:
    ids = [forbidding(store, term("Konto")), approving(store, "Konto")]
    assert hits(store, ids, "Das Konto ist neu.") == ["Konto"]


def test_a_partial_overlap_does_not_protect(store) -> None:
    ids = [
        forbidding(store, term("log in"), language=EN),
        approving(store, "in time", language=EN),
    ]
    assert hits(store, ids, "Please log in time.", EN) == ["log in"]


def test_overlapping_occurrences_of_an_approved_term_all_protect(store) -> None:
    ids = [forbidding(store, term("ha")), approving(store, "ha ha")]
    assert hits(store, ids, "Er rief ha ha ha und ha.") == ["ha"]


def test_a_protected_hit_does_not_hide_an_overlapping_one_of_its_term(store) -> None:
    ids = [forbidding(store, term("ha ha")), approving(store, "oh ha ha")]
    (finding,) = findings(store, ids, "Er rief oh ha ha ha.")
    assert finding.span.start == 14


def test_of_overlapping_hits_of_one_term_the_first_is_reported(store) -> None:
    found = findings(store, [forbidding(store, term("ha ha"))], "Er rief ha ha ha.")
    assert [finding.span.start for finding in found] == [8]


def test_an_accepted_hit_in_capitals_does_not_hide_an_overlapping_one(store) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    terms = [term("Straße Straße", P), term("Strasse Strasse")]
    add_concept(store, created, language=DE, terms=terms)
    (finding,) = findings(store, [created], "STRASSE STRASSE STRASSE weiter")
    assert finding.span.start == 8


def test_approved_terms_are_put_in_capitals_once_per_check(store, monkeypatch) -> None:
    calls = []

    def counted(text: str) -> str:
        calls.append(text)
        return in_capital_letters(text)

    monkeypatch.setattr("app.checkers.terminology.in_capital_letters", counted)
    created = store.create_domain("Dev", owner_id=None).id
    admitted = [term(f"Zugang {n}", A) for n in range(50)]
    add_concept(store, created, language=DE, terms=[*admitted, term("Login")])
    assert hits(store, [created], "LOGIN PRÜFEN\n" * 3) == ["LOGIN"] * 3
    assert sum(text == "Zugang 7" for text in calls) <= 1 + 3


def test_of_overlapping_casing_hits_of_one_term_the_first_counts(store) -> None:
    approved = approving(store, term("Ha Ha", P, case_sensitive=True))
    assert hits(store, [approved], "Er rief Ha Ha ha.") == []


def test_an_approved_term_of_the_same_concept_protects(store) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(
        store, created, language=DE, terms=[term("E-Mail-Adresse", P), term("Adresse")]
    )
    assert hits(store, [created], "Die E-Mail-Adresse stimmt.") == []
    assert hits(store, [created], "Die Adresse stimmt.") == ["Adresse"]


@pytest.mark.parametrize("usage", [P, A])
def test_a_section_with_approved_terms_only_protects(store, usage) -> None:
    ids = [forbidding(store, term("Adresse")), approving(store, term("E-Mail-Adresse", usage))]
    assert hits(store, ids, "Die e-mail-adresse stimmt.") == []
    assert hits(store, ids[::-1], "Die e-mail-adresse stimmt.") == []


@pytest.mark.parametrize("hit", ["Mail", "Server"], ids=["at the start", "at the end"])
def test_a_hit_at_an_edge_of_an_approved_term_is_protected(store, hit) -> None:
    ids = [forbidding(store, term(hit)), approving(store, "Mail Server")]
    assert hits(store, ids, "Der Mail Server läuft.") == []


def test_a_wrongly_cased_occurrence_protects_and_gets_the_casing_finding(store) -> None:
    ids = [
        forbidding(store, term("&")),
        approving(store, term("AT&T", P, case_sensitive=True)),
    ]
    (finding,) = findings(store, ids, "Bei at&t anrufen.")
    assert (finding.span.text, finding.suggestions) == ("at&t", ["AT&T"])


def test_a_shorter_approved_term_gets_no_casing_finding_of_its_own(store) -> None:
    approved = approving(
        store,
        term("Visual Studio", P, case_sensitive=True),
        term("Visual Studio Code", P, case_sensitive=True),
        language=EN,
    )
    assert hits(store, [approved], "Open visual studio code now.", EN) == ["visual studio code"]


@pytest.mark.parametrize("who", ["candidate", "another user", "unselected domain"])
def test_who_does_not_protect(store, who) -> None:
    forbidden = forbidding(store, term("Adresse"))
    ids = [forbidden]
    if who == "candidate":
        ids.append(
            approving(
                store, term("E-Mail-Adresse", P, process_status=ProcessStatus.CANDIDATE)
            )
        )
    elif who == "another user":
        theirs = store.create_domain("Theirs", owner_id=2).id
        add_concept(
            store,
            theirs,
            language=DE,
            terms=[term("E-Mail-Adresse", P)],
            actor=Actor(user_id=2, is_admin=False),
        )
        ids.append(theirs)
    else:
        approving(store, "E-Mail-Adresse")
    assert hits(store, ids, "Die E-Mail-Adresse stimmt.") == ["Adresse"]


def compounds(store) -> int:
    return forbidding(store, term("Vertrag", match_compounds=True, match_inflections=True))


def test_an_approved_compound_protects_in_its_own_length(store) -> None:
    ids = [compounds(store), approving(store, "Vertragspartner")]
    assert hits(store, ids, "Unser Vertragspartner zahlt.") == []


def test_approved_compounds_in_every_form(store, nlp_registry) -> None:
    ids = [compounds(store), approving(store, "Vertragspartner")]
    text = (
        "Unser Vertragspartner zahlt. Die Rechte des Vertragspartners gelten."
        " Der Handyvertrag endet."
    )
    assert hits(store, ids, text, nlp=nlp_registry) == ["Handyvertrag"]


def test_a_compound_that_is_an_approved_term_in_capitals(store) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(
        store,
        created,
        language=DE,
        terms=[
            term("Mailstraße", P, case_sensitive=True),
            term("Mail", match_compounds=True),
        ],
    )
    assert hits(store, [created], "DIE MAILSTRASSE IST LANG.") == []


@pytest.mark.parametrize("switch", [False, True])
def test_approved_terms_protect_inflected(store, nlp_registry, switch) -> None:
    ids = [
        forbidding(
            store,
            term("user", match_inflections=True),
            term("sale", match_inflections=True),
            language=EN,
        ),
        approving(
            store,
            term("User account", P, match_inflections=switch),
            term("sales report", P, match_inflections=switch),
            language=EN,
        ),
    ]
    text = "Two user accounts are new. Two sales reports exist."
    assert hits(store, ids, text, EN, nlp_registry) == []


def test_without_a_model_an_inflected_approved_term_does_not_protect(store) -> None:
    ids = [
        forbidding(store, term("user"), language=EN),
        approving(store, "user account", language=EN),
    ]
    assert hits(store, ids, "Two user accounts are new.", EN) == ["user"]


def test_an_inflected_occurrence_must_fit_the_part_of_speech(store, nlp_registry) -> None:
    ids = [
        forbidding(store, term("user"), language=EN),
        approving(
            store, term("user record", P, part_of_speech=PartOfSpeech.NOUN), language=EN
        ),
    ]
    assert hits(store, ids, "The user records a video.", EN, nlp_registry) == ["user"]
    assert hits(store, ids, "We keep the user records here.", EN, nlp_registry) == []


def test_an_inflected_japanese_term_need_not_contain_a_whole_word(store, nlp_registry) -> None:
    ids = [
        forbidding(store, term("確認"), language=JA),
        approving(store, "確認する", language=JA),
    ]
    assert hits(store, ids, "確認しました。", JA, nlp_registry) == []


def test_the_range_of_the_hit_counts_not_the_grown_span(store, nlp_registry) -> None:
    created = store.create_domain("Forbidden", owner_id=None).id
    add_concept(
        store,
        created,
        language=EN,
        terms=[term("user", match_inflections=True), term("employee", P)],
    )
    ids = [created, approving(store, "user account", language=EN)]
    # both hits grow over their article
    assert hits(store, ids, "A user accounts and a user.", EN, nlp_registry) == ["a user"]


def test_the_stored_text_selects_approved_terms(store, nlp_registry) -> None:
    ids = [
        forbidding(store, term("Vertrag", match_inflections=True)),
        approving(store, "Vertrag mit Kunden"),
    ]
    assert hits(store, ids, "Die Verträge mit Kunden gelten.", nlp=nlp_registry) == []


def test_casing_hits_select_approved_terms(store, nlp_registry) -> None:
    ids = [
        domain(store, term("GitHub", P, case_sensitive=True), language=EN),
        # spells the word both ways, so it protects a casing hit (6.2)
        approving(store, "GitHub action on github", language=EN),
    ]
    text = "We use github actions on github."
    assert hits(store, ids[:1], text, EN, nlp_registry) == ["github", "github"]
    assert hits(store, ids, text, EN, nlp_registry) == []


def reported(store, ids, text, nlp=None, language=DE) -> list[tuple[str, list[str]]]:
    return [(f.span.text, f.suggestions) for f in findings(store, ids, text, language, nlp)]


def email(store, address_is_case_sensitive: bool) -> list[int]:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(
        store,
        created,
        language=DE,
        terms=[term("E-Mail", P, case_sensitive=True), term("e-mail", case_sensitive=True)],
    )
    address = term("E-Mail-Adresse", P, case_sensitive=address_is_case_sensitive)
    return [created, approving(store, address)]


@pytest.mark.parametrize(
    ("sensitive", "text", "expected"),
    [
        (False, "Die e-mail-Adresse fehlt.", [("e-mail", ["E-Mail"])]),
        (False, "Die E-mail-Adresse fehlt.", [("E-mail", ["E-Mail"])]),
        (False, "Die E-Mail-Adresse fehlt.", []),
        (True, "Die e-mail-Adresse fehlt.", [("e-mail-Adresse", ["E-Mail-Adresse"])]),
    ],
    ids=["forbidden", "casing", "correct", "the approved term judges the case"],
)
def test_a_spelling_hit_survives_an_approved_term(store, sensitive, text, expected) -> None:
    assert reported(store, email(store, sensitive), text) == expected


def test_an_inflected_case_sensitive_term_does_not_judge_the_case(store, nlp_registry) -> None:
    ids = email(store, True)
    text = "Die e-mail-Adressen fehlen."
    assert reported(store, ids, text, nlp_registry) == [("e-mail", ["E-Mail"])]


@pytest.mark.parametrize(
    ("entries", "approved", "text", "expected"),
    [
        (
            [term("GitHub", P), term("Github", case_sensitive=True)],
            "GitHub Actions",
            "Use Github Actions now.",
            ["Github"],
        ),
        (
            [term("GitHub", P, case_sensitive=True)],
            "GitHub Actions",
            "Bei github actions läuft es.",
            ["github"],
        ),
        ([term("&", case_sensitive=True)], "AT&T", "Bei at&t anrufen.", []),
        ([term("&")], "AT&T", "Bei at&t anrufen.", []),
        ([term("mail")], "Mail-Server", "Der mail-server steht.", []),
        (
            [term("Mail", case_sensitive=True, match_compounds=True)],
            "Webmail",
            "Die webmail geht.",
            [],
        ),
    ],
    ids=[
        "other case in the approved term",
        "casing, matched text",
        "symbol",
        "symbol, default",
        "default switches",
        "compound",
    ],
)
def test_what_spells_a_hit_differently_does_not_protect_it(
    store, entries, approved, text, expected
) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(store, created, language=DE, terms=entries)
    assert hits(store, [created, approving(store, approved)], text) == expected


@pytest.mark.parametrize(
    ("approved", "expected"),
    [("Vertrag mit Kunden", []), ("vertrag mit Kunden", ["Verträge"])],
    ids=["as stored", "stored in another case"],
)
def test_the_stored_spelling_decides_for_an_inflected_hit(
    store, nlp_registry, approved, expected
) -> None:
    ids = [
        forbidding(store, term("Vertrag", case_sensitive=True, match_inflections=True)),
        approving(store, approved),
    ]
    assert hits(store, ids, "Die Verträge mit Kunden gelten.", nlp=nlp_registry) == expected


@pytest.mark.parametrize(
    ("entry", "approved", "text"),
    [
        (
            term("office", P, case_sensitive=True),
            "Microsoft Office",
            "We use Microsoft Office daily.",
        ),
        (term("web", P, case_sensitive=True), "Web Server", "Both Web Servers run."),
        (term("Docker", P, case_sensitive=True), "docker compose", "Run docker compose now."),
        (
            term("user", case_sensitive=True, match_inflections=True),
            "User Account Control",
            "User Account Control asks you.",
        ),
    ],
    ids=["casing", "casing, inflected occurrence", "casing, lower-case term", "forbidden"],
)
def test_text_written_as_in_the_approved_term_is_protected(
    store, nlp_registry, entry, approved, text
) -> None:
    ids = [
        domain(store, entry, language=EN),
        approving(store, approved, language=EN),
    ]
    assert hits(store, ids, text, EN, nlp_registry) == []


class CountedOccurrence:
    reads = 0

    def __init__(self, start: int, end: int) -> None:
        self.start, self._end = start, end

    @property
    def end(self) -> int:
        CountedOccurrence.reads += 1
        return self._end


def test_a_long_occurrence_is_found_without_a_walk_over_the_short_ones() -> None:
    count = 2_000
    long = CountedOccurrence(0, 8 * count)
    short = [CountedOccurrence(8 * i, 8 * i + 3) for i in range(count)]
    covered = _cover_test([long, *short])
    CountedOccurrence.reads = 0
    for i in range(count):
        assert covered(8 * i + 4, 8 * i + 7, False, lambda found: True)
    assert CountedOccurrence.reads <= 8 * count


def test_an_inflected_occurrence_does_not_judge_a_casing_hit(store, nlp_registry) -> None:
    ids = [
        domain(store, term("GitHub", P, case_sensitive=True), language=EN),
        approving(store, term("GitHub action", P, case_sensitive=True), language=EN),
    ]
    assert hits(store, ids, "We use github actions.", EN, nlp_registry) == ["github"]


@pytest.mark.parametrize(
    "text",
    [
        "User accounts are new.",
        "User account is new.",
        "It works. User accounts are new.",
        # no hit at all: a capital in mid-sentence fails the term's own case test
        "The User accounts are new.",
    ],
)
def test_a_sentence_start_capital_is_no_other_spelling(store, nlp_registry, text) -> None:
    ids = [
        forbidding(
            store, term("user", case_sensitive=True, match_inflections=True), language=EN
        ),
        approving(store, "user account", language=EN),
    ]
    assert hits(store, ids, text, EN, nlp_registry) == []


def test_a_capital_in_mid_sentence_is_another_spelling(store) -> None:
    ids = [
        domain(store, term("user", P, case_sensitive=True), language=EN),
        approving(store, "user account", language=EN),
    ]
    assert hits(store, ids, "The User account is new.", EN) == ["User"]


@pytest.mark.parametrize(
    ("approved", "text", "expected"),
    [
        ("E-Mail-Adresse", "E-mail-Adresse fehlt.", ["E-mail"]),
        # has "E-Mail" and "e-mail" as written here, but not "E-mail"
        ("E-Mail oder e-mail", "E-mail oder e-mail fehlt.", ["E-mail"]),
    ],
    ids=["plain", "approved term with the lower-case form"],
)
def test_a_term_with_a_capital_keeps_it_at_a_sentence_start(
    store, approved, text, expected
) -> None:
    ids = [
        domain(store, term("E-Mail", P, case_sensitive=True)),
        approving(store, approved),
    ]
    assert hits(store, ids, text) == expected


def test_a_capitalised_term_at_a_sentence_start_is_protected(store) -> None:
    ids = [
        forbidding(store, term("Mail", case_sensitive=True)),
        approving(store, "Mail-Server"),
    ]
    # "Mail" stands in the approved term as written, at a sentence start or not
    assert hits(store, ids, "Mail-server steht.") == []


@pytest.mark.parametrize("other", ["Die e-mail", "e-mail-Adresse fehlt"])
def test_any_covering_occurrence_protects(store, other) -> None:
    ids = [
        forbidding(store, term("e-mail", case_sensitive=True)),
        approving(store, "E-Mail-Adresse", other),
    ]
    assert hits(store, ids, "Die e-mail-Adresse fehlt.") == []


@pytest.mark.parametrize(
    ("language", "forbidden", "preferred", "text"),
    [
        (EN, term("Website", case_sensitive=True, match_inflections=True), "website", "ALL WEBSITES"),
        (
            EN,
            term("E-mail", case_sensitive=True, match_inflections=True),
            "e-mail",
            "READ YOUR E-MAILS",
        ),
        (DE, term("Strasse", match_compounds=True), "Straße", "DIE HAUPTSTRASSE IST LANG."),
    ],
    ids=["inflected", "inflected with a hyphen", "compound"],
)
def test_the_reported_term_is_the_approved_one_in_capitals(
    store, nlp_registry, language, forbidden, preferred, text
) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(store, created, language=language, terms=[term(preferred, P), forbidden])
    assert hits(store, [created], text, language, nlp_registry) == []


def test_a_fixed_spelling_is_still_reported_in_capitals(store) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(store, created, language=DE, terms=[term("GitHub", P), term("Github")])
    assert reported(store, [created], "GITHUB EINRICHTEN") == [("GITHUB", ["GitHub"])]


def test_an_inflected_hit_in_capitals_is_reported_in_capitals(store, nlp_registry) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(
        store,
        created,
        language=EN,
        terms=[term("web page", P), term("Website", match_inflections=True)],
    )
    ((hit, suggestions),) = reported(store, [created], "ALL WEBSITES", nlp_registry, EN)
    assert hit == "WEBSITES"
    assert suggestions and all(s.isupper() for s in suggestions)


def test_an_address_is_no_neighbour_of_a_hit_in_capitals(store) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(store, created, language=DE, terms=[term("Anmeldung", P), term("Login")])
    text = "LOGIN https://a.org/start ÖFFNEN"
    assert reported(store, [created], text) == [("LOGIN", ["ANMELDUNG"])]


def test_only_the_same_section_accepts_a_term_in_capitals(store) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(store, created, language=DE, terms=[term("Straße", P)])
    add_concept(store, created, language=DE, terms=[term("Weg", P), term("Strasse")])
    assert reported(store, [created], "DIE STRASSE IST LANG.") == [("STRASSE", ["WEG"])]


@pytest.mark.parametrize(
    ("stored", "forbidden", "text"),
    [
        ("Straße  Nord", "Strasse Nord", "STRASSE NORD"),
        ("Straße Nord", "Strasse  Nord", "STRASSE  NORD"),
    ],
    ids=["approved term", "reported term"],
)
def test_whitespace_does_not_count_for_a_term_in_capitals(store, stored, forbidden, text) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    add_concept(store, created, language=DE, terms=[term(stored, P), term(forbidden)])
    assert hits(store, [created], text) == []


@pytest.fixture
def analysed(monkeypatch, nlp_registry) -> tuple[list[str], list[str]]:
    """The terms whose forms were computed and the texts that were analysed."""
    terms: list[str] = []
    texts: list[str] = []
    compute, analyze = term_forms.compute_term_forms, nlp_registry.analyze

    def computed(nlp, language, entry, dictionary=None):
        terms.append(entry.text)
        return compute(nlp, language, entry, dictionary)

    def analysing(text, language):
        texts.append(text)
        return analyze(text, language)

    term_forms.TERM_FORMS._entries.clear()
    monkeypatch.setattr(term_forms, "compute_term_forms", computed)
    monkeypatch.setattr(nlp_registry, "analyze", analysing)
    return terms, texts


def test_irrelevant_approved_terms_are_not_analysed(store, nlp_registry, analysed) -> None:
    ids = [
        forbidding(store, term("in")),
        approving(store, "Datenbank Server", "Handbuch der Einrichtung"),
    ]
    assert hits(store, ids, "Wir sind in Berlin.", nlp=nlp_registry) == ["in"]
    assert analysed == ([], [])


def test_only_the_relevant_approved_term_is_analysed(store, nlp_registry, analysed) -> None:
    ids = [
        forbidding(store, term("user"), language=EN),
        approving(store, "user account", "sales report", language=EN),
    ]
    assert hits(store, ids, "The user is new.", EN, nlp_registry) == ["user"]
    # computing the forms analyses the term on its own
    assert analysed == (["user account"], ["The user is new.", "user account"])


@pytest.mark.parametrize(
    ("entry", "clean", "address"),
    [
        (
            term("file", match_inflections=True),
            "See the files now.",
            "See https://example.org/files/a now.",
        ),
        (
            term("GitHub", P, case_sensitive=True),
            "See github now.",
            "See https://github.com/a now.",
        ),
    ],
    ids=["base form", "casing"],
)
def test_addresses_are_protected(store, nlp_registry, entry, clean, address) -> None:
    ids = [domain(store, entry, language=EN)]
    assert len(hits(store, ids, clean, EN, nlp_registry)) == 1
    assert hits(store, ids, address, EN, nlp_registry) == []


def test_a_compound_in_an_address_is_protected(store) -> None:
    ids = [compounds(store)]
    assert hits(store, ids, "Der Handyvertrag.") == ["Handyvertrag"]
    assert hits(store, ids, "Siehe https://example.org/Handyvertrag dort.") == []


def test_a_forbidden_address_is_reported_only_when_it_is_the_whole_one(store) -> None:
    ids = [forbidding(store, term("info@alt.example.org"))]
    assert hits(store, ids, "An info@alt.example.org senden.") == ["info@alt.example.org"]
    assert hits(store, ids, "[Mail](mailto:info@alt.example.org)") == []


def test_a_hit_that_reaches_into_an_address_is_dropped(store) -> None:
    ids = [forbidding(store, term("siehe www"))]
    assert hits(store, ids, "Bitte siehe www dort.") == ["siehe www"]
    assert hits(store, ids, "siehe www.example.org") == []


def test_a_dropped_hit_displaces_nothing(store) -> None:
    ids = [
        forbidding(store, term("B"), term("A B", D), language=EN),
        approving(store, "B C", language=EN),
    ]
    (finding,) = findings(store, ids, "A B C", EN)
    assert (finding.span.text, finding.severity) == ("A B", "warning")


@pytest.mark.parametrize("model", [True, False], ids=["tokenizer", "no model"])
def test_japanese(store, nlp_registry, model) -> None:
    ids = [
        forbidding(store, term("ログイン"), language=JA),
        approving(store, "ログイン画面", language=JA),
    ]
    text = "ログイン画面を開く。ログインしてください。"
    (finding,) = findings(store, ids, text, JA, nlp_registry if model else None)
    assert finding.span.start == text.rindex("ログイン")


@pytest.mark.parametrize("model", [True, False], ids=["tokenizer", "no model"])
def test_japanese_casing_is_for_case_sensitive_terms_only(store, nlp_registry, model) -> None:
    approved = approving(store, "GitHub", language=JA)
    assert hits(store, [approved], "githubを使う。", JA, nlp_registry if model else None) == []


def test_a_capital_dotted_i_does_not_shift_approved_terms(store) -> None:
    ids = [
        forbidding(store, term("x", case_sensitive=True), language=JA),
        approving(store, "ログイン画面", language=JA),
    ]
    (finding,) = findings(store, ids, "İログイン画面x", JA)
    assert (finding.span.text, finding.span.start) == ("x", 7)


def test_a_capital_dotted_i_does_not_shift_hits(store) -> None:
    ids = [forbidding(store, term("x"), language=JA)]
    (finding,) = findings(store, ids, "İX", JA)
    assert (finding.span.text, finding.span.start) == ("X", 1)
    (hit,) = find_term("İX", JA, term("x"), nlp=None, dictionaries_dir=None)
    assert (hit.text, hit.start) == ("X", 1)


def test_chinese(store, nlp_registry) -> None:
    ids = [
        forbidding(store, term("登入"), language=ZH),
        approving(store, "登入器", language=ZH),
    ]
    text = "请使用登入器。不要使用登入功能。"
    (finding,) = findings(store, ids, text, ZH, nlp_registry)
    assert finding.span.start == text.rindex("登入")


@pytest.mark.parametrize(
    "change",
    [
        term("log in", P, process_status=ProcessStatus.CANDIDATE),
        term("log on", P),
    ],
    ids=["candidate", "text"],
)
def test_protection_follows_a_changed_term(store, change) -> None:
    forbidden = forbidding(store, term("log"), language=EN)
    approved = store.create_domain("Approved", owner_id=None).id
    concept = add_concept(store, approved, language=EN, terms=[term("log in", P)])
    ids = [forbidden, approved]
    assert hits(store, ids, "Please log in.", EN) == []
    given = SectionInput.from_section(concept.sections[0])
    change.id = given.terms[0].id
    store.save_section(
        concept.id,
        given.model_copy(update={"terms": [change]}),
        actor=Actor(user_id=1, is_admin=True),
    )
    assert hits(store, ids, "Please log in.", EN) == ["log"]


@pytest.mark.parametrize("text", ["", " \n", "&&&", "🙂 & 🙂"])
def test_odd_texts(store, text) -> None:
    ids = [forbidding(store, term("&")), approving(store, "AT&T")]
    assert hits(store, ids, text) == ["&"] * text.count("&")
    assert hits(store, [], text) == []


def test_check_takes_one_domain(store) -> None:
    created = forbidding(store, term("Konto"))
    checker = TerminologyChecker(store)
    analysis = TextAnalysis(None, "Das Konto.", DE)
    found = checker.check("Das Konto.", DE, created, owner_id=1, analysis=analysis)
    assert [f.span.text for f in found] == ["Konto"]

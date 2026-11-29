from pathlib import Path
from types import SimpleNamespace

import pytest

from app.checkers.replacement_en import generate_english, needed_article
from app.checkers.replacement_forms import Generated, generate
from app.checkers.term_forms import LoneAnalysis
from app.checkers.terminology import TerminologyChecker
from app.core.models import Finding, Language
from app.nlp import english_forms
from app.nlp.dictionaries import hunspell
from app.services.terminology import (
    ConceptTerm,
    PartOfSpeech,
    ProcessStatus,
    TermInput,
    TerminologyStore,
    UsageStatus,
)
from tests.terminology_helpers import add_concept

P, A, F = UsageStatus.PREFERRED, UsageStatus.ADMITTED, UsageStatus.FORBIDDEN
EN = Language.EN
VERB = PartOfSpeech.VERB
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
    nlp,
    language: Language = EN,
    dictionaries_dir: Path | None = DICTIONARIES,
) -> list[Finding]:
    checker = TerminologyChecker(store, nlp=nlp, dictionaries_dir=dictionaries_dir)
    return checker.check(text, language, domain_id, owner_id=1)


def summary(finding: Finding) -> tuple[str, list[str], bool]:
    return finding.span.text, finding.suggestions, finding.suggestions_base_form


def one(findings: list[Finding], text: str) -> Finding:
    (finding,) = findings
    assert text[finding.span.start:finding.span.end] == finding.span.text
    return finding


ROWS = [
    ("file", {}, "document", {}, "We opened two files.", "files", ["documents"], False),
    ("file", {}, "document", {}, "Files are missing.", "Files", ["Documents"], False),
    ("file", {"part_of_speech": VERB}, "submit", {"part_of_speech": VERB},
     "She filed the report.", "filed", ["submitted"], False),
    ("file", {"part_of_speech": VERB}, "submit", {"part_of_speech": VERB},
     "She is filing the report.", "filing", ["submitting"], False),
    ("file", {"part_of_speech": VERB}, "submit", {"part_of_speech": VERB},
     "She files the report.", "files", ["submits"], False),
    ("part of speech", {}, "word class", {}, "All parts of speech are listed.",
     "parts of speech", ["word classes"], False),
    ("virtual machine", {}, "part of speech", {}, "We started two virtual machines.",
     "virtual machines", ["parts of speech"], False),
    ("log in", {}, "sign in", {}, "She logged in yesterday.", "logged in", ["signed in"], False),
    ("big", {}, "large", {}, "This one is bigger.", "bigger", ["larger"], False),
    ("fast", {}, "easy", {}, "It is a faster way.", "a faster", ["an easier"], False),
    ("file", {}, "document", {"part_of_speech": VERB}, "We opened two files.", "files",
     ["document"], True),
    ("file", {}, "C++", {}, "We opened two files.", "files", ["C++"], True),
    ("file", {}, "sign-in", {}, "We opened two files.", "files", ["sign-in"], True),
    ("big", {}, "significant", {}, "This one is bigger.", "bigger", ["significant"], True),
    ("big", {}, "important", {}, "It is the biggest.", "biggest", ["important"], True),
    ("machine", {}, "VM", {}, "We started two machines.", "machines", ["VMs"], False),
    ("repository", {}, "GitHub", {}, "We checked the repositories.", "repositories",
     ["GitHubs"], False),
    ("file", {}, "iPhone", {}, "We opened two files.", "files", ["iPhones"], False),
    ("file", {}, "Superman", {}, "We opened two files.", "files", ["Supermen"], False),
    ("file", {}, "SuperMan", {}, "We opened two files.", "files", ["SuperMan"], True),
]


@pytest.mark.parametrize(
    ("forbidden", "forbidden_fields", "preferred", "preferred_fields", "text", "span",
     "suggestions", "flag"),
    ROWS,
)
def test_replacement_takes_the_form_of_the_hit(
    store, nlp_registry, forbidden, forbidden_fields, preferred, preferred_fields, text, span,
    suggestions, flag,
):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[
        term(preferred, P, **preferred_fields), inflected(forbidden, **forbidden_fields),
    ])
    finding = one(check(store, d, text, nlp_registry), text)
    assert summary(finding) == (span, suggestions, flag)


def test_each_admitted_replacement_is_generated_on_its_own(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[
        term("sign-in", A), term("record", A), inflected("file"),
    ])
    text = "We opened two files."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "files", ["records", "sign-in"], True
    )


def test_dictionary_only_hit_gets_no_form(store, nlp_registry, tmp_path):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("document", P), inflected("file")])
    text = "FILES are missing."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "FILES", ["document"], True
    )
    assert check(store, d, text, nlp_registry, dictionaries_dir=tmp_path) == []


def test_dictionary_only_hit_with_a_form_tag_gets_no_form(store, nlp_registry):
    # The pipeline reads "bases" as a plural of "basis"; only the dictionary gives "base".
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("foundation", P), inflected("base")])
    text = "The bases are old."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "bases", ["foundation"], True
    )


def test_capital_of_the_replacement_head_is_kept(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("Document", P), inflected("file")])
    text = "We opened two files."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "files", ["Documents"], False
    )


def _lone(*tokens: str, head_tag: str, head_index: int = 0) -> LoneAnalysis:
    spaces = (" ",) * (len(tokens) - 1) + ("",)
    return LoneAnalysis(tokens, head_tag, tokens, spaces, head_index)


def test_tag_must_belong_to_the_part_of_speech():
    verb_form = SimpleNamespace(tag_="VBZ")
    assert generate_english(verb_form, VERB, _lone("submit", head_tag="VERB"), None) == "submits"
    noun = _lone("document", head_tag="NOUN")
    assert generate_english(verb_form, PartOfSpeech.NOUN, noun, None) is None
    assert generate_english(SimpleNamespace(tag_="NNS"), PartOfSpeech.NOUN, noun, None) == (
        "documents"
    )


def test_head_of_several_tokens_must_have_a_form():
    plural = SimpleNamespace(tag_="NNS")
    english = hunspell("en", DICTIONARIES)
    assert generate_english(
        plural, PartOfSpeech.NOUN, _lone("word", "class", head_tag="NOUN", head_index=1), english
    ) == "word classes"
    assert generate_english(
        plural, PartOfSpeech.NOUN, _lone("word", "class", head_tag="ADP", head_index=1), english
    ) is None


def test_stored_part_of_speech_must_fit_the_head_of_the_hit(nlp_registry):
    # The pipeline's coarse and fine tags agree in practice; a hand-made head that
    # disagrees shows the check of the stored part of speech on its own.
    def hit(pos: str) -> SimpleNamespace:
        head_token = SimpleNamespace(pos_=pos, tag_="NNS")
        return SimpleNamespace(
            span=SimpleNamespace(root=head_token, text="files", start_char=0, end_char=5)
        )

    noun = ConceptTerm(
        id=1, uid="u1", text="document", usage_status=P,
        process_status=ProcessStatus.ACTIVE, part_of_speech=PartOfSpeech.NOUN,
    )
    options = {"text": "files", "language": EN, "nlp": nlp_registry, "dictionary": None}
    assert generate(hit("NOUN"), noun, **options) == Generated("documents", 0, 5)
    assert generate(hit("VERB"), noun, **options) is None


@pytest.mark.parametrize(
    ("preferred", "expected"),
    [
        ("information", ["information"]),
        ("software", ["software"]),
        ("feedback", ["feedback"]),
        ("sheep", ["sheep"]),
        ("document", ["documents"]),
        ("part", ["parts"]),
    ],
)
def test_a_noun_without_a_plural_keeps_its_form(store, nlp_registry, preferred, expected):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term(preferred, P), inflected("note")])
    text = "We read the notes."
    assert summary(one(check(store, d, text, nlp_registry), text)) == ("notes", expected, False)


def test_without_a_dictionary_a_noun_that_may_be_its_own_plural_declines(
    store, nlp_registry, tmp_path
):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("part", P), inflected("note")])
    text = "We read the notes."
    assert summary(one(check(store, d, text, nlp_registry, dictionaries_dir=tmp_path), text)) == (
        "notes", ["part"], True
    )


def test_library_failure_keeps_the_base_form(store, nlp_registry, monkeypatch):
    monkeypatch.setattr(english_forms, "inflect", lambda lemma, tag: None)
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("document", P), inflected("file")])
    text = "We opened two files."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "files", ["document"], True
    )


def test_round_trip_declines(store, nlp_registry, monkeypatch):
    monkeypatch.setattr(english_forms, "inflect", lambda lemma, tag: "documentz")
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("document", P), inflected("file")])
    text = "We opened two files."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "files", ["document"], True
    )


def test_round_trip_through_the_dictionary(store, nlp_registry, monkeypatch, tmp_path):
    monkeypatch.setattr(english_forms, "lemmas", lambda form, part: frozenset())
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("document", P), inflected("file")])
    text = "We opened two files."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "files", ["documents"], False
    )
    assert summary(one(check(store, d, text, nlp_registry, dictionaries_dir=tmp_path), text)) == (
        "files", ["document"], True
    )


def test_grown_span_is_taken_back(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("easy", P), inflected("fast")])
    add_concept(store, d, language=EN, terms=[term("a")])
    text = "It is a faster way."
    findings = check(store, d, text, nlp_registry)
    assert [summary(f) for f in findings] == [("a", [], False), ("faster", ["easy"], True)]
    assert all(text[f.span.start:f.span.end] == f.span.text for f in findings)


def test_several_replacements_share_one_span(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[
        term("quick", A), term("easy", A), inflected("fast"),
    ])
    text = "It is a faster way."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "faster", ["easy", "quicker"], True
    )


def test_article_for_a_base_form_hit(store, nlp_registry):
    switched_on, switched_off = domain(store, "On"), domain(store, "Off")
    add_concept(store, switched_on, language=EN, terms=[term("archive", P), inflected("file")])
    add_concept(store, switched_off, language=EN, terms=[term("archive", P), term("file")])
    cases = [
        (switched_on, "Open a file now.", ("a file", ["an archive"], False)),
        (switched_on, "Open the file now.", ("file", ["archive"], False)),
        (switched_on, "A file is open.", ("A file", ["An archive"], False)),
        (switched_off, "Open a file now.", ("file", ["archive"], False)),
    ]
    for domain_id, text, expected in cases:
        assert summary(one(check(store, domain_id, text, nlp_registry), text)) == expected

    add_concept(store, switched_on, language=EN, terms=[term("a")])
    text = "Open a file now."
    findings = check(store, switched_on, text, nlp_registry)
    assert [summary(f) for f in findings] == [("a", [], False), ("file", ["archive"], False)]


def test_article_for_a_base_form_hit_when_one_replacement_keeps_it(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[
        term("document", A), term("archive", A), inflected("file"),
    ])
    text = "Open a file."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "file", ["archive", "document"], False
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("It is a\nfaster way.", ("faster", ["easier"], False)),
        ("It is a  faster way.", ("a  faster", ["an  easier"], False)),
        ("It is a\tfaster way.", ("a\tfaster", ["an\teasier"], False)),
    ],
)
def test_article_is_separated_by_spaces_or_tabs(store, nlp_registry, text, expected):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("easy", P), inflected("fast")])
    assert summary(one(check(store, d, text, nlp_registry), text)) == expected


def test_article_for_a_base_form_hit_the_exact_pass_misses(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("archive", P), inflected("files")])
    text = "Open a file now."
    assert summary(one(check(store, d, text, nlp_registry), text)) == (
        "a file", ["an archive"], False
    )


def test_message_quotes_the_hit(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=EN, terms=[term("easy", P), inflected("fast")])
    finding = one(check(store, d, "It is a faster way.", nlp_registry), "It is a faster way.")
    assert finding.span.text == "a faster"
    assert finding.message == "Use 'easy' instead of 'faster'."


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        *[(word, "an") for word in ("easier", "hour", "honest", "uninstalled", "unindexed", "unidentified", "onerous", "oneiric")],
        *[
            (word, "a")
            for word in (
                "user", "unit", "unique", "utilized", "usable", "one-off", "European",
                "document", "unary", "unanimous", "unidirectional", "unilateral", "Unix", "one", "once", "oneness", "ones",
            )
        ],
        ("SQL", None),
        ("URL", None),
        *[(word, None) for word in ("8-bit", "X-ray", "e-mail", "x", "3D", "'quoted")],
    ],
)
def test_article_rule(word, expected):
    assert needed_article(word) == expected


@pytest.mark.parametrize(
    ("language", "forbidden", "preferred", "text", "span"),
    [
        (Language.DE, "Datei", "Dokument", "Wir prüfen die Dateien.", "Dateien"),
        (Language.FR, "machine virtuelle", "VM", "Nous lançons des machines virtuelles.",
         "machines virtuelles"),
        (Language.ES, "correo electrónico", "mensaje", "Envíe los correos electrónicos.",
         "correos electrónicos"),
        (Language.IT, "applicazione", "app", "Abbiamo due applicazioni.", "applicazioni"),
    ],
)
def test_other_languages_keep_the_base_form(
    store, nlp_registry, language, forbidden, preferred, text, span
):
    d = domain(store)
    add_concept(store, d, language=language, terms=[term(preferred, P), inflected(forbidden)])
    finding = one(check(store, d, text, nlp_registry, language), text)
    assert summary(finding) == (span, [preferred], True)


@pytest.mark.parametrize(
    ("preferred", "span", "suggestion"),
    [
        ("8-bit picture", "image", "8-bit picture"),
        ("X-ray", "image", "X-ray"),
        ("e-mail", "image", "e-mail"),
        ("picture", "an image", "a picture"),
    ],
)
def test_article_is_left_alone_when_its_sound_cannot_be_told(
    store, nlp_registry, preferred, span, suggestion
):
    text = "I drew an image."
    domain_id = domain(store)
    add_concept(store, domain_id, language=EN, terms=[term(preferred, P), inflected("image")])
    finding = one(check(store, domain_id, text, nlp_registry), text)
    assert (finding.span.text, finding.suggestions) == (span, [suggestion])


NOUN, ADJ = PartOfSpeech.NOUN, PartOfSpeech.ADJECTIVE


@pytest.mark.parametrize(
    ("preferred", "part", "forbidden", "forbidden_part", "text"),
    [
        ("reboot", None, "file", None, "She filed it."),
        ("reboot", VERB, "file", VERB, "She filed it."),
        ("close", None, "file", None, "She filed it."),
        ("repo", None, "file", None, "We opened two files."),
        ("delete", None, "file", None, "She filed it."),
        ("document", None, "file", None, "We opened two files."),
        ("word class", None, "file", None, "We opened two files."),
        ("C++", None, "file", None, "We opened two files."),
        ("sign-in", None, "file", None, "We opened two files."),
        ("easy", ADJ, "big", ADJ, "This one is bigger."),
        ("significant", ADJ, "big", ADJ, "This one is bigger."),
        ("quickly", PartOfSpeech.ADVERB, "file", None, "We opened two files."),
        ("document", PartOfSpeech.ADVERB, "file", None, "We opened two files."),
    ],
)
def test_the_term_check_agrees_with_the_generator(
    store, nlp_registry, preferred, part, forbidden, forbidden_part, text
):
    from app.checkers.replacement_en import can_generate
    from app.checkers.term_forms import stem_dictionary

    domain_id = domain(store)
    add_concept(
        store, domain_id, language=EN,
        terms=[
            term(preferred, P, part_of_speech=part),
            inflected(forbidden, part_of_speech=forbidden_part),
        ],
    )
    draft = ConceptTerm(
        id=0, uid="", text=preferred, usage_status=P, process_status=ProcessStatus.ACTIVE,
        part_of_speech=part,
    )
    (finding,) = check(store, domain_id, text, nlp_registry)
    dictionary = stem_dictionary(EN, DICTIONARIES)
    assert can_generate(nlp_registry, draft, dictionary) is (not finding.suggestions_base_form)


def test_the_past_of_be_is_not_generated(store, nlp_registry):
    domain_id = domain(store)
    add_concept(
        store, domain_id, language=EN,
        terms=[term("be", P), inflected("remain")],
    )
    (finding,) = check(store, domain_id, "We remained ready.", nlp_registry)
    assert finding.suggestions == ["be"]
    assert finding.suggestions_base_form
    (finding,) = check(store, domain_id, "It is remaining ready.", nlp_registry)
    assert finding.suggestions == ["being"]

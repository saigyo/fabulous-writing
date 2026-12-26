from itertools import count

import pytest

from app.checkers import terminology
from app.checkers.terminology import TerminologyChecker
from app.checkers.token_matching import MATCHERS
from app.core.models import Finding, Language, Severity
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
JA = Language.JA
INFLECTED = {"match_inflections": True}
IN_COMPOUNDS = {"match_compounds": True}


@pytest.fixture
def store(db) -> TerminologyStore:
    return TerminologyStore(db)


_NAMES = count()


def domain(
    store: TerminologyStore, *concepts: list[TermInput], language=JA, definition: str = ""
) -> int:
    created = store.create_domain(f"Dev {next(_NAMES)}", owner_id=None).id
    for terms in concepts:
        add_concept(store, created, language=language, terms=terms, definition=definition)
    return created


def term(text: str, usage: UsageStatus = P, **fields) -> TermInput:
    return TermInput(text=text, usage_status=usage, **fields)


def spelled(text: str, usage: UsageStatus = P, **fields) -> TermInput:
    return term(text, usage, match_spellings=True, **fields)


def check(store: TerminologyStore, nlp, text: str, *domain_ids: int, language=JA) -> list[Finding]:
    per_domain = TerminologyChecker(store, nlp=nlp).check_domains(
        text, language, domain_ids, owner_id=1
    )
    findings = [finding for group in per_domain for finding in group]
    for finding in findings:
        assert finding.span.text == text[finding.span.start : finding.span.end]
    return findings


@pytest.fixture
def found(store, nlp_registry):
    """The findings in one domain that has a concept for each list of terms."""

    def find(text: str, *concepts: list[TermInput], **fields) -> list[Finding]:
        return check(store, nlp_registry, text, domain(store, *concepts, **fields))

    return find


def test_preferred_term_reports_other_spellings(found) -> None:
    (finding,) = found(
        "A B\n\n 引越し業者に頼む。", [spelled("引っ越し")], definition="住まいを移すこと。"
    )
    assert finding.message == "Use '引っ越し' instead of '引越し'. 住まいを移すこと。"
    assert (finding.span.text, finding.span.start) == ("引越し", 6)
    assert (finding.suggestions, finding.suggestions_base_form) == (["引っ越し"], False)
    assert finding.severity == Severity.ERROR
    assert finding.term.usage_status == "preferred"


@pytest.mark.parametrize(("usage", "severity"), [(F, Severity.ERROR), (D, Severity.WARNING)])
def test_forbidden_and_deprecated_terms(found, usage, severity) -> None:
    (finding,) = found(
        "サーバを使う。", [term("ホスト"), spelled("サーバー", usage, status_reason="曖昧。")]
    )
    assert finding.message == "Use 'ホスト' instead of 'サーバ'. 曖昧。"
    assert finding.suggestions == ["ホスト"]
    assert finding.severity == severity


@pytest.mark.parametrize("usage", [P, F])
def test_a_hit_is_quoted_as_it_is_written(found, usage) -> None:
    (finding,) = found("ユーザ 登録を行う。", [spelled("ユーザー登録", usage)], [term("申請")])
    assert finding.span.text == "ユーザ 登録"
    assert "'ユーザ 登録'" in finding.message


@pytest.mark.parametrize(
    ("text", "span", "suggestion"),
    [
        ("会議を行なった。", "行なっ", "行っ"),
        ("会議を行なって、", "行なっ", "行っ"),
        ("会議を行なわない。", "行なわ", "行わ"),
    ],
)
def test_inflected_replacement(found, text, span, suggestion) -> None:
    (finding,) = found(text, [spelled("行う", **INFLECTED)])
    assert finding.span.text == span
    assert (finding.suggestions, finding.suggestions_base_form) == ([suggestion], False)


def test_declined_replacement_is_marked_as_a_base_form(found) -> None:
    (finding,) = found("会議が行なわれる。", [spelled("行う", **INFLECTED)])
    assert (finding.suggestions, finding.suggestions_base_form) == (["行う"], True)


def test_inflected_forms_need_their_switch(found) -> None:
    assert found("会議を行なった。", [spelled("行う")]) == []
    (finding,) = found("会議を行なうことにした。", [spelled("行う")])
    assert finding.span.text == "行なう"


@pytest.mark.parametrize(
    ("text", "noun"), [("会議を行なった。", "行う"), ("データを読取った。", "読み取り")]
)
def test_the_part_of_speech_limits_inflected_hits(found, text, noun) -> None:
    assert found(text, [spelled(noun, **INFLECTED, part_of_speech=PartOfSpeech.NOUN)]) == []
    assert len(found(text, [spelled(noun, **INFLECTED)])) == 1


@pytest.mark.parametrize(
    ("text", "noun", "spelling"),
    [
        ("ユーザ登録する。", "ユーザー登録", "ユーザ登録"),
        ("お問合せください。", "問い合わせ", "問合せ"),
    ],
)
@pytest.mark.parametrize("switches", [{}, INFLECTED])
def test_the_part_of_speech_does_not_limit_the_own_form(
    found, text, noun, spelling, switches
) -> None:
    # the tokenizer reads these nouns as verbs
    (finding,) = found(text, [spelled(noun, **switches, part_of_speech=PartOfSpeech.NOUN)])
    assert finding.span.text == spelling


def test_the_replacement_can_cover_the_particle(found) -> None:
    (finding,) = found("本を行なって、", [term("読む"), spelled("行う", F, **INFLECTED)])
    assert finding.span.text == "行なって"
    assert (finding.suggestions, finding.suggestions_base_form) == (["読んで"], False)


def test_the_particle_is_given_back_to_another_finding(found) -> None:
    findings = found(
        "本を行なって、", [term("読む"), spelled("行う", F, **INFLECTED)], [term("て", F)]
    )
    assert [(f.span.text, f.suggestions, f.suggestions_base_form) for f in findings] == [
        ("行なっ", ["読む"], True),
        ("て", [], False),
    ]


def test_existing_replacements_do_not_change(found) -> None:
    (finding,) = found("会議を行なった。", [term("行う"), term("行なう", F, **INFLECTED)])
    assert (finding.suggestions, finding.suggestions_base_form) == (["行う"], True)


def test_compound(found) -> None:
    text = "ウェブサーバを使う。"
    (finding,) = found(text, [spelled("サーバー", **IN_COMPOUNDS)], definition="計算機。")
    assert finding.message == "'ウェブサーバ' contains 'サーバ'. Use 'サーバー' instead. 計算機。"
    assert finding.suggestions == []
    assert finding.severity == Severity.ERROR
    assert found(text, [spelled("サーバー")]) == []
    assert found("Webサーバを使う。", [spelled("Web サーバー", **IN_COMPOUNDS)]) == []
    (finding,) = found(text, [term("ホスト"), spelled("サーバー", F, **IN_COMPOUNDS)])
    assert finding.message == "'ウェブサーバ' contains 'サーバ'. Use 'ホスト' instead."
    assert finding.suggestions == []


@pytest.mark.parametrize(
    ("text", "concepts"),
    [
        ("サーバを使う。", [[spelled("サーバー")], [term("サーバ", A)]]),
        ("ウェブサーバを使う。", [[spelled("サーバー", **IN_COMPOUNDS)], [term("サーバ", A)]]),
        ("会議を行なった。", [[spelled("行う", **INFLECTED), term("行なう", A)]]),
        ("会議を行った。", [[term("行う"), spelled("行なう", F, **INFLECTED)]]),
        # the dictionary form, with and without the space of the text
        (
            "Web サーバを使った。",
            [[spelled("Web サーバーを使う", **INFLECTED), term("Web サーバを使う", A)]],
        ),
        (
            "Web サーバを使った。",
            [[spelled("Web サーバーを使う", **INFLECTED), term("Webサーバを使う", A)]],
        ),
        # only the text as written is the admitted term, not the word found or its dictionary form
        ("ユーザ 登録を行う。", [[spelled("ユーザー登録"), term("ユーザ 登録", A)]]),
        # only the word found is the admitted term
        ("ウェブｻｰﾊﾞを使う。", [[spelled("サーバー", **IN_COMPOUNDS), term("ｻｰﾊﾞ", A)]]),
    ],
)
def test_accepted_spellings(found, text, concepts) -> None:
    assert found(text, *concepts) == []


def test_a_forbidden_spelling_gives_the_same_findings_with_the_switch(store, nlp_registry) -> None:
    created = store.create_domain("Dev", owner_id=None).id
    concept = add_concept(
        store, created, language=JA, terms=[spelled("サーバー"), term("サーバ", F)]
    )

    def findings() -> list[dict]:
        found = check(store, nlp_registry, "サーバを使う。", created)
        return [finding.model_dump(exclude={"id"}) for finding in found]

    switched_on = findings()
    (section,) = concept.sections
    terms = [
        TermInput.from_term(t).model_copy(update={"match_spellings": False}) for t in section.terms
    ]
    store.save_section(
        concept.id,
        SectionInput(language=JA, id=section.id, revision=section.revision, terms=terms),
        actor=Actor(user_id=1, is_admin=True),
    )
    (saved,) = store.get_concept(concept.id, owner_id=1).sections
    assert not any(t.match_spellings for t in saved.terms)
    assert len(switched_on) == 1
    assert findings() == switched_on


@pytest.mark.parametrize(
    ("text", "concepts"),
    [
        ("サーバを使う。", [[spelled("サーバー"), term("サーバ", D, status_reason="理由。")]]),
        ("サーバを使う。", [[spelled("サーバー", F)], [term("サーバ", D, status_reason="理由。")]]),
        (
            "会議を行なった。",
            [
                [spelled("行う", F, **INFLECTED)],
                [term("行なう", D, status_reason="理由。", **INFLECTED)],
            ],
        ),
        # the finding of the second term has grown to 行なって
        (
            "本を行なって、",
            [
                [spelled("行う", F, **INFLECTED)],
                [term("読む"), term("行なう", D, status_reason="理由。", **INFLECTED)],
            ],
        ),
        (
            "ウェブサーバを使う。",
            [
                [spelled("サーバー", F, **IN_COMPOUNDS)],
                [term("サーバ", D, status_reason="理由。", **IN_COMPOUNDS)],
            ],
        ),
    ],
)
def test_own_entries_win(found, text, concepts) -> None:
    (finding,) = found(text, *concepts)
    assert finding.severity == Severity.WARNING
    assert "理由。" in finding.message


def test_a_spelling_reported_in_a_compound_is_left_to_that_term(found) -> None:
    both = [
        term("ホスト"),
        spelled("サーバー", F, **IN_COMPOUNDS),
        spelled("サーバ", F, **IN_COMPOUNDS),
    ]
    (finding,) = found("ウェブサーバを使う。", both)
    assert finding.term.text == "サーバ"


def test_a_finding_for_another_part_of_the_compound_does_not_hide_a_spelling(found) -> None:
    findings = found(
        "ウェブサーバを使う。",
        [spelled("サーバー", F, **IN_COMPOUNDS)],
        [term("ウェブ", F, **IN_COMPOUNDS)],
    )
    assert {f.message for f in findings} == {
        "'ウェブサーバ' contains 'サーバ'.",
        "'ウェブサーバ' contains 'ウェブ'.",
    }


def test_an_entry_that_does_not_find_the_word_leaves_it_to_the_spelling(found) -> None:
    # 読込み is cut differently on its own, so the second term does not find 再読込み.
    (finding,) = found(
        "設定を再読込みする。",
        [spelled("読み込み", F, **IN_COMPOUNDS)],
        [term("読込み", F, **IN_COMPOUNDS)],
    )
    assert finding.message == "'再読込み' contains '読込み'."


@pytest.mark.parametrize(
    ("text", "terms", "suggestions"),
    [
        (
            "ウェブサーバを使う。",
            [spelled("ウェブサーバー", **IN_COMPOUNDS), spelled("サーバー", **IN_COMPOUNDS)],
            ["ウェブサーバー"],
        ),
        (
            "ユーザ登録を行う。",
            [spelled("ユーザー登録"), spelled("ユーザー")],
            ["ユーザー登録"],
        ),
    ],
)
def test_the_longer_preferred_term_wins(found, text, terms, suggestions) -> None:
    for order in (terms, terms[::-1]):
        (finding,) = found(text, *([t] for t in order))
        assert finding.suggestions == suggestions


def test_a_dropped_preferred_hit_does_not_hide_a_shorter_one(found) -> None:
    findings = found(
        "ユーザ登録を行う。", [spelled("ユーザー登録")], [spelled("ユーザー")], [term("登録", F)]
    )
    assert [f.span.text for f in findings] == ["ユーザ", "登録"]


@pytest.mark.parametrize(
    "part", [spelled("サーバー", F, **IN_COMPOUNDS), spelled("サーバー", **IN_COMPOUNDS)]
)
def test_a_forbidden_whole_word_wins_over_a_part(found, part) -> None:
    (finding,) = found("ウェブサーバを使う。", [spelled("ウェブサーバー", F)], [part])
    assert finding.message == "'ウェブサーバ' is forbidden."


def test_an_inflected_hit_wins_over_another_spelling(found) -> None:
    (finding,) = found(
        "会議を行なった。",
        [term("会議を行なう", F, **INFLECTED)],
        [spelled("行う", F, **INFLECTED)],
    )
    assert finding.span.text == "会議を行なっ"


def test_one_finding_per_term_and_place(found) -> None:
    (finding,) = found("共有メモリを使う。", [spelled("メモリー", **IN_COMPOUNDS)])
    assert finding.message == "Use 'メモリー' instead of 'メモリ'."


@pytest.mark.parametrize(
    ("text", "reported", "approved"),
    [
        ("引越し業者に頼む。", spelled("引っ越し"), "引越し業者"),
        ("会議を行なった。", spelled("行う", **INFLECTED), "会議を行なう"),
        ("会議を行なった。", spelled("行う", F, **INFLECTED), "会議を行なう"),
        ("会議を行なってみた。", spelled("行う", **INFLECTED), "行なってみる"),
        ("ウェブサーバを使う。", spelled("サーバー", **IN_COMPOUNDS), "ウェブサーバ"),
        (
            "予備の Web サーバを使った。",
            spelled("Web サーバーを使う", **INFLECTED),
            "予備の Web サーバを使う",
        ),
        # not judged as a hit about casing
        ("webサーバ名を使う。", spelled("Webサーバー", case_sensitive=True), "Webサーバ名"),
    ],
)
def test_protection(store, nlp_registry, text, reported, approved) -> None:
    alone, protecting = domain(store, [reported]), domain(store, [term(approved, A)])
    together = domain(store, [reported], [term(approved, A)])
    assert len(check(store, nlp_registry, text, alone)) == 1
    assert check(store, nlp_registry, text, together) == []
    assert check(store, nlp_registry, text, alone, protecting) == []


def test_admitted_and_candidate_terms_have_no_other_spellings(found) -> None:
    assert found("サーバを使う。", [spelled("サーバー", A)]) == []
    assert found("サーバを使う。", [spelled("サーバー", process_status=ProcessStatus.CANDIDATE)]) == []


@pytest.mark.parametrize(
    ("language", "word", "text", "models"),
    [
        (Language.ZH, "经理", "经理和总经理来了。", True),
        (Language.DE, "Photo", "Das Photo, das Foto und das Fotoalbum.", True),
        (JA, "サーバー", "サーバとサーバーとウェブサーバ。", False),
    ],
)
def test_switch_has_no_effect(store, nlp_registry, language, word, text, models) -> None:
    nlp = nlp_registry if models else NlpRegistry({})
    switches = {**INFLECTED, **IN_COMPOUNDS}
    on, off = (
        [
            (f.message, f.span.start)
            for f in check(
                store, nlp, text, domain(store, [entry], language=language), language=language
            )
        ]
        for entry in (spelled(word, F, **switches), term(word, F, **switches))
    )
    assert on == off != []


@pytest.mark.parametrize(
    ("language", "word", "text"),
    [
        (Language.DE, "Foto", "Das Foto."),
        (Language.FR, "photo", "La photo."),
        (JA, "サーバー", "サーバーを使う。"),
    ],
)
def test_the_pass_loads_no_pipeline_without_a_term(
    store, nlp_registry, monkeypatch, language, word, text
) -> None:
    d = domain(store, [term(word, F)], language=language)
    loaded = []
    get = nlp_registry.get
    monkeypatch.setattr(nlp_registry, "get", lambda code: loaded.append(code) or get(code))

    def loads() -> int:
        loaded.clear()
        assert len(check(store, nlp_registry, text, d, language=language)) == 1
        return len(loaded)

    with_the_pass = loads()
    monkeypatch.setattr(TerminologyChecker, "_check_spellings", lambda *args: None)
    assert with_the_pass == loads()


def test_index_is_built_once_and_only_when_needed(store, nlp_registry, monkeypatch) -> None:
    built = []
    original = terminology.spelling_index

    def counted(*args, **kwargs):
        built.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(terminology, "spelling_index", counted)
    MATCHERS.clear()
    assert check(store, nlp_registry, "サーバを使う。", domain(store, [term("サーバー")])) == []
    for language in (Language.ZH, Language.DE):
        other = domain(store, [spelled("Server")], language=language)
        assert check(store, nlp_registry, "Server", other, language=language) == []
    assert built == []
    switched_on = domain(store, [spelled("サーバー")])
    for text in ("サーバを使う。", "このサーバは古い。"):
        assert len(check(store, nlp_registry, text, switched_on)) == 1
    assert len(built) == 1

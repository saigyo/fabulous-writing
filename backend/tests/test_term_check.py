import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.checkers.term_check import (
    LONE_READING_LANGUAGES,
    ExampleResult,
    TermCheckRequest,
    check_term,
)
from app.checkers.term_forms import TERM_FORMS, analyse_lone, part_of_speech_of
from app.core.models import Language
from app.nlp.registry import NlpRegistry
from app.services.terminology import PartOfSpeech, UsageStatus

DATA = Path(__file__).parent / "data"
DICTIONARIES = Path(__file__).parent.parent / "dictionaries"
NOUN, VERB = PartOfSpeech.NOUN, PartOfSpeech.VERB
EN, DE, FR, ES, IT, JA, ZH = (
    Language.EN,
    Language.DE,
    Language.FR,
    Language.ES,
    Language.IT,
    Language.JA,
    Language.ZH,
)


def check(
    nlp,
    language: Language,
    text: str,
    context: str = "",
    usage: UsageStatus = UsageStatus.FORBIDDEN,
    dictionaries_dir: Path | None = DICTIONARIES,
    part_of_speech: PartOfSpeech | None = None,
):
    request = TermCheckRequest(
        language=language,
        text=text,
        context=context,
        usage_status=usage,
        part_of_speech=part_of_speech,
    )
    return check_term(request, nlp=nlp, dictionaries_dir=dictionaries_dir)


def recognised(result) -> list[tuple[PartOfSpeech, str]]:
    return [(entry.part_of_speech, entry.source) for entry in result.recognised]


@pytest.mark.parametrize("language", [DE, IT])
def test_lone_reading_accuracy(nlp_registry, language):
    terms = json.loads((DATA / f"lone_reading_{language.value}.json").read_text("utf-8"))
    right = sum(
        part_of_speech_of(analyse_lone(nlp_registry, language, term["text"]).head_tag)
        == PartOfSpeech(term["part_of_speech"])
        for term in terms
    )
    assert (right / len(terms) >= 0.95) == (language in LONE_READING_LANGUAGES)


def test_english_two_readings(nlp_registry):
    result = check(nlp_registry, EN, "file")
    assert recognised(result) == [(NOUN, "dictionary"), (VERB, "dictionary")]
    assert result.known is True
    assert result.base_form is None
    assert result.example is None
    assert result.needs_example is False
    assert (result.inflections, result.compounds) == ("supported", "unsupported")


def test_english_unknown(nlp_registry):
    result = check(nlp_registry, EN, "dockerize")
    assert recognised(result) == []
    assert result.known is False
    assert result.needs_example is True


def test_english_inflected(nlp_registry):
    assert check(nlp_registry, EN, "files").base_form == "file"


def test_english_example(nlp_registry):
    result = check(nlp_registry, EN, "file", context="We filed the report.")
    assert result.example is not None
    assert result.example.found is True
    assert (result.example.matched, result.example.part_of_speech, result.example.base_form) == (
        "filed",
        VERB,
        "file",
    )
    assert recognised(result)[0] == (VERB, "example")
    assert recognised(result)[1:] == [(NOUN, "dictionary"), (VERB, "dictionary")]


def test_exact_or_base_form_hit_comes_before_a_compound(nlp_registry):
    result = check(nlp_registry, Language.DE, "Datei", context="Die Dateiliste zeigt jede Datei.")
    assert result.example is not None
    assert (result.example.found, result.example.matched) == (True, "Datei")


def test_compound_is_reported_when_it_is_the_only_hit(nlp_registry):
    result = check(nlp_registry, Language.DE, "Datei", context="Die Dateiliste zeigt alles.")
    assert result.example is not None
    assert (result.example.found, result.example.matched) == (True, "Dateiliste")


def test_english_example_without_the_term(nlp_registry):
    result = check(nlp_registry, EN, "file", context="Nothing here.")
    assert result.example is not None
    assert result.example.found is False
    assert result.example.matched == ""
    assert result.needs_example is False


def test_english_phrase(nlp_registry):
    result = check(nlp_registry, EN, "part of speech")
    assert recognised(result) == [(NOUN, "phrase")]
    assert result.known is None
    assert result.base_form is None
    assert result.needs_example is True


def test_french(nlp_registry):
    result = check(nlp_registry, FR, "fichier")
    assert recognised(result) == [(NOUN, "dictionary")]
    assert result.known is None
    assert result.needs_example is False


def test_french_not_listed(nlp_registry):
    result = check(nlp_registry, FR, "envoyer")
    assert recognised(result) == []
    assert result.known is None
    assert result.needs_example is True


def test_french_inflected(nlp_registry):
    assert check(nlp_registry, FR, "fichiers").base_form == "fichier"


def test_french_example(nlp_registry):
    example = check(nlp_registry, FR, "fichier", context="Nous ouvrons les fichiers.").example
    assert example is not None and example.found is True
    assert (example.matched, example.part_of_speech, example.base_form) == (
        "fichiers",
        NOUN,
        "fichier",
    )


def test_spanish_listed(nlp_registry):
    result = check(nlp_registry, ES, "archivo")
    assert recognised(result) == [(NOUN, "dictionary")]
    assert result.known is None


def test_spanish_not_listed(nlp_registry):
    result = check(nlp_registry, ES, "dockerizar")
    assert recognised(result) == []
    assert result.known is None
    assert result.needs_example is True


def test_japanese_verb(nlp_registry):
    result = check(nlp_registry, JA, "読み込む")
    assert recognised(result) == [(VERB, "dictionary")]
    assert result.known is True
    assert result.base_form is None


def test_japanese_unknown(nlp_registry):
    assert check(nlp_registry, JA, "クバネティス").known is False


def test_japanese_example(nlp_registry):
    example = check(nlp_registry, JA, "読み込む", context="設定を読み込みました。").example
    assert example is not None and example.found is True
    assert (example.matched, example.part_of_speech, example.base_form) == (
        "読み込み",
        VERB,
        "読み込む",
    )


def test_japanese_proper_noun_is_listed_as_noun(nlp_registry):
    assert recognised(check(nlp_registry, JA, "東京")) == [(NOUN, "dictionary")]


def test_japanese_inflected(nlp_registry):
    assert check(nlp_registry, JA, "美しく").base_form == "美しい"


def test_italian(nlp_registry):
    result = check(nlp_registry, IT, "applicazione")
    assert recognised(result) == []
    assert result.known is None
    assert result.needs_example is True


def test_italian_example(nlp_registry):
    result = check(nlp_registry, IT, "applicazione", context="Abbiamo due applicazioni.")
    example = result.example
    assert example is not None and example.found is True
    assert (example.matched, example.part_of_speech, example.base_form) == (
        "applicazioni",
        NOUN,
        "applicazione",
    )
    assert result.needs_example is False


def test_italian_missing_model():
    result = check(NlpRegistry({"it": "xx_bogus_model"}), IT, "applicazione")
    assert result.inflections == "no_model"


def test_preferred_draft_is_matched_like_a_forbidden_one(nlp_registry):
    context = "Wir prüfen die Dateien."
    preferred = check(nlp_registry, DE, "Datei", context=context, usage=UsageStatus.PREFERRED)
    forbidden = check(nlp_registry, DE, "Datei", context=context)
    assert preferred.example is not None and preferred.example.found is True
    assert preferred.example == forbidden.example


def test_german_lone_reading_when_measured_good_enough(nlp_registry, monkeypatch):
    monkeypatch.setattr("app.checkers.term_check.LONE_READING_LANGUAGES", frozenset({DE}))
    result = check(nlp_registry, DE, "Datei")
    assert recognised(result) == [(NOUN, "phrase")]
    assert result.needs_example is True


def test_term_check_leaves_the_term_cache_alone(nlp_registry):
    before = len(TERM_FORMS)
    result = check(nlp_registry, DE, "Datei", context="Gestern prüften wir alle Dateien.")
    assert result.example is not None and result.example.matched == "Dateien"
    assert len(TERM_FORMS) == before


def test_german(nlp_registry):
    result = check(nlp_registry, DE, "Datei")
    assert result.known is None
    assert result.needs_example is True
    expected = [(NOUN, "phrase")] if DE in LONE_READING_LANGUAGES else []
    assert recognised(result) == expected
    assert result.base_form is None
    assert (result.inflections, result.compounds) == ("supported", "supported")


def test_german_inflected(nlp_registry):
    result = check(nlp_registry, DE, "Dateien")
    assert result.base_form == ("datei" if DE in LONE_READING_LANGUAGES else None)


def test_german_example(nlp_registry):
    result = check(nlp_registry, DE, "Datei", context="Wir prüfen die Dateien.")
    example = result.example
    assert example is not None and example.found is True
    assert (example.matched, example.part_of_speech, example.base_form) == ("Dateien", NOUN, "Datei")
    assert result.needs_example is False


def test_example_found_through_the_dictionary_has_no_part_of_speech(nlp_registry):
    result = check(nlp_registry, DE, "löschen", context="Lösche die Datei.", part_of_speech=VERB)
    assert result.example == ExampleResult(
        found=True, matched="Lösche", part_of_speech=None, base_form="löschen"
    )
    assert "example" not in [entry.source for entry in result.recognised]


def test_german_derivation_is_not_found_in_the_example(nlp_registry):
    result = check(nlp_registry, DE, "leiten", context="Die Leitung ist neu.", part_of_speech=VERB)
    assert result.example == ExampleResult(found=False)


def test_example_found_through_the_dictionary_outside_german_has_no_part_of_speech(
    nlp_registry,
):
    result = check(nlp_registry, IT, "eliminare", context="Elimina il documento.")
    assert result.example == ExampleResult(
        found=True, matched="Elimina", part_of_speech=None, base_form="eliminare"
    )


def test_misread_imperative_reports_no_part_of_speech(nlp_registry):
    result = check(
        nlp_registry, FR, "supprimer", context="Supprime le fichier.", part_of_speech=VERB
    )
    assert result.example == ExampleResult(
        found=True, matched="Supprime", part_of_speech=None, base_form="supprimer"
    )
    assert "example" not in [entry.source for entry in result.recognised]


def test_german_compound_example(nlp_registry):
    example = check(nlp_registry, DE, "Handy", context="Der Handyvertrag läuft aus.").example
    assert example is not None and example.found is True
    assert (example.matched, example.part_of_speech) == ("Handyvertrag", NOUN)


def test_chinese(nlp_registry):
    result = check(nlp_registry, ZH, "文件")
    assert (result.inflections, result.compounds) == ("unsupported", "supported")
    assert recognised(result) == []
    assert (result.known, result.base_form) == (None, None)
    assert result.needs_example is False


@pytest.mark.parametrize(
    ("language", "text", "context", "matched", "part", "base"),
    [
        (JA, "委員会", "選挙管理委員会が発表した。", "選挙管理委員会", NOUN, "選挙管理委員会"),
        (JA, "委員会", "選挙管理委員会と委員会", "委員会", NOUN, "委員会"),
        (JA, "管理", "在庫管理する。", "在庫管理", None, "在庫管理"),
        (JA, "正社員", "女性正社員を募集する。", "正社員", NOUN, "正 社員"),
        (ZH, "经理", "请联系总经理。", "总经理", None, ""),
    ],
)
def test_cjk_compound_example(nlp_registry, language, text, context, matched, part, base):
    assert check(nlp_registry, language, text, context=context).example == ExampleResult(
        found=True, matched=matched, part_of_speech=part, base_form=base
    )


@pytest.mark.parametrize(
    ("language", "text", "context", "with_model"),
    [
        (JA, "京都", "東京都の人口", True),
        (JA, "メール-管理", "電子メール-管理者", True),
        (ZH, "经理", "没有。", False),
    ],
)
def test_cjk_example_without_the_term(nlp_registry, language, text, context, with_model):
    nlp = nlp_registry if with_model else NlpRegistry({})
    assert check(nlp, language, text, context=context).example == ExampleResult(found=False)


@pytest.mark.parametrize("language", [JA, ZH])
def test_cjk_compounds_need_neither_model_nor_german_dictionary(nlp_registry, tmp_path, language):
    for nlp in (nlp_registry, NlpRegistry({})):
        result = check(nlp, language, "委員会", dictionaries_dir=tmp_path)
        assert result.compounds == "supported"


@pytest.mark.parametrize(
    ("text", "context", "matched", "spelling", "part"),
    [
        ("サーバー", "サーバを使う。", "サーバ", "サーバ", NOUN),
        ("サーバー", "サーバとサーバー", "サーバー", "", NOUN),
        ("行う", "会議を行なった。", "行なっ", "行なっ", VERB),
        ("サーバー", "ウェブサーバを使う。", "ウェブサーバ", "サーバ", NOUN),
        ("合わせる", "綿密に打合せる。", "打合せる", "合せる", None),
        # a whole word that the tokenizer cuts differently on its own
        ("売り上げ高", "今期の売上高を報告する。", "売上高", "売上高", NOUN),
    ],
)
def test_japanese_example_in_another_spelling(nlp_registry, text, context, matched, spelling, part):
    example = check(nlp_registry, JA, text, context=context).example
    assert example is not None and example.found is True
    assert (example.matched, example.spelling, example.part_of_speech) == (matched, spelling, part)


def test_japanese_other_spelling_is_found_whatever_the_stored_part_of_speech(nlp_registry):
    example = check(nlp_registry, JA, "行う", context="会議を行なった。", part_of_speech=NOUN).example
    assert example is not None and example.found is True
    assert (example.spelling, example.part_of_speech) == ("行なっ", VERB)


def test_japanese_other_word_with_the_same_reading_is_not_found(nlp_registry):
    result = check(nlp_registry, JA, "聞く", context="音楽を聴いた。")
    assert result.example == ExampleResult(found=False)


@pytest.mark.parametrize(
    ("language", "expected"), [(JA, "supported"), (EN, "unsupported"), (ZH, "unsupported")]
)
def test_spellings_status(nlp_registry, language, expected):
    assert check(nlp_registry, language, "file").spellings == expected


def test_spellings_status_without_the_japanese_model():
    result = check(NlpRegistry({}), JA, "サーバー", context="サーバを使う。")
    assert result.spellings == "no_model"
    assert result.example == ExampleResult(found=False)


def test_missing_model():
    result = check(NlpRegistry({"de": "xx_bogus_model"}), DE, "Datei", context="Die Datei.")
    assert result.inflections == "no_model"
    assert result.example is not None and result.example.found is True
    assert result.example.part_of_speech is None


def test_missing_dictionary(nlp_registry, tmp_path):
    result = check(nlp_registry, DE, "Handy", dictionaries_dir=tmp_path)
    assert result.compounds == "no_dictionary"


def test_not_german_has_no_compounds(nlp_registry):
    assert check(nlp_registry, EN, "file").compounds == "unsupported"


def test_request_limits():
    TermCheckRequest(language=EN, text="x" * 200, context="y" * 1000, usage_status="forbidden")
    with pytest.raises(ValueError):
        TermCheckRequest(language=EN, text="x" * 201, usage_status="forbidden")
    with pytest.raises(ValueError):
        TermCheckRequest(language=EN, text="x", context="y" * 1001, usage_status="forbidden")
    with pytest.raises(ValueError):
        TermCheckRequest(language=EN, text=" \t\n", usage_status="forbidden")


URL = "/api/terminology/term-check"


@pytest.fixture
def client(authed_client: TestClient, nlp_registry) -> TestClient:
    authed_client.app.state.nlp = nlp_registry
    return authed_client


def _counts(client: TestClient) -> tuple[int, ...]:
    with client.app.state.db.connect() as conn:
        return tuple(
            conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
            for table in ("domains", "concepts", "terminology_changes")
        )


def _body(**fields) -> dict:
    return {"language": "en", "text": "file", "usage_status": "forbidden", **fields}


def test_endpoint_needs_a_session(client):
    assert TestClient(client.app).post(URL, json=_body()).status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        _body(text="x" * 10_000),
        _body(text="   "),
        _body(context="x" * 10_000),
        _body(language="xx"),
    ],
    ids=["long text", "blank text", "long context", "unknown language"],
)
def test_endpoint_rejects_bad_input(client, body):
    assert client.post(URL, json=body).status_code == 422


def test_endpoint_answers_and_leaves_the_store_alone(client):
    before = _counts(client)
    assert before[0] > 0
    response = client.post(URL, json=_body(context="We filed the report."))
    assert response.status_code == 200, response.text
    assert response.json() == {
        "recognised": [
            {"part_of_speech": "verb", "source": "example"},
            {"part_of_speech": "noun", "source": "dictionary"},
            {"part_of_speech": "verb", "source": "dictionary"},
        ],
        "known": True,
        "base_form": None,
        "example": {
            "found": True,
            "matched": "filed",
            "part_of_speech": "verb",
            "base_form": "file",
            "spelling": "",
        },
        "needs_example": False,
        "inflections": "supported",
        "compounds": "unsupported",
        "spellings": "unsupported",
        "replacement": None,
    }
    assert _counts(client) == before


@pytest.mark.parametrize(
    ("language", "text", "usage", "expected"),
    [
        (EN, "document", UsageStatus.PREFERRED, "generated"),
        (EN, "word class", UsageStatus.PREFERRED, "generated"),
        (EN, "C++", UsageStatus.PREFERRED, "base_form"),
        (EN, "quickly", UsageStatus.ADMITTED, "generated"),
        (EN, "document", UsageStatus.FORBIDDEN, None),
        (EN, "sign-in", UsageStatus.PREFERRED, "base_form"),
        (EN, "reboot", UsageStatus.PREFERRED, "generated"),
        (EN, "close", UsageStatus.PREFERRED, "generated"),
        (EN, "repo", UsageStatus.PREFERRED, "generated"),
        *[(EN, word, UsageStatus.PREFERRED, "generated") for word in ("delete", "select", "open", "easy")],
        *[
            (EN, word, UsageStatus.PREFERRED, "base_form")
            for word in ("significant", "important", "robust", "offline")
        ],
        (JA, "書く", UsageStatus.PREFERRED, "generated"),
        (JA, "ロードする", UsageStatus.PREFERRED, "generated"),
        (JA, "サーバー", UsageStatus.PREFERRED, "generated"),
        (JA, "きれい", UsageStatus.PREFERRED, "base_form"),
        (JA, "かっこいい", UsageStatus.PREFERRED, "base_form"),
        (DE, "Dokument", UsageStatus.PREFERRED, None),
    ],
)
def test_replacement_status(nlp_registry, language, text, usage, expected):
    assert check(nlp_registry, language, text, usage=usage).replacement == expected


@pytest.mark.parametrize(
    ("text", "part", "expected"),
    [
        ("quickly", PartOfSpeech.ADVERB, "base_form"),
        ("document", PartOfSpeech.ADVERB, "base_form"),
        ("document", PartOfSpeech.VERB, "generated"),
        ("document", PartOfSpeech.OTHER, "generated"),
        ("significant", PartOfSpeech.ADJECTIVE, "base_form"),
        ("easy", PartOfSpeech.ADJECTIVE, "generated"),
        ("delete", PartOfSpeech.ADJECTIVE, "base_form"),
        ("SuperMan", PartOfSpeech.NOUN, "base_form"),
        ("a" * 65, PartOfSpeech.NOUN, "base_form"),
    ],
)
def test_replacement_status_needs_head_and_stored_part_to_take_forms(
    nlp_registry, text, part, expected
):
    result = check(nlp_registry, EN, text, usage=UsageStatus.PREFERRED, part_of_speech=part)
    assert result.replacement == expected


def test_replacement_status_without_the_library_is_base_form(nlp_registry, monkeypatch):
    from app.nlp import english_forms

    monkeypatch.setattr(english_forms, "_library_failed", True)
    english_forms._inflect_cached.cache_clear()
    try:
        result = check(nlp_registry, EN, "document", usage=UsageStatus.PREFERRED)
    finally:
        english_forms._inflect_cached.cache_clear()
    assert result.replacement == "base_form"


@pytest.mark.parametrize(
    ("text", "part", "expected"),
    [
        ("書く", PartOfSpeech.VERB, "generated"),
        ("書く", None, "generated"),
        ("書く", PartOfSpeech.OTHER, "generated"),
        ("書く", PartOfSpeech.NOUN, "base_form"),
        ("書く", PartOfSpeech.ADVERB, "base_form"),
        ("書く", PartOfSpeech.ADJECTIVE, "base_form"),
        ("美しい", PartOfSpeech.ADJECTIVE, "generated"),
        ("美しい", PartOfSpeech.VERB, "base_form"),
        ("サーバー", PartOfSpeech.VERB, "generated"),
    ],
)
def test_japanese_replacement_status_follows_the_stored_part(nlp_registry, text, part, expected):
    result = check(nlp_registry, JA, text, usage=UsageStatus.PREFERRED, part_of_speech=part)
    assert result.replacement == expected

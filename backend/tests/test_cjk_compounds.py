import json
from pathlib import Path

import pytest

from app.checkers.cjk_compounds import compound_matchers, compound_matches, units
from app.checkers.token_matching import phrase_matches
from app.core.models import Language

JA, ZH = Language.JA, Language.ZH
PAIRS = json.loads((Path(__file__).parent / "data" / "cjk_compound_pairs.json").read_text("utf-8"))
SENTENCES = {"ja": "この{}について説明する。", "zh": "请查看{}的说明。"}


def marked(
    nlp_registry, language: Language, term: str, text: str, *, exact: bool = False
) -> list[str]:
    pipeline = nlp_registry.get(language.value)
    groups = ([term], []) if exact else ([], [term])
    matchers = compound_matchers(pipeline, language, *groups)
    doc = pipeline.make_doc(text)
    return [doc[m.start : m.end].text for m in compound_matches(matchers, doc, language)]


@pytest.mark.parametrize(
    ("language", "term", "text", "expected"),
    [
        (JA, "委員会", "選挙管理委員会が発表した。", ["選挙管理委員会"]),
        (JA, "管理委員会", "選挙管理委員会が発表した。", ["選挙管理委員会"]),
        (JA, "情報", "情報処理技術者試験", ["情報処理"]),
        (JA, "処理技術者", "情報処理技術者試験", ["情報処理技術者"]),
        (JA, "京都", "東京都の人口", []),
        (ZH, "经理", "总经理和副总经理", ["总经理", "副总经理"]),
        (ZH, "中国", "发展中国家的经济", ["发展中国家"]),
        (ZH, "人", "人人都知道", ["人人"]),
        (ZH, "app", "WhatsApp很好", []),
        (ZH, "VIP", "超级VIP卡", ["VIP卡"]),
        (ZH, "app", "手机APP端", ["APP端"]),
    ],
)
def test_the_whole_word_around_a_term_is_marked(
    nlp_registry, language, term, text, expected
) -> None:
    assert marked(nlp_registry, language, term, text) == expected


def test_a_chinese_term_of_whole_tokens_is_not_found(nlp_registry) -> None:
    assert marked(nlp_registry, ZH, "委员会", "委员会公布了结果") == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [("限定正社員の規則", [("限定正社員", True)]), ("女性正社員の規則", [("正社員", False)])],
)
def test_a_japanese_term_of_whole_tokens_is_told_apart(nlp_registry, text, expected) -> None:
    pipeline = nlp_registry.get("ja")
    doc = pipeline.make_doc(text)
    found = compound_matches(compound_matchers(pipeline, JA, [], ["正社員"]), doc, JA)
    assert [(doc[m.start : m.end].text, m.inside) for m in found] == expected


def test_a_chinese_term_across_two_words_is_not_found(nlp_registry) -> None:
    assert marked(nlp_registry, ZH, "和服", "产品和服务") == []


def test_exact_terms_compare_the_case(nlp_registry) -> None:
    assert marked(nlp_registry, ZH, "APP", "手机APP端", exact=True) == ["APP端"]
    assert marked(nlp_registry, ZH, "app", "手机APP端", exact=True) == []


def test_measured_pairs(nlp_registry) -> None:
    wrong = []
    for pair in PAIRS:
        language, term = Language(pair["language"]), pair["term"]
        text = SENTENCES[pair["language"]].format(pair["word"])
        pipeline = nlp_registry.get(pair["language"])
        whole = phrase_matches(
            pipeline.vocab, pipeline.make_doc(text), [pipeline.make_doc(term)], "LOWER"
        )
        inside = marked(nlp_registry, language, term, text)
        found = "exact" if whole else "compound" if inside else "none"
        if found != pair["found"]:
            wrong.append((term, pair["word"], found))
    assert wrong == []


@pytest.mark.parametrize(
    ("language", "text"),
    [(JA, "A B\n\n 東京都の情報処理。"), (ZH, "A B\n\n 总经理和VIP卡。")],
)
def test_units_keep_every_token(nlp_registry, language, text) -> None:
    doc = nlp_registry.get(language.value).make_doc(text)
    cut = units(doc, language)
    assert "".join(unit.text for unit in cut) == "".join(token.text for token in doc)
    assert {unit.token for unit in cut} == set(range(len(doc)))


@pytest.mark.parametrize("language", [JA, ZH])
@pytest.mark.parametrize("text", ["", " \n\n "])
def test_a_text_without_words(nlp_registry, language, text) -> None:
    assert marked(nlp_registry, language, "委員会", text) == []


def test_matching_adds_no_words_to_the_matcher(nlp_registry) -> None:
    pipeline = nlp_registry.get("zh")
    matchers = compound_matchers(pipeline, ZH, [], ["经理"])
    before = len(matchers._vocab.strings)
    doc = pipeline.make_doc("总经理昨天发布了新的软件包。")
    assert len(compound_matches(matchers, doc, ZH)) == 1
    assert len(matchers._vocab.strings) == before

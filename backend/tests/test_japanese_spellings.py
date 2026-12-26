import json
from pathlib import Path

import pytest

from app.checkers.japanese_spellings import SpellingHit, spelling_hits, spelling_index

PAIRS = json.loads(
    (Path(__file__).parent / "data" / "japanese_spelling_pairs.json").read_text("utf-8")
)

WHOLE = [  # term, text, without inflection, with inflection
    ("サーバー", "サーバを再起動する。", ["サーバ"], ["サーバ"]),
    ("メモリー", "メモリが足りない。", ["メモリ"], ["メモリ"]),
    ("行う", "会議を行なった。", [], ["行なっ"]),
    ("行う", "会議を行った。", [], []),
    ("行う", "学校へ行った。", [], []),
    ("行う", "会議を行なうことにした。", ["行なう"], ["行なう"]),
    ("読み込み", "データの読込が遅い。", ["読込"], ["読込"]),
    ("読み取り", "この読取りについて説明する。", ["読取り"], ["読取り"]),
    ("埋め込み", "この埋込みについて説明する。", ["埋込み"], ["埋込み"]),
    ("聞き取り", "この聞取りについて説明する。", ["聞取り"], ["聞取り"]),
    ("お問い合わせ", "お問合せはこちら。", ["お問合せ"], ["お問合せ"]),
    ("ユーザー登録", "ユーザ登録を行う。", ["ユーザ登録"], ["ユーザ登録"]),
    ("ください", "ご覧下さい。", ["下さい"], ["下さい"]),
    ("Webサーバー", "Webサーバを使う。", ["Webサーバ"], ["Webサーバ"]),
    ("Webサーバー", "webサーバーを使う。", [], []),
    ("Webサーバー", "webサーバを使う。", ["webサーバ"], ["webサーバ"]),
    ("インターフェース", "ｲﾝﾀｰﾌｪｲｽを使う。", ["ｲﾝﾀｰﾌｪｲｽ"], ["ｲﾝﾀｰﾌｪｲｽ"]),
    ("サーバー", "server を使う。", [], []),
    ("カバー", "カバを見る。", [], []),
    ("見る", "見れない。", [], []),
    ("聞く", "音楽を聴いた。", [], []),
    ("サーバー", "ウェブサーバを使う。", [], []),
    ("C++", "C++", [], []),
    ("ー", "ーー", [], []),
    ("サーバー", "", [], []),
]
UNITS = [  # term, text, [(spelling found, marked word)]
    ("サーバー", "ウェブサーバを使う。", [("サーバ", "ウェブサーバ")]),
    ("ユーザー", "ユーザ名を入力する。", [("ユーザ", "ユーザ名")]),
    ("子ども", "子供たちが来た。", [("子供", "子供たち")]),
    ("メモリー", "共有メモリを使う。", [("メモリ", "メモリ")]),
    ("サーバー", "ウェブサーバーを使う。", []),
    ("C++", "C++", []),
    ("ー", "ーー", []),
    ("サーバー", "", []),
]


def hits(nlp_registry, terms: list[str], text: str, *, in_units: bool = False) -> list[SpellingHit]:
    pipeline = nlp_registry.get("ja")
    index = spelling_index(pipeline, terms, in_units=in_units)
    return spelling_hits(pipeline, index, pipeline.make_doc(text))


def found(
    nlp_registry,
    term: str,
    text: str,
    *,
    in_units: bool = False,
    inflected: bool = False,
) -> list[tuple[str, str]]:
    doc = nlp_registry.get("ja").make_doc(text)
    return [
        (hit.text, doc[hit.start : hit.end].text)
        for hit in hits(nlp_registry, [term], text, in_units=in_units)
        if inflected or hit.same_form
    ]


@pytest.mark.parametrize(("term", "text", "uninflected", "inflected"), WHOLE)
def test_whole_words(nlp_registry, term, text, uninflected, inflected) -> None:
    for switch, expected in ((False, uninflected), (True, inflected)):
        assert found(nlp_registry, term, text, inflected=switch) == [(w, w) for w in expected]


@pytest.mark.parametrize(("term", "text", "expected"), UNITS)
def test_inside_words(nlp_registry, term, text, expected) -> None:
    assert found(nlp_registry, term, text, in_units=True) == expected


def test_pairs(nlp_registry) -> None:
    wrong = []
    for pair in PAIRS:
        for term, other in ((pair["a"], pair["b"]), (pair["b"], pair["a"])):
            texts = (other, f"この{other}について説明する。")
            recognised = any((other, other) in found(nlp_registry, term, text) for text in texts)
            if recognised != pair["same"]:
                wrong.append((term, other))
    assert wrong == []


def test_inside_and_place(nlp_registry) -> None:
    assert [h.inside for h in hits(nlp_registry, ["サーバー"], "ウェブサーバ", in_units=True)] == [
        True
    ]
    assert [h.inside for h in hits(nlp_registry, ["ユーザー"], "ユーザ名", in_units=True)] == [True]
    assert [h.inside for h in hits(nlp_registry, ["メモリー"], "共有メモリ", in_units=True)] == [
        False
    ]
    text = "A B\n\n サーバを使う。"
    [hit] = hits(nlp_registry, ["サーバー"], text)
    assert nlp_registry.get("ja").make_doc(text)[hit.start].idx == text.index("サーバ")


def test_many_terms(nlp_registry) -> None:
    terms = ["サーバー", "行う", "ユーザー登録"]
    text = "ユーザ登録のサーバで会議を行なった。"
    assert [(h.term, h.text, h.lemma, h.same_form) for h in hits(nlp_registry, terms, text)] == [
        (0, "サーバ", "サーバ", True),
        (1, "行なっ", "行なう", False),
        (2, "ユーザ登録", "ユーザ登録", True),
    ]

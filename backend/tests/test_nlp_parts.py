import pytest

from app.core.models import Language
from app.nlp import parts
from app.nlp.analysis import TextAnalysis

JA = Language.JA
SENTENCES = "情報処理技術者が最初の文を書いた。「サーバーを再起動する。」と資料に書かれている。"


@pytest.fixture()
def short_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(parts.PART_CHARS, "ja", 50)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("短い文。", ["短い文。"]),
        ("", [""]),
        ("一二。三\n四五。六七八九", ["一二。三\n四五。", "六七八九"]),
        ("一二。三四。五六七八九十", ["一二。三四。", "五六七八九十"]),
        ("一二。 三四五六七八九十", ["一二。 ", "三四五六七八九十"]),
        ("一。二三四五六七。」九十", ["一。", "二三四五六七。」九十"]),
        ("一二。四五六七八九。」十", ["一二。", "四五六七八九。」十"]),
        ("一二三四五「六七八。」九十", ["一二三四五「六七八。", "」九十"]),
        ("一二、三\n四五六七八九十", ["一二、三", "\n四五六七八九十"]),
        ("一二三四 \n\n五六七八九十", ["一二三四 ", "\n\n五六七八九十"]),
        ("一二。三\n四五六七八九十一二三", ["一二。", "三", "\n", "四五六七八九十一二三"]),
        ("一二、三四 五六七八九十", ["一二、三四 ", "五六七八九十"]),
        ("一二、三四五六七八九十", ["一二、", "三四五六七八九十"]),
        ("一二三四五六七八九十一二", ["一二三四五六七八九十", "一二"]),
        ("一二三四五六七八九十\n一", ["一二三四五六七八九十", "\n一"]),
        ("\n" * 25, ["\n" * 10, "\n" * 10, "\n" * 5]),
    ],
)
def test_cuts(monkeypatch, text, expected) -> None:
    monkeypatch.setitem(parts.PART_CHARS, "ja", 10)
    assert list(parts.split(text, "ja")) == expected


def test_other_languages_are_not_cut() -> None:
    text = "Ein Satz.\n" * 1000
    assert list(parts.split(text, "de")) == [text]


@pytest.mark.parametrize("separator", ["", "\n", "\n\n", " ", "\u3000"])
def test_the_joined_tokens_equal_those_of_the_whole(
    nlp_registry, short_parts, separator
) -> None:
    text = separator.join([SENTENCES] * 4)
    whole = nlp_registry.get("ja").make_doc(text)
    joined = TextAnalysis(nlp_registry, text, JA).tokens()
    assert len(list(parts.split(text, "ja"))) > 1

    def attributes(doc):
        return [
            (t.idx, t.text, t.whitespace_, t.tag_, t.pos_, t.lemma_, t.norm_, str(t.morph))
            for t in doc
        ]

    assert joined.text == text
    assert attributes(joined) == attributes(whole)
    assert joined.user_data["sub_tokens"] == whole.user_data["sub_tokens"]


def test_the_joined_analysis_covers_the_whole_text(nlp_registry, short_parts) -> None:
    text = "\n".join([SENTENCES] * 4)
    whole = nlp_registry.get("ja")(text)
    joined = nlp_registry.analyze(text, "ja")
    assert joined.text == text

    def words(doc):
        return [(t.idx, t.lemma_, t.dep_, t.head.idx) for t in doc if not t.is_space]

    assert words(joined) == words(whole)
    assert [s.text.strip() for s in joined.sents] == [s.text.strip() for s in whole.sents]


def test_a_line_break_inside_a_sentence_is_no_cut(nlp_registry, short_parts) -> None:
    sentence = "この資料は担当者が\n昨日の会議のために準備したものです。"
    text = sentence * 6
    joined = nlp_registry.analyze(text, "ja")
    assert [s.text for s in joined.sents] == [sentence] * 6


# U+3000 takes three bytes and makes few tokens; U+FDFA grows from 3 bytes to 33
# when the tokenizer normalizes it, the most of any character.
@pytest.mark.parametrize(
    "filler", ["\u3000" * 17_000, "\ufdfa" * 2_000], ids=["input", "normalized"]
)
def test_a_text_over_the_limits_of_the_tokenizer(nlp_registry, filler) -> None:
    text = f"最初の文。{filler}\n最後の文。"
    with pytest.raises(Exception, match="too long"):
        nlp_registry.get("ja").make_doc(text)
    doc = TextAnalysis(nlp_registry, text, JA).tokens()
    assert doc.text == text
    assert text[doc[-3].idx :] == "の文。"


def test_a_pipeline_without_finer_splits(short_parts) -> None:
    # ja_core_news_sm, the other model the settings name, reports no sub_tokens.
    import spacy

    text = "\n".join([SENTENCES] * 4)
    doc = parts.in_parts(spacy.blank("ja").make_doc, text, "ja")
    assert doc.text == text
    assert "sub_tokens" not in doc.user_data

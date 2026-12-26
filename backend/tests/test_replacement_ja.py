from itertools import count
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.checkers.replacement_ja import STEM, can_generate, generate_japanese, inflect
from app.checkers.terminology import TerminologyChecker
from app.core.models import Finding, Language
from app.services.terminology import PartOfSpeech, TermInput, TerminologyStore, UsageStatus
from tests.terminology_helpers import add_concept

P, F = UsageStatus.PREFERRED, UsageStatus.FORBIDDEN
JA = Language.JA
DICTIONARIES = Path(__file__).parent.parent / "dictionaries"


@pytest.fixture
def store(db) -> TerminologyStore:
    return TerminologyStore(db)


_NAMES = count()


def domain(store: TerminologyStore) -> int:
    return store.create_domain(f"Dev {next(_NAMES)}", owner_id=None).id


def check(store: TerminologyStore, domain_id: int, text: str, nlp) -> list[Finding]:
    checker = TerminologyChecker(store, nlp=nlp, dictionaries_dir=DICTIONARIES)
    return checker.check(text, JA, domain_id, owner_id=1)


def summary(finding: Finding) -> tuple[str, list[str], bool]:
    return finding.span.text, finding.suggestions, finding.suggestions_base_form


def replaced(
    store, nlp, forbidden: str, preferred: str, text: str, **preferred_fields
) -> tuple[str, list[str], bool]:
    d = domain(store)
    add_concept(store, d, language=JA, terms=[
        TermInput(text=preferred, usage_status=P, **preferred_fields),
        TermInput(text=forbidden, usage_status=F, match_inflections=True),
    ])
    (finding,) = check(store, d, text, nlp)
    assert text[finding.span.start:finding.span.end] == finding.span.text
    return summary(finding)


ROWS = [
    ("読み込む", "書く", "設定を読み込んでいます。", "読み込んで", ["書いて"], False),
    ("読み込む", "書く", "設定を読み込みました。", "読み込み", ["書き"], False),
    ("読み込む", "書く", "設定を読み込めば分かる。", "読み込め", ["書け"], False),
    ("読み込む", "書く", "設定を読み込まない。", "読み込ま", ["書か"], False),
    ("読み込む", "書く", "設定を読み込もう。", "読み込もう", ["書こう"], False),
    ("書く", "読む", "名前を書いてください。", "書いて", ["読んで"], False),
    ("書く", "読む", "名前を書いた。", "書いた", ["読んだ"], False),
    ("読み込む", "ロードする", "設定を読み込んでいます。", "読み込んで", ["ロードして"], False),
    ("読み込む", "ロードする", "設定を読み込みました。", "読み込み", ["ロードし"], False),
    ("食べる", "飲む", "パンを食べています。", "食べて", ["飲んで"], False),
    ("飲む", "食べる", "水を飲んでいます。", "飲んで", ["食べて"], False),
    ("書く", "行く", "手紙を書いた。", "書い", ["行っ"], False),
    ("美しい", "素晴らしい", "画面が美しくなかった。", "美しく", ["素晴らしく"], False),
    ("美しい", "素晴らしい", "画面は美しかった。", "美しかっ", ["素晴らしかっ"], False),
    ("美しい", "きれい", "画面が美しくなかった。", "美しく", ["きれい"], True),
    ("読み込む", "ロード", "設定を読み込みました。", "読み込み", ["ロード"], True),
]


@pytest.mark.parametrize(("forbidden", "preferred", "text", "span", "suggestions", "flag"), ROWS)
def test_replacement_takes_the_form_of_the_hit(
    store, nlp_registry, forbidden, preferred, text, span, suggestions, flag
):
    assert replaced(store, nlp_registry, forbidden, preferred, text) == (span, suggestions, flag)


FURTHER = [
    # A form outside Reading 40 declines.
    ("書く", "読む", "早く書きゃいい。", ("書きゃ", ["読む"], True)),
    # 問うて is split into 問う and て: the hit is the term itself.
    ("問う", "尋ねる", "理由を問うて答えた。", ("問う", ["尋ねる"], False)),
    # 未然形 only before ない and ず, and for する only before ない.
    ("読み込む", "書く", "設定が読み込まれる。", ("読み込ま", ["書く"], True)),
    ("読み込む", "書く", "設定を読み込ませる。", ("読み込ま", ["書く"], True)),
    ("読み込む", "食べる", "設定を読み込まない。", ("読み込ま", ["食べ"], False)),
    ("読み込む", "ロードする", "設定を読み込まない。", ("読み込ま", ["ロードし"], False)),
    ("読み込む", "書く", "設定を読み込まなかった。", ("読み込ま", ["書か"], False)),
    ("読み込む", "書く", "設定を読み込まずに終えた。", ("読み込ま", ["書か"], False)),
    ("読み込む", "ロードする", "設定を読み込まずに終えた。", ("読み込ま", ["ロードする"], True)),
    # After the stem, a token outside the eight: same voicing keeps the span,
    # another voicing declines.
    ("読み込む", "書く", "設定を読み込んじゃった。", ("読み込ん", ["書く"], True)),
    ("書く", "聞く", "名前を書いちゃう。", ("書い", ["聞い"], False)),
    ("書く", "聞く", "名前を書いとく。", ("書い", ["聞い"], False)),
    ("書く", "読む", "名前を書いとく。", ("書い", ["読む"], True)),
    # 連用形-一般 before a contraction of て would need the stem.
    ("話す", "書く", "秘密を話しちゃう。", ("話し", ["書く"], True)),
    # 仮定形 only before ば: a sentence-final 死ね is reported as 仮定形.
    ("死ぬ", "消える", "早く死ね。", ("死ね", ["消える"], True)),
    ("早い", "遅い", "早ければ良い。", ("早けれ", ["遅けれ"], False)),
    # Only いい itself declines by rule; かっこいく fails the round trip.
    ("美しい", "かわいい", "画面は美しかった。", ("美しかっ", ["かわいかっ"], False)),
    ("美しい", "いい", "画面が美しくなかった。", ("美しく", ["いい"], True)),
    ("美しい", "かっこいい", "画面が美しくなかった。", ("美しく", ["かっこいい"], True)),
    # Kana and kanji pass through the shared capital rule unchanged.
    ("のむ", "食べる", "水をのんでいます。", ("のんで", ["食べて"], False)),
    ("飲む", "たべる", "水を飲んでいます。", ("飲んで", ["たべて"], False)),
    # An adjective keeps its own form before て.
    ("美しい", "素晴らしい", "画面が美しくて良い。", ("美しく", ["素晴らしく"], False)),
    # The replacement does not end in a verb in its dictionary form.
    ("書く", "書け", "名前を書いてください。", ("書い", ["書け"], True)),
    ("書く", "書き込み", "名前を書いてください。", ("書い", ["書き込み"], True)),
    # Same kind: an adjective does not replace a verb, nor a verb an adjective.
    ("書く", "美しい", "名前を書きました。", ("書き", ["美しい"], True)),
    ("美しい", "書く", "画面が美しくなかった。", ("美しく", ["書く"], True)),
    # Honorific verbs: 下さい before ます is reported as イ音便, and their 命令形 is irregular.
    ("下さる", "くださる", "先生が本を下さった。", ("下さっ", ["くださっ"], False)),
    ("下さる", "くださる", "先生が下さいます。", ("下さい", ["くださる"], True)),
    ("下さる", "くださる", "書いて下さい。", ("下さい", ["くださる"], True)),
    # A noun hit is not inflected.
    ("サーバ", "サーバー", "サーバを再起動する。", ("サーバ", ["サーバー"], False)),
]


@pytest.mark.parametrize(("forbidden", "preferred", "text", "expected"), FURTHER)
def test_further_cases(store, nlp_registry, forbidden, preferred, text, expected):
    assert replaced(store, nlp_registry, forbidden, preferred, text) == expected


@pytest.mark.parametrize(
    ("preferred", "span", "suggestion"),
    [
        ("泳ぐ", "書いて", "泳いで"),
        ("話す", "書い", "話し"),
        ("待つ", "書い", "待っ"),
        ("死ぬ", "書いて", "死んで"),
        ("遊ぶ", "書いて", "遊んで"),
        ("読む", "書いて", "読んで"),
        ("取る", "書い", "取っ"),
        ("買う", "書い", "買っ"),
        ("行く", "書い", "行っ"),
        ("食べる", "書い", "食べ"),
        ("ロードする", "書い", "ロードし"),
        ("来る", "書い", "来"),
        ("くる", "書い", "き"),
    ],
)
def test_stem_before_te(store, nlp_registry, preferred, span, suggestion):
    text = "名前を書いています。"
    assert replaced(store, nlp_registry, "書く", preferred, text) == (span, [suggestion], False)


def test_stored_part_of_speech_must_fit_the_hit(store, nlp_registry):
    text = "設定を読み込んでいます。"
    assert replaced(
        store, nlp_registry, "読み込む", "書く", text, part_of_speech=PartOfSpeech.NOUN
    ) == ("読み込ん", ["書く"], True)
    assert replaced(
        store, nlp_registry, "読み込む", "書く", text, part_of_speech=PartOfSpeech.VERB
    ) == ("読み込んで", ["書いて"], False)


def test_wu_onbin_verb_declines_the_stem(store, nlp_registry):
    text = "名前を書いています。"
    assert replaced(store, nlp_registry, "書く", "問う", text) == ("書い", ["問う"], True)


def test_round_trip_reads_the_following_token(store, nlp_registry):
    # On its own 書け is read as a form of 書ける.
    text = "設定を読み込めば分かる。"
    assert replaced(store, nlp_registry, "読み込む", "書く", text) == ("読み込め", ["書け"], False)


def test_round_trip_declines(store, nlp_registry):
    # 泳げ。 is read as a form of 泳げる.
    text = "名前を書け。"
    assert replaced(store, nlp_registry, "書く", "泳ぐ", text) == ("書け", ["泳ぐ"], True)
    assert replaced(store, nlp_registry, "書く", "読む", text) == ("書け", ["読め"], False)


def test_grown_span_is_taken_back(store, nlp_registry):
    d = domain(store)
    add_concept(store, d, language=JA, terms=[
        TermInput(text="書く", usage_status=P),
        TermInput(text="読み込む", usage_status=F, match_inflections=True),
    ])
    add_concept(store, d, language=JA, terms=[TermInput(text="で", usage_status=F)])
    text = "設定を読み込んでいます。"
    findings = check(store, d, text, nlp_registry)
    assert [summary(f) for f in findings] == [("読み込ん", ["書く"], True), ("で", [], False)]
    assert all(text[f.span.start:f.span.end] == f.span.text for f in findings)


TABLE = [
    ("書く", ["書か", "書か", "書き", "書く", "書く", "書け", "書け", "書こう", "書い"]),
    ("泳ぐ", ["泳が", "泳が", "泳ぎ", "泳ぐ", "泳ぐ", "泳げ", "泳げ", "泳ごう", "泳い"]),
    ("話す", ["話さ", "話さ", "話し", "話す", "話す", "話せ", "話せ", "話そう", "話し"]),
    ("待つ", ["待た", "待た", "待ち", "待つ", "待つ", "待て", "待て", "待とう", "待っ"]),
    ("死ぬ", ["死な", "死な", "死に", "死ぬ", "死ぬ", "死ね", "死ね", "死のう", "死ん"]),
    ("遊ぶ", ["遊ば", "遊ば", "遊び", "遊ぶ", "遊ぶ", "遊べ", "遊べ", "遊ぼう", "遊ん"]),
    ("読む", ["読ま", "読ま", "読み", "読む", "読む", "読め", "読め", "読もう", "読ん"]),
    ("取る", ["取ら", "取ら", "取り", "取る", "取る", "取れ", "取れ", "取ろう", "取っ"]),
    ("買う", ["買わ", "買わ", "買い", "買う", "買う", "買え", "買え", "買おう", "買っ"]),
    ("行く", ["行か", "行か", "行き", "行く", "行く", "行け", "行け", "行こう", "行っ"]),
    ("食べる", ["食べ", "食べ", "食べ", "食べる", "食べる", "食べれ", "食べろ", "食べよう", "食べ"]),
    ("見る", ["見", "見", "見", "見る", "見る", "見れ", "見ろ", "見よう", "見"]),
    ("ロードする", [
        "ロードし", None, "ロードし", "ロードする", "ロードする", "ロードすれ", "ロードしろ",
        "ロードしよう", "ロードし",
    ]),
    ("来る", ["来", "来", "来", "来る", "来る", "来れ", "来い", "来よう", "来"]),
    ("くる", ["こ", "こ", "き", "くる", "くる", "くれ", "こい", "こよう", "き"]),
    ("問う", ["問わ", "問わ", "問い", "問う", "問う", "問え", "問え", "問おう", None]),
    ("ある", [None, "あら", "あり", "ある", "ある", "あれ", "あれ", "あろう", "あっ"]),
    ("くれる", ["くれ", "くれ", "くれ", "くれる", "くれる", "くれれ", None, "くれよう", "くれ"]),
    ("くださる", [
        "くださら", "くださら", None, "くださる", "くださる", "くだされ", None, "くださろう",
        "くださっ",
    ]),
]
VERB_FORMS = [
    "未然形+ない", "未然形+ず", "連用形-一般", "終止形-一般", "連体形-一般", "仮定形-一般",
    "命令形", "意志推量形", STEM,
]


@pytest.mark.parametrize(("word", "forms"), TABLE)
def test_verb_table(nlp_registry, word, forms):
    assert [inflect(nlp_registry, word, form) for form in VERB_FORMS] == forms


def test_adjective_table(nlp_registry):
    forms = ["連用形-一般", "連用形-促音便", "終止形-一般", "連体形-一般", "仮定形-一般", STEM]
    assert [inflect(nlp_registry, "美しい", form) for form in forms] == [
        "美しく", "美しかっ", "美しい", "美しい", "美しけれ", None,
    ]
    assert [inflect(nlp_registry, word, "連用形-一般") for word in ("良い", "いい", "かわいい")] == [
        "良く", None, "かわいく",
    ]


def test_words_outside_the_table(nlp_registry):
    # 愛する is one token of the class サ行変格, unlike ロードする.
    assert inflect(nlp_registry, "愛する", "連用形-一般") is None
    assert inflect(nlp_registry, "書いた", "連用形-一般") is None
    assert inflect(nlp_registry, "きれい", "連用形-一般") is None


@pytest.mark.parametrize(
    ("term", "expected"),
    [
        ("書く", True), ("ロードする", True), ("美しい", True), ("来る", True), ("サーバー", True),
        ("ロード", True), ("かっこいい", False), ("かわいい", True), ("きれい", False), ("いい", False), ("愛する", False), ("書いた", False),
    ],
)
def test_can_generate(nlp_registry, term, expected):
    assert can_generate(nlp_registry, term) is expected


def test_can_generate_needs_the_token_to_end_where_the_own_form_ends(nlp_registry):
    real = nlp_registry.get("ja")

    def token(idx, text, lemma):
        return SimpleNamespace(idx=idx, text=text, lemma_=lemma)

    def nlp_reading(tokens):
        def make_doc(text):
            return real.make_doc(text) if text == "書く" else tokens

        pipeline = SimpleNamespace(make_doc=make_doc)
        return SimpleNamespace(get=lambda _language: pipeline)

    # 書く has its own form 書き, ending at 2, and the lemma of the term is 書く.
    assert can_generate(nlp_reading([token(0, "書き", "書く"), token(2, "ます", "ます")]), "書く")
    elsewhere = [token(0, "あ", "あ"), token(1, "書き", "書く"), token(3, "ます", "ます")]
    assert can_generate(nlp_reading(elsewhere), "書く") is False


@pytest.mark.parametrize(
    ("text", "word", "same_word", "expected"),
    [
        ("行なって、", "行なっ", False, None),
        ("行なって、", "行なっ", True, ("行っ", 3)),
        # another conjugation class, so the result is confirmed
        ("書いて、", "書い", True, None),
    ],
)
def test_the_same_word_needs_no_confirmation(nlp_registry, text, word, same_word, expected):
    doc = nlp_registry.get("ja").make_doc(text)
    hit = SimpleNamespace(span=doc[:1])
    assert hit.span.text == word
    replacement = SimpleNamespace(text="行う")
    assert expected == generate_japanese(
        hit, replacement, text=text, nlp=nlp_registry, same_word=same_word
    )

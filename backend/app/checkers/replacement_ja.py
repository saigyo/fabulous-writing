from typing import TYPE_CHECKING, Any, NamedTuple

from app.services.terminology import ConceptTerm, PartOfSpeech

if TYPE_CHECKING:
    from app.nlp.registry import NlpRegistry

# The position before て and た (Reading 41), a form of its own in the table.
STEM = "て"

_GODAN_ROWS = {
    # The kana of the row in the order あ い う え お, and the stem before て and た.
    "カ行": ("かきくけこ", "い"),
    "ガ行": ("がぎぐげご", "い"),
    "サ行": ("さしすせそ", "し"),
    "タ行": ("たちつてと", "っ"),
    "ナ行": ("なにぬねの", "ん"),
    "バ行": ("ばびぶべぼ", "ん"),
    "マ行": ("まみむめも", "ん"),
    "ラ行": ("らりるれろ", "っ"),
    "ワア行": ("わいうえお", "っ"),
}
_VOICED = frozenset({"五段-ガ行", "五段-ナ行", "五段-バ行", "五段-マ行"})


def _godan(kana: str, stem: str) -> tuple[str, dict[str, str]]:
    a, i, u, e, o = kana
    return u, {
        "未然形+ない": a, "未然形+ず": a, "連用形-一般": i, "終止形-一般": u,
        "連体形-一般": u, "仮定形-一般": e, "命令形": e, "意志推量形": o + "う", STEM: stem,
    }


# Class (for する and 来る the word itself) -> the ending of the dictionary
# form, and the ending that takes its place in each form.
_ENDINGS: dict[str, tuple[str, dict[str, str]]] = {
    **{f"五段-{row}": _godan(kana, stem) for row, (kana, stem) in _GODAN_ROWS.items()},
    "一段": ("る", {
        "未然形+ない": "", "未然形+ず": "", "連用形-一般": "", "終止形-一般": "る",
        "連体形-一般": "る", "仮定形-一般": "れ", "命令形": "ろ", "意志推量形": "よう", STEM: "",
    }),
    "する": ("する", {
        "未然形+ない": "し", "連用形-一般": "し", "終止形-一般": "する", "連体形-一般": "する",
        "仮定形-一般": "すれ", "命令形": "しろ", "意志推量形": "しよう", STEM: "し",
    }),
    "来る": ("来る", {
        "未然形+ない": "来", "未然形+ず": "来", "連用形-一般": "来", "終止形-一般": "来る",
        "連体形-一般": "来る", "仮定形-一般": "来れ", "命令形": "来い", "意志推量形": "来よう",
        STEM: "来",
    }),
    "くる": ("くる", {
        "未然形+ない": "こ", "未然形+ず": "こ", "連用形-一般": "き", "終止形-一般": "くる",
        "連体形-一般": "くる", "仮定形-一般": "くれ", "命令形": "こい", "意志推量形": "こよう",
        STEM: "き",
    }),
    "形容詞": ("い", {
        "連用形-一般": "く", "連用形-促音便": "かっ", "終止形-一般": "い", "連体形-一般": "い",
        "仮定形-一般": "けれ",
    }),
}

_HONORIFIC: dict[str, str | None] = {"連用形-一般": None, "命令形": None}

# Words whose forms differ from their class; None declines the form.
_WORDS: dict[str, dict[str, str | None]] = {
    **{word: {STEM: "っ"} for word in ("行く", "いく")},
    **{word: {STEM: None} for word in ("問う", "乞う", "請う", "恋う")},
    **{word: {"未然形+ない": None} for word in ("ある", "有る", "在る")},
    **{word: {"命令形": None} for word in ("くれる", "呉れる")},
    **{
        word: _HONORIFIC
        for word in (
            "くださる", "下さる", "なさる", "為さる", "いらっしゃる", "おっしゃる", "仰る",
            "ござる", "御座る",
        )
    },
}

_ONBIN = frozenset({"連用形-イ音便", "連用形-促音便", "連用形-撥音便"})
_VOICED_PARTICLE = {"て": "で", "た": "だ", "たり": "だり", "たら": "だら"}
_PLAIN_PARTICLE = {
    **{plain: plain for plain in _VOICED_PARTICLE},
    **{voiced: plain for plain, voiced in _VOICED_PARTICLE.items()},
}
# て and で contracted with the verb after them.
_CONTRACTED = frozenset(
    {"てる", "でる", "ちゃう", "じゃう", "とく", "どく", "ちまう", "じまう", "てく", "でく"}
)


class _Word(NamedTuple):
    kind: str
    klass: str
    form: str


class _Replacement(NamedTuple):
    word: _Word
    prefix: str
    stem: str
    endings: dict[str, str | None]
    lemma: str


def _word(token: Any) -> _Word | None:
    kind = next((kind for kind in ("動詞", "形容詞") if token.tag_.startswith(kind)), None)
    values = token.morph.get("Inflection")
    if kind is None or len(values) != 1 or ";" not in values[0]:
        return None
    klass, form = values[0].split(";", 1)
    return _Word(kind, klass, form)


def _table_key(klass: str, text: str) -> str:
    if klass in ("サ行変格", "カ行変格"):
        return text
    return "一段" if klass.startswith(("上一段", "下一段")) else klass


def _known_class(klass: str) -> bool:
    return klass in _ENDINGS or klass.startswith(("上一段", "下一段", "サ行変格", "カ行変格"))


def _replacement(pipeline: Any, text: str) -> _Replacement | None:
    doc = pipeline.make_doc(text)
    if not len(doc):
        return None
    last = doc[-1]
    word = _word(last)
    if word is None or last.text != last.lemma_ or last.text == "いい":
        return None
    entry = _ENDINGS.get(_table_key(word.klass, last.text))
    if entry is None or not last.text.endswith(entry[0]):
        return None
    ending, endings = entry
    return _Replacement(
        word,
        text[: last.idx],
        last.text[: -len(ending)],
        {**endings, **_WORDS.get(last.text, {})},
        last.lemma_,
    )


def _apply(target: _Replacement, position: str) -> str | None:
    ending = target.endings.get(position)
    return None if ending is None else target.prefix + target.stem + ending


def inflect(nlp: "NlpRegistry", word: str, position: str) -> str | None:
    pipeline = nlp.get("ja")
    target = _replacement(pipeline, word) if pipeline is not None else None
    return None if target is None else _apply(target, position)


def _position(hit: _Word, after: Any | None) -> str | None:
    after_text = after.text if after is not None else ""
    after_lemma = after.lemma_ if after is not None else ""
    if not _known_class(hit.klass) or (hit.form == "仮定形-一般" and after_text != "ば"):
        return None
    if hit.kind == "形容詞":
        return hit.form
    if hit.klass == "五段-ラ行" and hit.form == "連用形-イ音便":
        return None
    if hit.form in _ONBIN or (hit.form == "連用形-一般" and after_text in _PLAIN_PARTICLE):
        return STEM
    if hit.form == "連用形-一般" and after_lemma in _CONTRACTED:
        return None
    if hit.form == "未然形-一般":
        return f"未然形+{after_lemma}" if after_lemma in ("ない", "ず") else None
    return hit.form


def generate_japanese(
    hit: Any,
    replacement: ConceptTerm,
    *,
    text: str,
    nlp: "NlpRegistry",
    same_word: bool = False,
) -> tuple[str, int] | None:
    """With `same_word`, hit and replacement are two spellings of one word."""
    pipeline = nlp.get("ja")
    span, doc = hit.span, hit.span.doc
    word = _word(span[-1])
    if pipeline is None or word is None:
        return None
    after = doc[span.end] if span.end < len(doc) else None
    position = _position(word, after)
    target = _replacement(pipeline, replacement.text)
    if position is None or target is None or target.word.kind != word.kind:
        return None
    own = _apply(target, position)
    if own is None:
        return None
    suggestion, end, next_index = own, span.end_char, span.end
    voiced = target.word.klass in _VOICED
    if position == STEM and (word.klass in _VOICED) != voiced:
        if after is None or after.text not in _PLAIN_PARTICLE:
            return None
        plain = _PLAIN_PARTICLE[after.text]
        suggestion += _VOICED_PARTICLE[plain] if voiced else plain
        end, next_index = after.idx + len(after.text), span.end + 1
    # 行って alone is read as a form of 行く, not of 行う.
    if same_word and target.word.klass == word.klass:
        return suggestion, end
    following = doc[next_index] if next_index < len(doc) else None
    context = text[end : following.idx + len(following.text)] if following is not None else ""
    if not any(
        token.idx + len(token.text) == len(own) and token.lemma_ == target.lemma
        for token in pipeline.make_doc(suggestion + context)
    ):
        return None
    return suggestion, end


def can_generate(
    nlp: "NlpRegistry", term_text: str, stored: PartOfSpeech | None = None
) -> bool:
    pipeline = nlp.get("ja")
    if pipeline is None:
        return False
    doc = pipeline.make_doc(term_text)
    if len(doc) and doc[-1].tag_.startswith("名詞"):
        return True
    target = _replacement(pipeline, term_text)
    own = _apply(target, "連用形-一般") if target is not None else None
    if target is None or own is None:
        return False
    # The stored part of speech accepts only hits of its kind, and the
    # generator only hits of the term's own kind.
    own_part = PartOfSpeech.VERB if target.word.kind == "動詞" else PartOfSpeech.ADJECTIVE
    if stored not in (None, PartOfSpeech.OTHER, own_part):
        return False
    follower = "ます" if target.word.kind == "動詞" else "ない"
    return any(
        token.idx + len(token.text) == len(own) and token.lemma_ == target.lemma
        for token in pipeline.make_doc(own + follower)
    )

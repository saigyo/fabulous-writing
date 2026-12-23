import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from spacy.attrs import LOWER
from spacy.tokens import Doc
from spacy.vocab import Vocab

from app.checkers.token_matching import (
    MatcherCache,
    PlainMatchers,
    TokenMatchers,
    phrase_matches,
    plain_words,
    without_overlaps,
)
from app.services.seed import DEFAULT_TERMS
from tests import terminology_golden as golden
from tests.terminology_baseline import BASELINE_DOMAINS, BASELINE_TEXTS

WESTERN = ("de", "en", "fr", "es", "it")


def test_phrase_matches_reports_every_needle(nlp_registry) -> None:
    pipeline = nlp_registry.get("ja")
    haystack = pipeline.make_doc("サーバとサーバーを再起動する。")
    needles = [pipeline.make_doc("サーバー"), pipeline.make_doc("再起動")]
    assert sorted(phrase_matches(pipeline.vocab, haystack, needles, "ORTH")) == [
        (0, 2, 3),
        (1, 4, 5),
    ]


def test_plain_words_splits_like_the_spec() -> None:
    text = "Der Handy-Vertrag  in\nBetrieb, z.B. C++"
    words = plain_words(text)
    assert [w.text for w in words] == [
        "Der", "Handy", "-", "Vertrag", "in", "Betrieb", ",", "z", ".", "B", ".", "C", "+", "+",
    ]
    assert all(text[w.start : w.end] == w.text for w in words)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a\u00a0b\u202fc\td", ["a", "b", "c", "d"]),
        ("Lo\u00adgin", ["Lo", "\u00ad", "gin"]),
        ("Lo\u200bgin", ["Lo", "\u200b", "gin"]),
        ("Web_App2", ["Web_App2"]),
        ("u\u0308ber", ["u", "\u0308", "ber"]),
        ("", []),
        (" \n", []),
    ],
)
def test_plain_words_table(text: str, expected: list[str]) -> None:
    assert [w.text for w in plain_words(text)] == expected


def _doc(text: str) -> Doc:
    vocab = Vocab(lex_attr_getters={LOWER: str.lower})
    return Doc(vocab, words=[w.text for w in plain_words(text)])


def test_token_matchers_orth_distinguishes_case_and_lower_does_not() -> None:
    matchers = TokenMatchers([("ORTH", [["GitHub"]]), ("LOWER", [["GitHub"]])])
    doc = _doc("Github und GitHub")
    assert matchers.matches(0, doc) == [(0, 2, 3)]
    assert matchers.matches(1, doc) == [(0, 0, 1), (0, 2, 3)]


def test_token_matchers_report_terms_with_the_same_words() -> None:
    matchers = TokenMatchers([("LOWER", [["a", "b"], ["a", "b"]])])
    assert matchers.matches(0, _doc("x a b")) == [(0, 1, 3), (1, 1, 3)]


def test_token_matchers_empty_group_gives_nothing() -> None:
    assert TokenMatchers([("ORTH", [])]).matches(0, _doc("a b")) == []


def test_token_matchers_lower_needs_a_lowercase_rule() -> None:
    matchers = TokenMatchers([("LOWER", [["login"]])])
    assert matchers.matches(0, _doc("handy")) == []
    assert matchers.matches(0, _doc("Login")) == [(0, 0, 1)]


def _texts(matchers: PlainMatchers, text: str, group: int = 0) -> list[str]:
    return [text[start:end] for _, start, end in matchers.hits(text)[group]]


@pytest.mark.parametrize(
    ("term", "text", "expected"),
    [
        ("in Gang setzen", "es in  Gang\nsetzen.", ["in  Gang\nsetzen"]),
        ("in Gang setzen", "inGang setzen", []),
        ("in Gang setzen", "in Gang zu setzen", []),
        ("z.B.", "gilt z.B. hier", ["z.B."]),
        ("z.B.", "gilt z. B. hier", []),
        ("can not", "You cannot go.", []),
        ("e-mail", "an e - mail", []),
        ("Mail", "Die E-Mail, die E-Mails", ["Mail"]),
        ("&", "Müller & Söhne, AT&T", ["&", "&"]),
        ("sehr sehr", "sehr sehr sehr gut", ["sehr sehr", "sehr sehr"]),
        ("Passwort ", "Neues Passwort.", ["Passwort"]),
        ("State\u00a0of\u00a0the\u00a0Art", "State of the Art", ["State of the Art"]),
    ],
)
def test_plain_matchers_table(term: str, text: str, expected: list[str]) -> None:
    assert _texts(PlainMatchers([("LOWER", [term])]), text) == expected


def test_without_overlaps_keeps_the_first_hit_of_each_term() -> None:
    hits = [(0, 0, 3), (0, 2, 5), (0, 3, 6), (1, 2, 5), (0, 6, 9)]
    kept = [(0, 0, 3), (0, 3, 6), (1, 2, 5), (0, 6, 9)]
    assert without_overlaps(hits, lambda hit: hit) == kept


def test_plain_matchers_whitespace_rule_comes_before_overlap() -> None:
    matchers = PlainMatchers([("LOWER", ["a-a"])])
    assert matchers.hits("a -a-a") == [[(0, 3, 6)]]


def test_plain_matchers_two_groups_give_one_list_each() -> None:
    matchers = PlainMatchers([("ORTH", ["Github"]), ("LOWER", ["Github"])])
    assert matchers.hits("Github github") == [[(0, 0, 6)], [(0, 0, 6), (0, 7, 13)]]


@pytest.mark.parametrize("text", ["", "   \n"])
def test_plain_matchers_text_without_words(text: str) -> None:
    assert PlainMatchers([("LOWER", ["a"])]).hits(text) == [[]]


def test_plain_matchers_symbols_only_and_odd_characters() -> None:
    matchers = PlainMatchers([("LOWER", ["&", "a"])])
    assert PlainMatchers([("LOWER", ["a"])]).hits("?!\u2026") == [[]]
    text = "\U0001f469\u200d\U0001f4bb & \x00 a"
    assert matchers.hits(text) == [[(0, 4, 5), (1, 8, 9)]]


def _terms_by_language() -> dict[str, set[str]]:
    terms: dict[str, set[str]] = {code: set() for code in WESTERN}
    for domain in golden._load("termbase.json")["domains"]:
        for concept in domain["concepts"]:
            for section in concept["sections"]:
                if section["language"] in terms:
                    terms[section["language"]].update(t["text"] for t in section["terms"])
    for domain in BASELINE_DOMAINS:
        for term in domain.terms:
            if term.language.value in terms:
                terms[term.language.value].update([term.preferred, *term.forbidden_variants])
    for language, preferred, variants, _ in DEFAULT_TERMS:
        if language.value in terms:
            terms[language.value].update([preferred, *variants])
    return terms


def _texts_by_language(terms: dict[str, set[str]]) -> dict[str, list[str]]:
    texts: dict[str, list[str]] = {code: [] for code in WESTERN}
    for document in golden.documents():
        code = document["language"]
        if code in texts:
            texts[code] += [case["text"] for case in document["cases"]]
            texts[code] += [case["text"] for case in document["standalone"]]
    for language, text in BASELINE_TEXTS.items():
        if language.value in texts:
            texts[language.value].append(text)
    for language, preferred, variants, _ in DEFAULT_TERMS:
        for term in [preferred, *variants] if language.value in texts else []:
            texts[language.value].append(f"x {term} y. {term}-z ({term})")
    return texts


def test_plain_matchers_agree_with_the_old_pattern() -> None:
    terms = _terms_by_language()
    texts = _texts_by_language(terms)
    pairs = 0
    for code in WESTERN:
        for term in sorted(terms[code]):
            if not term or term != term.strip():
                continue
            matchers = PlainMatchers([("LOWER", [term])])
            plain = (
                not re.search(r"\s", term) and re.match(r"\w", term[0]) and re.match(r"\w", term[-1])
            )
            for text in texts[code]:
                old = {
                    m.span() for m in re.finditer(rf"\b{re.escape(term)}\b", text, re.IGNORECASE)
                }
                new = {(s, e) for _, s, e in matchers.hits(text)[0]}
                assert (new == old) if plain else (old <= new), (term, text)
                pairs += 1
    assert pairs > 1000


def test_plain_matchers_stay_linear_on_a_large_text() -> None:
    german = {
        t["text"]
        for domain in golden._load("termbase.json")["domains"]
        for concept in domain["concepts"]
        for section in concept["sections"]
        if section["language"] == "de"
        for t in section["terms"]
    }
    matchers = PlainMatchers([("LOWER", sorted(german))])
    sentence = "Bitte den Login prüfen, dann die Anmeldung und die E-Mail senden. "
    text = sentence * (100_000 // len(sentence))
    started = time.perf_counter()
    assert matchers.hits(text)[0]
    assert time.perf_counter() - started < 2


def test_matcher_cache_builds_once_per_key() -> None:
    cache = MatcherCache()
    calls: list[str] = []

    def build(name: str):
        calls.append(name)
        return object()

    first = cache.get("a", 1, lambda: build("a"))
    assert cache.get("a", 1, lambda: build("a")) is first
    cache.get("b", 1, lambda: build("b"))
    assert calls == ["a", "b"]
    assert len(cache) == 2
    cache.clear()
    assert len(cache) == 0


def test_matcher_cache_drops_the_least_recently_used_entry() -> None:
    cache = MatcherCache(max_terms=10)
    cache.get("a", 4, object)
    cache.get("b", 4, object)
    cache.get("c", 4, object)
    assert _keys(cache) == ["b", "c"]
    cache.clear()
    cache.get("a", 4, object)
    cache.get("b", 4, object)
    cache.get("a", 4, object)
    cache.get("c", 4, object)
    assert _keys(cache) == ["a", "c"]


def _keys(cache: MatcherCache) -> list[str]:
    return list(cache._entries)


def test_matcher_cache_keeps_an_oversized_new_entry_alone() -> None:
    cache = MatcherCache(max_terms=10)
    cache.get("a", 4, object)
    cache.get("b", 4, object)
    cache.get("big", 20, object)
    assert _keys(cache) == ["big"]


def test_matcher_cache_stores_nothing_when_build_raises() -> None:
    cache = MatcherCache(max_terms=10)
    cache.get("a", 4, object)

    def fail():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        cache.get("b", 8, fail)
    assert _keys(cache) == ["a"]
    cache.get("c", 6, object)
    assert _keys(cache) == ["a", "c"]


def test_matcher_cache_serves_concurrent_requests_for_a_new_key() -> None:
    cache = MatcherCache()
    barrier = threading.Barrier(8)

    def ask() -> object:
        barrier.wait()
        return cache.get("k", 1, lambda: (time.sleep(0.01), object())[1])

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: ask(), range(8)))
    assert all(result is results[0] for result in results)
    assert len(cache) == 1


DOTLESS_I, DOTTED_I, LONG_S, FINAL_SIGMA, KELVIN = map(chr, (0x131, 0x130, 0x17F, 0x3C2, 0x212A))


@pytest.mark.parametrize(
    ("term", "text"),
    [
        ("sign in", f"s{DOTLESS_I}gn in"),
        ("istanbul", f"{DOTTED_I}stanbul"),
        (f"{DOTTED_I}stanbul", "istanbul"),
        ("seit", f"{LONG_S}eit"),
        (chr(0x39F) + chr(0x3A3), chr(0x3BF) + FINAL_SIGMA),
        ("kelvin", f"{KELVIN}elvin"),
        ("STRASSE", "strasse"),
    ],
)
def test_ignoring_case_finds_what_the_old_pattern_found(term: str, text: str) -> None:
    assert re.fullmatch(rf"\b{re.escape(term)}\b", text, re.IGNORECASE)
    assert PlainMatchers([("LOWER", [term])]).hits(text)[0] == [(0, 0, len(text))]


def test_ignoring_case_adds_no_equivalence() -> None:
    assert PlainMatchers([("LOWER", ["Strasse"])]).hits("Stra" + chr(0xDF) + "e")[0] == []


def test_ignore_case_agrees_with_the_regex_engine_for_every_character() -> None:
    from app.checkers.token_matching import ignore_case

    for code in range(0x20, 0x30000):
        char = chr(code)
        if 0xD800 <= code <= 0xDFFF:
            continue
        key = ignore_case(char)
        assert len(key) == 1 and ignore_case(key) == key, hex(code)
        if key != char:
            assert re.fullmatch(re.escape(key), char, re.IGNORECASE), hex(code)
        for other in {char.lower(), char.upper(), char.swapcase()}:
            if len(other) == 1 and re.fullmatch(re.escape(other), char, re.IGNORECASE):
                assert ignore_case(other) == key, hex(code)


class _Counted(tuple):  # type: ignore[type-arg]
    compared = 0

    def __ne__(self, other: object) -> bool:
        type(self).compared += 1
        return tuple(self) != other


def test_a_repeated_word_compares_whitespace_only_for_the_hits_it_keeps() -> None:
    # A term of one repeated word matches at every position. Comparing the whitespace
    # of every such candidate is quadratic; a time bound for it failed on a loaded runner.
    term = " ".join(["a"] * 2000)
    matchers = PlainMatchers([("LOWER", [term])])
    matchers._gaps[0][0] = _Counted(matchers._gaps[0][0])
    hits = matchers.hits(" ".join(["a"] * 4000))[0]
    assert [(s, e) for _, s, e in hits] == [(0, 3999), (4000, 7999)]
    assert _Counted.compared == 2


@pytest.mark.parametrize(("length", "found"), [(10, 31), (11, 3)])
def test_only_short_terms_have_overlapping_hits(length: int, found: int) -> None:
    matchers = PlainMatchers([("LOWER", [" ".join(["a"] * length)])])
    assert len(matchers.hits(" ".join(["a"] * 40))[0]) == found

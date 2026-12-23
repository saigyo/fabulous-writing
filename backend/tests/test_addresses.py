import time

import pytest

from app.checkers.addresses import address_spans

CASES: list[tuple[str, list[str]]] = [
    ("Siehe https://example.org/login/start dort.", ["https://example.org/login/start"]),
    ("(https://example.org/login).", ["https://example.org/login"]),
    ("https://de.wikipedia.org/wiki/Login_(Informatik).", ["https://de.wikipedia.org/wiki/Login_(Informatik)"]),
    ("https://example.org. Login", ["https://example.org"]),
    ("**https://example.org/a**:", ["https://example.org/a"]),
    ("„https://example.org“", ["https://example.org"]),
    ("`https://example.org`", ["https://example.org"]),
    ("<https://example.org>", ["https://example.org"]),
    ('"https://example.org"', ["https://example.org"]),
    ("|https://example.org|", ["https://example.org"]),
    ("https://example.org/ログイン", ["https://example.org/"]),
    ("https://a.org/x]", ["https://a.org/x"]),
    ("{https://a.org/x}", ["https://a.org/x"]),
    ("https://a.org/x。", ["https://a.org/x"]),
    ("https://a.org/x?…;'_~", ["https://a.org/x"]),
    ("ftp://x/y", ["ftp://x/y"]),
    ("HTTPS://EXAMPLE.ORG", ["HTTPS://EXAMPLE.ORG"]),
    ("http:// und", []),
    ("https://. x", []),
    ("https://a.org/?u=https://b.org/x y", ["https://a.org/?u=https://b.org/x"]),
    ("a WWW.Example.org/login!", ["WWW.Example.org/login"]),
    ("www. da", []),
    ("xwww.example.org", []),
    ("github.com/login, x", ["github.com/login"]),
    ("github.com/", ["github.com/"]),
    ("müller.de/login", ["müller.de/login"]),
    ("GitHub.com/login", []),
    ("web.de", []),
    ("Login/Logout and/or usw./etc. Node.js", []),
    ("web.de und info@web.de.", ["info@web.de"]),
    ("info@müller.de", ["info@müller.de"]),
    ("メールlogin@example.orgへ", ["login@example.org"]),
    ("詳細はgithub.com/loginを参照。", ["github.com/login"]),
    ("详见www.example.org/login页面", ["www.example.org/login"]),
    ("a@b", []),
    ("@login", []),
    ('[Login](/login "Zum Login")', ["/login"]),
    ("![a](img/login.png)", ["img/login.png"]),
    ("([Login](/login))", ["/login"]),
    ("[a](b(c)d) Login", ["b(c)d"]),
    ("[a](</my login>)", ["/my login"]),
    ("[a](Login und so)", []),
    ("[a](Login", []),
    ("[a](Login (siehe oben)", []),
    ('[a](Login "offen (so)', []),
    ("[a](x (y)", []),
    ("[a]()", []),
    ("a@b._", []),
    ("[a](/l (T))", ["/l"]),
    ('[a](/l "T" )', ["/l"]),
    ("[a](/l )", ["/l"]),
    ("'info@web.de'", ["info@web.de"]),
    ("_info@web.de_", ["info@web.de"]),
    ("[a](Login\nb)", []),
    ('[a](/login "offen', []),
    ('[a](/login "offen\n)', []),
    ("[hilfe]: /login/start.md", ["/login/start.md"]),
    ('[h]: /login "Der Login"', ["/login"]),
    ("[h]: </my login>", ["/my login"]),
    ("[h]: /login\r\nx", ["/login"]),
    ("[h]: <Login", []),
    ("[h]: <Login> x", []),
    ("[^1]: Login", []),
    ("[^1]: Login ist nötig.", []),
    ("[Hinweis]: Login ist nötig.", []),
    ("x [h]: /login", []),
    ("[https://a.org/x](https://a.org/login)", ["https://a.org/x", "https://a.org/login"]),
    ("[Mail](mailto:info@alt.example.org)", ["mailto:info@alt.example.org"]),
    ("john&login@example.org, a*b@example.org", ["john&login@example.org", "a*b@example.org"]),
    ("**info@web.de** &info@web.de", ["info@web.de", "info@web.de"]),
    ("[a](</login>)", ["/login"]),
    ('[a](</login> "T")', ["/login"]),
    ("[a](</login>", []),
    ('[a](</login> "offen', []),
    ("[a](</login>x)", []),
    ("[a](<login)", []),
    ("[a](a(b )", []),
    ("[a](" + 8 * "(" + "x" + 8 * ")" + ")", [8 * "(" + "x" + 8 * ")"]),
    ("[a](" + 9 * "(" + "x" + 9 * ")" + ")", []),
    ("[a]( /login )", ["/login"]),
    ('[a](\t</my login> "T")', ["/my login"]),
    ("[a]( Login und so )", []),
    ('[a](/login "Use ](Login/start)")', ["/login"]),
    ("a](Login)", []),
    (r"\[a](Login)", []),
    ("[a [b] c](/login)", ["/login"]),
    ("[![a](img/login.png)](/login)", ["img/login.png", "/login"]),
    ("[a](b [c](/login)", ["/login"]),
    (r"[a](/login\)path)", [r"/login\)path"]),
    (r"[a](/login\(path)", [r"/login\(path"]),
    (r"[a](/login\\) Login)", ["/login\\\\"]),
    (r"[a](</a\>login>)", [r"/a\>login"]),
    (r'[a](/login "Der \"Login\"")', ["/login"]),
    (r'[h]: /login "Der \"Login\""', ["/login"]),
    ("", []),
    ("🙂 https://a.org 🙂", ["https://a.org"]),
]


@pytest.mark.parametrize(("text", "expected"), CASES)
def test_address_spans(text: str, expected: list[str]) -> None:
    assert [text[begin:end] for begin, end in address_spans(text)] == expected


COST_UNITS = [
    "a",
    "@",
    "a@",
    "](",
    "](a ",
    "(",
    "www.a/",
    "a.",
    "a.aa/",
    "://",
    "a://",
    "[",
    "[a]:",
    '"(',
    "](<",
    '](a "',
    "](a '",
    "](a (",
    '](("',
    "[a]: b \n",
    "[](",
    "[](a",
    "[](a ",
    "[](<",
    "[](<a> ",
    '[](a "',
    "[](a (",
    '[](a "\\"',
    "[]((a)",
    "[](\\(",
]


def _best_of_three(text: str) -> float:
    best = float("inf")
    for _ in range(3):
        started = time.perf_counter()
        address_spans(text)
        best = min(best, time.perf_counter() - started)
    return best


@pytest.mark.parametrize("unit", COST_UNITS, ids=repr)
def test_cost_grows_linearly(unit: str) -> None:
    small = _best_of_three(unit * (50_000 // len(unit)))
    large = _best_of_three(unit * (200_000 // len(unit)))
    assert large / small < 10

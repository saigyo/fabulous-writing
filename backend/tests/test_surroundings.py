import pytest

from app.checkers import surroundings
from app.checkers.surroundings import Surroundings, equal_in_capitals, in_capital_letters

URL = "https://example.org/seite"


@pytest.mark.parametrize(
    ("line", "hit", "stored", "expected"),
    [
        ("LOGIN PRÜFEN", "LOGIN", "Login", True),
        ("# LOGIN", "LOGIN", "Login", True),
        ("LOGIN", "LOGIN", "Login", True),
        ("GitHub LOGIN EINRICHTEN", "LOGIN", "Login", True),
        ("Bitte den LOGIN prüfen.", "LOGIN", "Login", False),
        ("Bitte\nLOGIN\nprüfen", "LOGIN", "Login", True),
        ("DIE STRASSE ist lang.", "STRASSE", "Strasse", False),
        ("DIE STRASSE IST lang.", "STRASSE", "Strasse", True),
        ("GROßE STRASSE", "STRASSE", "Strasse", True),
        ("A LOGIN 5 B", "LOGIN", "Login", True),
        ("a LOGIN PRÜFEN", "LOGIN", "Login", True),
        ("A PC B", "PC", "PC", False),
        ("Login PRÜFEN", "Login", "Login", False),
        ("PC", "PC", "PC", False),
        ("PC PRÜFEN", "PC", "PC", True),
        ("Der PC läuft.", "PC", "PC", False),
        ("Mit TV, PC, USB und Radio.", "PC", "PC", False),
        ("MÜLLER & SÖHNE", "&", "&", True),
        ("IBM & SAP liefern", "&", "&", False),
        ("&", "&", "&", False),
    ],
)
def test_in_capitals(line: str, hit: str, stored: str, expected: bool) -> None:
    start = line.index(hit)
    around = Surroundings(line, [])
    assert around.in_capitals(start, start + len(hit), stored) is expected


def test_a_word_of_an_address_is_no_neighbour() -> None:
    line = f"SIEHE LOGIN {URL}"
    at = line.index(URL)
    assert Surroundings(line, [(at, at + len(URL))]).in_capitals(6, 11, "Login")
    assert not Surroundings(line, []).in_capitals(6, 11, "Login")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Anmeldung", "ANMELDUNG"),
        ("Visual Studio Code", "VISUAL STUDIO CODE"),
        ("Straße", "STRASSE"),
        ("an archive", "AN ARCHIVE"),
        ("3D-Druck", "3D-DRUCK"),
        ("iPhone", "iPhone"),
        ("GitHub Actions", "GitHub Actions"),
        ("macOS", "macOS"),
        ("VMs", "VMs"),
        ("C++", "C++"),
        ("AT&T", "AT&T"),
    ],
)
def test_in_capital_letters(text: str, expected: str) -> None:
    assert in_capital_letters(text) == expected


@pytest.mark.parametrize(
    ("other", "expected"), [("STRAẞE", True), ("STRAßE", True), ("STRASE", False)]
)
def test_equal_in_capitals(other: str, expected: bool) -> None:
    assert equal_in_capitals("STRASSE", other) is expected


@pytest.mark.parametrize(
    ("text", "hit", "suggestion", "expected"),
    [
        ("Müller&Söhne", "&", "und", " und "),
        ("Müller & Söhne", "&", "und", "und"),
        ("10%", "%", "Prozent", " Prozent"),
        ("ASP.Net", ".Net", ".NET", ".NET"),
        ("c++11", "c++", "CPP", "CPP "),
        ("&co", "&", "und", "und "),
        ("co&", "&", "und", " und"),
        ("Müller&Söhne", "&", "", ""),
        ("1c++", "c++", "CPP", "CPP"),
        ("&ab", "&a", "und", "und"),
        ("Müller _&_ Söhne", "&", "und", "und"),
        ("Cafe\u0301&Bar", "&", "und", " und "),
        ("Cafe\u0301bar", "Cafe\u0301", "Kaffee", "Kaffee"),
        ("c++11", "c++", "Cafe\u0301", "Cafe\u0301 "),
    ],
)
def test_spaced(text: str, hit: str, suggestion: str, expected: str) -> None:
    start = text.index(hit)
    assert Surroundings(text, []).spaced(start, start + len(hit), suggestion) == expected


class CountedWords(list):
    read = 0

    def __iter__(self):
        for word in super().__iter__():
            self.read += 1
            yield word

    def __getitem__(self, index):
        found = super().__getitem__(index)
        self.read += len(found) if isinstance(index, slice) else 1
        return found


def test_neighbours_are_read_once(monkeypatch) -> None:
    calls = []
    pattern = surroundings._WORD

    class Counted:
        def finditer(self, *args):
            calls.append(args)
            return pattern.finditer(*args)

    monkeypatch.setattr(surroundings, "_WORD", Counted())
    line = "AB & " * 2_000
    around = Surroundings(line, [])
    assert around._starts and around._ends
    words = around.__dict__["_words"] = CountedWords(around._words)
    for start in range(3, len(line), 5):
        assert around.in_capitals(start, start + 1, "&")
    assert len(calls) == 1
    assert len(words) == 2_000
    assert words.read <= 4 * 2_000  # two neighbours on each side of each hit

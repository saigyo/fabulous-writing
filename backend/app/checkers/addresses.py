import re
from collections.abc import Iterator

_CJK = "\u3000-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef\U00020000-\U0003ffff"
_RUN = re.compile(rf'[^\s<>"`|„“”‚‘’«»‹›{_CJK}]+')
_SCHEME_CHAR = re.compile(r"[a-z0-9+.-]", re.IGNORECASE)
_WWW = re.compile(rf"(?<![^\W{_CJK}])www\.(?=[^\W_])", re.IGNORECASE)
_HOST_WITH_PATH = re.compile(
    rf"(?<![.-])(?<![^\W{_CJK}])(?:[a-z0-9ß-öø-ÿ-]++\.)++[a-z]{{2,}}+/"
)
_LOCAL_CHAR = re.compile(r"[\w.%+'-]")
_MAIL_HOST = re.compile(r"[\w-]++(?:\.[\w-]++)++")
_TRAILING = ".,;:!?…'*_~"
_OPENING = {")": "(", "]": "[", "}": "{"}
_WORD_RUN = re.compile(r"\S+")
_ANGLE_TARGET = re.compile(r"\]\(<([^<>\n]*+)>")
_DEFINITION = re.compile(
    r"""^\ {0,3}\[(?!\^)[^\]\n]++\]:[ \t]*+(<[^<>\n]*+>|\S++)[ \t]*+"""
    r"""(?:"[^"\n]*"|'[^'\n]*'|\([^)\n]*\))?[ \t]*$""",
    re.MULTILINE,
)


def address_spans(text: str) -> list[tuple[int, int]]:
    found = [span for run in _RUN.finditer(text) for span in _in_run(text, run.start(), run.end())]
    found += _link_targets(text)
    found = sorted((begin, end) for begin, end in found if begin < end)
    merged: list[tuple[int, int]] = []
    for begin, end in found:
        if merged and begin < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((begin, end))
    return merged


def _back(text: str, pos: int, limit: int, allowed: re.Pattern[str]) -> int:
    while pos > limit and allowed.match(text[pos - 1]):
        pos -= 1
    return pos


def _end(text: str, start: int, limit: int) -> int:
    opened: dict[str, int] = dict.fromkeys(_OPENING.values(), 0)
    end = start
    while end < limit:
        char = text[end]
        if char in opened:
            opened[char] += 1
        elif char in _OPENING:
            if not opened[_OPENING[char]]:
                break
            opened[_OPENING[char]] -= 1
        end += 1
    while end > start and text[end - 1] in _TRAILING:
        end -= 1
    return end


def _in_run(text: str, begin: int, limit: int) -> Iterator[tuple[int, int]]:
    starts: list[tuple[int, int]] = []
    at = text.find("://", begin, limit)
    while at != -1:
        first = _back(text, at, begin, _SCHEME_CHAR)
        while first < at and not text[first].isalpha():
            first += 1
        if first < at:
            starts.append((first, at + 4))
        at = text.find("://", at + 3, limit)
    for pattern in (_WWW, _HOST_WITH_PATH):
        starts += [match.span() for match in pattern.finditer(text, begin, limit)]
    done = begin
    for first, least in sorted(starts):
        if first >= done and (end := _end(text, first, limit)) >= least:
            yield first, end
            done = end
    at = text.find("@", begin, limit)
    while at != -1:
        host = _MAIL_HOST.match(text, at + 1, limit)
        first = _back(text, at, begin, _LOCAL_CHAR)
        if host and first < at:
            yield first, host.end()
        at = text.find("@", at + 1, limit)


def _link_targets(text: str) -> Iterator[tuple[int, int]]:
    for pattern in (_ANGLE_TARGET, _DEFINITION):
        yield from (match.span(1) for match in pattern.finditer(text))
    if "](" not in text:
        return
    line_end = last_close = -1
    for run in _WORD_RUN.finditer(text):  # run by run keeps the cost linear
        if run.start() > line_end:
            line_end = text.find("\n", run.start())
            line_end = len(text) if line_end == -1 else line_end
            last_close = text.rfind(")", run.start(), line_end)
        opened: list[tuple[int, bool]] = []
        for at in range(run.start(), run.end()):
            if text[at] == "(":
                opened.append((at, at > run.start() and text[at - 1] == "]"))
            elif text[at] == ")" and opened:
                begin, link = opened.pop()
                if link:
                    yield begin + 1, at
        after = run.end()
        while after < len(text) and text[after] in " \t":
            after += 1
        if after <= last_close and text[after] in "\"'()":
            yield from ((begin + 1, run.end()) for begin, link in opened if link)

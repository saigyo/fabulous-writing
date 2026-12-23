import re
from collections.abc import Iterator

_CJK = "\u3000-\u30ff\u31f0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef\U00020000-\U0003ffff"
_RUN = re.compile(rf'[^\s<>"`|„“”‚‘’«»‹›{_CJK}]+')
_SCHEME_CHAR = re.compile(r"[a-z0-9+.-]", re.IGNORECASE)
_WWW = re.compile(rf"(?<![^\W{_CJK}])www\.(?=[^\W_])", re.IGNORECASE)
_HOST_WITH_PATH = re.compile(
    rf"(?<![.-])(?<![^\W{_CJK}])(?:[a-z0-9ß-öø-ÿ-]++\.)++[a-z]{{2,}}+/"
)
_LOCAL_CHAR = re.compile(r"[\w.%+'&*-]")
_MAIL_HOST = re.compile(r"(?:[^\W_]|-)++(?:\.(?:[^\W_]|-)++)++")
_TRAILING = ".,;:!?…'*_~"
_OPENING = {")": "(", "]": "[", "}": "{"}
_TITLE = (
    r"""(?:"(?:\\.|[^"\\\n])*+"|'(?:\\.|[^'\\\n])*+'|\((?:\\.|[^()\\\n])*+\))"""
)
_ANGLE_TARGET = r"<((?:\\.|[^<>\\\n])*+)>"
_LABEL_MARK = re.compile(r"\\[^\w\s]|\[|\]\(?")
_TARGET_START = re.compile(rf"[ \t]*+(?:{_ANGLE_TARGET})?+")
_TARGET_PART = re.compile(r"(?:\\[^\w\s]|[^\s()])*+")
_MAX_NESTED = 8
_LINK_END = re.compile(rf"[ \t]*+{_TITLE}?+[ \t]*+\)")
_DEFINITION = re.compile(
    rf"^\ {{0,3}}\[(?!\^)[^\]\n]++\]:[ \t]*+(?:{_ANGLE_TARGET}|(?!<)(\S++))[ \t]*+{_TITLE}?+[ \t\r]*$",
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
        while first < at and text[first] in "'_&*":
            first += 1
        if host and first < at:
            yield first, host.end()
        at = text.find("@", at + 1, limit)


def _link_targets(text: str) -> Iterator[tuple[int, int]]:
    yield from (match.span(match.lastindex) for match in _DEFINITION.finditer(text))
    if "](" not in text:
        return
    open_labels = 0
    at = 0
    while mark := _LABEL_MARK.search(text, at):
        at = mark.end()
        if mark.group() == "[":
            open_labels += 1
        elif mark.group().startswith("]") and open_labels:
            open_labels -= 1
            if mark.group() == "](" and (target := _target(text, at)):
                begin, end, at = target
                yield begin, end


def _target(text: str, at: int) -> tuple[int, int, int] | None:
    """Start and end of the link target at `at`, and the end of the link."""
    start = _TARGET_START.match(text, at)
    assert start is not None
    if start.group(1) is not None:
        (begin, end), after = start.span(1), start.end()
    elif text.startswith("<", start.end()):
        return None
    else:
        begin = start.end()
        end = after = _bare_target_end(text, begin)
        if end < begin:
            return None
    closing = _LINK_END.match(text, after)
    return (begin, end, closing.end()) if closing else None


def _bare_target_end(text: str, at: int) -> int:
    """-1 if a bracket is not closed, or too many are open."""
    nested = 0
    while part := _TARGET_PART.match(text, at):
        at = part.end()
        bracket = text[at : at + 1]
        if bracket == "(" and nested < _MAX_NESTED:  # the limit keeps the cost linear
            nested += 1
        elif bracket == ")" and nested:
            nested -= 1
        else:
            return -1 if nested else at
        at += 1
    return -1

import re
from collections.abc import Callable, Iterator
from typing import Any

# Sudachi, the tokenizer of the Japanese pipeline, accepts 49,149 bytes of UTF-8
# per call, and 65,535 bytes after its normalization, which turns one character
# into up to 33 bytes. The pipeline also needs about 50 KB of memory per
# character, so running it on a whole long document can exhaust the server.
PART_CHARS = {"ja": 1_900}

# Where to cut, best first. A sentence end comes before a line break, which can lie
# inside a sentence: the parser sees one part at a time. A single space stays with
# the token before it, as in the tokens of the whole text.
_CUTS = (
    re.compile(r"[。！？]+(?![。！？」』）]) ?"),
    re.compile(r"(?<=\S) ?(?=\s*\n)"),
    re.compile(r"[、\s]"),
)


def split(text: str, language: str) -> Iterator[str]:
    size = PART_CHARS.get(language, len(text))
    start = 0
    while len(text) - start > size:
        limit = start + size
        end = next(filter(None, (_last(cut, text, start, limit) for cut in _CUTS)), limit)
        yield text[start:end]
        start = end
    yield text[start:]


def _last(cut: re.Pattern[str], text: str, start: int, limit: int) -> int | None:
    # One character more than fits, to see what follows a cut at the limit.
    ends = [match.end() for match in cut.finditer(text, start, limit + 1)]
    return max((end for end in ends if start < end <= limit), default=None)


def in_parts(run: Callable[[str], Any], text: str, language: str) -> Any:
    """The Doc that `run` makes of the text, built from parts if the text is long."""
    docs = [run(part) for part in split(text, language)]
    if len(docs) == 1:
        return docs[0]
    from spacy.tokens import Doc

    joined = Doc.from_docs(docs, ensure_whitespace=False, exclude=["user_data", "tensor"])
    # GiNZA reports them, ja_core_news_sm does not.
    if "sub_tokens" in docs[0].user_data:
        joined.user_data["sub_tokens"] = [
            split for doc in docs for split in doc.user_data["sub_tokens"]
        ]
    return joined

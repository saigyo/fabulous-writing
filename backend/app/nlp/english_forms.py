"""English word forms from LemmInflect, the only module that imports it.

The library registers spaCy token extensions and loads its model data when it
is imported, so the import happens on first use.
"""

import logging
from functools import lru_cache

from app.services.terminology.model import PartOfSpeech

FORM_TAGS_OF: dict[PartOfSpeech, frozenset[str]] = {
    PartOfSpeech.NOUN: frozenset({"NNS"}),
    PartOfSpeech.PROPER_NOUN: frozenset({"NNS"}),
    PartOfSpeech.VERB: frozenset({"VBD", "VBN", "VBG", "VBZ"}),
    PartOfSpeech.ADJECTIVE: frozenset({"JJR", "JJS"}),
}
FORM_TAGS = frozenset().union(*FORM_TAGS_OF.values())

# Forms the library gets wrong or reduces to a different lemma.
OVERRIDES: dict[tuple[str, str], str] = {
    ("grok", "VBG"): "grokking",
    ("grok", "VBD"): "grokked",
    ("grok", "VBN"): "grokked",
    ("sync", "VBG"): "syncing",
    ("metadata", "NNS"): "metadata",
}

# "was" or "were" depends on the subject, which the generator does not read.
_NOT_GENERATED = frozenset({("be", "VBD")})

_MAX_LEMMA_LENGTH = 64
_log = logging.getLogger(__name__)
_library_failed = False


def _library_broke(error: Exception) -> None:
    global _library_failed
    _library_failed = True
    _log.warning("English word forms are unavailable: %s", error)

_UPOS = {
    PartOfSpeech.NOUN: "NOUN",
    PartOfSpeech.PROPER_NOUN: "NOUN",
    PartOfSpeech.VERB: "VERB",
    PartOfSpeech.ADJECTIVE: "ADJ",
    PartOfSpeech.ADVERB: "ADV",
}


# The library's guesses for unknown adjectives ("significanter") reduce back to
# the adjective, so no round trip catches them.
_NOT_GUESSED = frozenset({"JJR", "JJS"})


def plain_word(word: str) -> bool:
    return bool(word) and all(c.isalpha() or c == "'" for c in word)


@lru_cache(maxsize=10_000)
def _inflect_cached(lemma: str, tag: str) -> tuple[str, ...]:
    override = OVERRIDES.get((lemma, tag))
    if override is not None:
        return (override,)
    if _library_failed:
        return ()
    try:
        from lemminflect import getInflection

        return tuple(getInflection(lemma, tag=tag, inflect_oov=tag not in _NOT_GUESSED))
    except Exception as error:
        _library_broke(error)
        return ()


def _forms(lemma: str, tag: str) -> tuple[str, ...]:
    if tag not in FORM_TAGS or len(lemma) > _MAX_LEMMA_LENGTH or not plain_word(lemma):
        return ()
    if (lemma.lower(), tag) in _NOT_GENERATED:
        return ()
    return _inflect_cached(lemma.lower(), tag)


def inflect(lemma: str, tag: str) -> str | None:
    forms = _forms(lemma, tag)
    return forms[0] if forms else None


def plural_may_be_the_lemma(lemma: str) -> bool:
    """True when the library also lists the noun itself as its plural.

    It does so for uncountable nouns ("information") and for nouns used both
    ways ("part"), and cannot tell the two apart.
    """
    return lemma.lower() in _forms(lemma, "NNS")[1:]


@lru_cache(maxsize=10_000)
def _known_cached(word: str, upos: str) -> bool:
    if _library_failed:
        return False
    try:
        from lemminflect import getAllInflections

        return bool(getAllInflections(word, upos))
    except Exception as error:
        _library_broke(error)
        return False


def known_as(word: str, part_of_speech: PartOfSpeech) -> bool:
    """True when the library lists the word as this part of speech, guessing nothing."""
    upos = _UPOS.get(part_of_speech)
    if upos is None or len(word) > _MAX_LEMMA_LENGTH or not plain_word(word):
        return False
    return _known_cached(word.lower(), upos)


def lemmas(form: str, part_of_speech: PartOfSpeech) -> frozenset[str]:
    form = form.lower()
    found = {lemma for (lemma, _tag), value in OVERRIDES.items() if value == form}
    upos = _UPOS.get(part_of_speech)
    if upos is not None and not _library_failed and len(form) <= _MAX_LEMMA_LENGTH and plain_word(form):
        try:
            from lemminflect import getAllLemmas, getAllLemmasOOV

            for lookup in (getAllLemmas, getAllLemmasOOV):
                for candidates in lookup(form, upos).values():
                    found.update(candidate.lower() for candidate in candidates)
        except Exception as error:
            _library_broke(error)
    return frozenset(found)

"""English word forms from LemmInflect, the only module that imports it.

The library registers spaCy token extensions and loads its model data when it
is imported, so the import happens on first use.
"""

from functools import lru_cache

from app.services.terminology.model import PartOfSpeech

FORM_TAGS = frozenset({"NNS", "VBD", "VBN", "VBG", "VBZ", "JJR", "JJS"})

# Forms the library gets wrong or reduces to a different lemma.
OVERRIDES: dict[tuple[str, str], str] = {
    ("grok", "VBG"): "grokking",
    ("grok", "VBD"): "grokked",
    ("grok", "VBN"): "grokked",
    ("sync", "VBG"): "syncing",
}

_MAX_LEMMA_LENGTH = 64

_UPOS = {
    PartOfSpeech.NOUN: "NOUN",
    PartOfSpeech.PROPER_NOUN: "NOUN",
    PartOfSpeech.VERB: "VERB",
    PartOfSpeech.ADJECTIVE: "ADJ",
    PartOfSpeech.ADVERB: "ADV",
}


def _plain_word(word: str) -> bool:
    return bool(word) and all(c.isalpha() or c == "'" for c in word)


@lru_cache(maxsize=10_000)
def _inflect_cached(lemma: str, tag: str) -> str | None:
    override = OVERRIDES.get((lemma, tag))
    if override is not None:
        return override
    try:
        from lemminflect import getInflection

        forms = getInflection(lemma, tag=tag)
    except Exception:
        return None
    return forms[0] if forms else None


def inflect(lemma: str, tag: str) -> str | None:
    if tag not in FORM_TAGS or len(lemma) > _MAX_LEMMA_LENGTH or not _plain_word(lemma):
        return None
    return _inflect_cached(lemma.lower(), tag)


def lemmas(form: str, part_of_speech: PartOfSpeech) -> frozenset[str]:
    form = form.lower()
    found = {lemma for (lemma, _tag), value in OVERRIDES.items() if value == form}
    upos = _UPOS.get(part_of_speech)
    if upos is not None and len(form) <= _MAX_LEMMA_LENGTH and _plain_word(form):
        try:
            from lemminflect import getAllLemmas, getAllLemmasOOV

            for lookup in (getAllLemmas, getAllLemmasOOV):
                for candidates in lookup(form, upos).values():
                    found.update(candidate.lower() for candidate in candidates)
        except Exception:
            pass
    return frozenset(found)

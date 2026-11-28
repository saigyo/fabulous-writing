import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from app.core.models import Language

# Hunspell dictionaries (spylls) keyed by (directory, language code). When
# installed via scripts/install-dictionaries.sh they make the vetting gate
# morphology-aware and let the terminology checker confirm German compounds
# and find base forms the language model misses.
_dictionaries: dict[tuple[str, str], object] = {}
_dictionaries_lock = threading.Lock()


# The file name is taken from this table, never from the caller's string.
_FILE_NAMES = {language.value: language.value for language in Language}


def hunspell(code: str, dictionaries_dir: Path | None) -> Any | None:
    name = _FILE_NAMES.get(code)
    if dictionaries_dir is None or name is None:
        return None
    key = (str(dictionaries_dir), name)
    with _dictionaries_lock:
        if key not in _dictionaries:
            _dictionaries[key] = None  # degrade open
            if (dictionaries_dir / f"{name}.dic").is_file():
                try:
                    from spylls.hunspell import Dictionary

                    _dictionaries[key] = Dictionary.from_files(
                        str(dictionaries_dir / name)
                    )
                except Exception:
                    pass
        return _dictionaries[key]


MAX_LOOKUP_WORD = 64


def _lookup_stems(dictionary: Any, word: str) -> frozenset[str]:
    # Compound forms carry no stem. Their search grows steeply with the length
    # of the word, and spylls' own case variants take up to 1.7 s for a single
    # capital letter ("I" in French); the lower-cased lookup replaces them.
    # good_forms skips the input conversion that spylls' own lookup applies
    # (typographic apostrophes in French and English).
    try:
        if dictionary.aff.ICONV:
            word = dictionary.aff.ICONV(word)
        return frozenset(
            form.stem.casefold()
            for variant in dict.fromkeys((word, word.lower()))
            for form in dictionary.lookuper.good_forms(
                variant, capitalization=False, compound_forms=False
            )
        )
    except Exception:
        return frozenset()


class StemCache:
    def __init__(self, max_entries: int = 50_000) -> None:
        self._max_entries = max_entries
        self._entries: OrderedDict[tuple[Any, str], frozenset[str]] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def get(self, dictionary: Any, word: str) -> frozenset[str]:
        if len(word) > MAX_LOOKUP_WORD:
            return frozenset()
        key = (dictionary, word)
        with self._lock:
            stems = self._entries.get(key)
            if stems is not None:
                self._entries.move_to_end(key)
                return stems
        stems = _lookup_stems(dictionary, word)
        with self._lock:
            self._entries[key] = stems
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
        return stems


STEMS = StemCache()

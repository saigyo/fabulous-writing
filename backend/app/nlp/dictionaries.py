import threading
from pathlib import Path
from typing import Any

# Hunspell dictionaries (spylls) keyed by (directory, language code). When
# installed via scripts/install-dictionaries.sh they make the vetting gate
# morphology-aware and let the terminology checker confirm German compounds.
_dictionaries: dict[tuple[str, str], object] = {}
_dictionaries_lock = threading.Lock()


def hunspell(code: str, dictionaries_dir: Path | None) -> Any | None:
    if dictionaries_dir is None:
        return None
    key = (str(dictionaries_dir), code)
    with _dictionaries_lock:
        if key not in _dictionaries:
            _dictionaries[key] = None  # degrade open
            if (dictionaries_dir / f"{code}.dic").is_file():
                try:
                    from spylls.hunspell import Dictionary

                    _dictionaries[key] = Dictionary.from_files(
                        str(dictionaries_dir / code)
                    )
                except Exception:
                    pass
        return _dictionaries[key]

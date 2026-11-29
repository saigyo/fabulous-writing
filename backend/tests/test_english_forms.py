import builtins
import subprocess
import sys

import pytest

from app.nlp import english_forms
from app.nlp.english_forms import FORM_TAGS, inflect, lemmas
from app.services.terminology.model import PartOfSpeech

PAIRS = """
document NNS documents · child NNS children · analysis NNS analyses · index NNS indexes|indices · policy NNS policies · box NNS boxes · leaf NNS leaves · person NNS people|persons · mouse NNS mice · criterion NNS criteria · datum NNS data · sheep NNS sheep · status NNS statuses · virus NNS viruses · directory NNS directories · save VBD saved · save VBG saving · save VBZ saves · save VBN saved · go VBD went · go VBN gone · write VBD wrote · write VBN written · run VBG running · stop VBD stopped · copy VBZ copies · copy VBD copied · set VBD set · choose VBD chose · be VBN been · have VBZ has · delete VBG deleting · log VBD logged · sign VBD signed · travel VBD traveled|travelled · panic VBG panicking · lie VBG lying · begin VBN begun · big JJR bigger · big JJS biggest · good JJR better · simple JJS simplest · easy JJR easier · fast JJR faster · dockerize VBD dockerized · dockerize VBG dockerizing · kubelet NNS kubelets · upsert VBD upserted · grok VBG grokking · webhook NNS webhooks · proxy NNS proxies · regex NNS regexes · repo NNS repos · schema NNS schemas|schemata · refactor VBD refactored · deploy VBZ deploys · sync VBG syncing · matrix NNS matrices|matrixes · bus NNS buses · quiz NNS quizzes · metadata NNS metadata
"""

CASES = []
for item in PAIRS.split("·"):
    lemma, tag, forms = item.split()
    CASES.append((lemma, tag, frozenset(forms.split("|"))))

PART = {
    "NNS": PartOfSpeech.NOUN,
    "JJR": PartOfSpeech.ADJECTIVE,
    "JJS": PartOfSpeech.ADJECTIVE,
}


def test_there_are_sixty_one_pairs():
    assert len(CASES) == 61


@pytest.mark.parametrize(("lemma", "tag", "accepted"), CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_inflect_and_round_trip(lemma, tag, accepted):
    form = inflect(lemma, tag)
    assert form in accepted
    assert lemma in lemmas(form, PART.get(tag, PartOfSpeech.VERB))


def test_adjectives_are_not_guessed():
    assert inflect("significant", "JJR") is None
    assert inflect("important", "JJS") is None
    assert inflect("easy", "JJR") == "easier"


@pytest.mark.parametrize(
    ("lemma", "expected"),
    [
        ("information", True),
        ("software", True),
        ("feedback", True),
        ("part", True),
        ("sheep", False),
        ("document", False),
        ("c++", False),
    ],
)
def test_plural_may_be_the_lemma(lemma, expected):
    assert english_forms.plural_may_be_the_lemma(lemma) is expected


@pytest.mark.parametrize("lemma", ["", "c++", "a1", "🙂", "a" * 65])
def test_odd_lemmas_give_none(lemma):
    assert inflect(lemma, "NNS") is None


def test_the_past_of_be_depends_on_the_subject_and_gives_none():
    assert inflect("be", "VBD") is None
    assert inflect("Be", "VBD") is None
    assert inflect("be", "VBZ") == "is"


def test_tag_outside_form_tags_gives_none():
    assert "NN" not in FORM_TAGS
    assert inflect("document", "NN") is None


def _without_the_library(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.split(".")[0] == "lemminflect":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    english_forms._inflect_cached.cache_clear()
    monkeypatch.setattr(english_forms, "_library_failed", False)
    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_missing_library_gives_none(monkeypatch):
    _without_the_library(monkeypatch)
    try:
        assert inflect("document", "NNS") is None
        assert lemmas("documents", PartOfSpeech.NOUN) == frozenset()
    finally:
        english_forms._inflect_cached.cache_clear()


def test_a_failing_library_is_logged_once_and_not_imported_again(monkeypatch, caplog):
    _without_the_library(monkeypatch)
    imports = []
    inner = builtins.__import__

    def counting(name, *args, **kwargs):
        if name.split(".")[0] == "lemminflect":
            imports.append(name)
        return inner(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", counting)
    try:
        with caplog.at_level("WARNING", logger=english_forms.__name__):
            for word in ("document", "file", "folder"):
                assert inflect(word, "NNS") is None
            assert lemmas("documents", PartOfSpeech.NOUN) == frozenset()
            assert lemmas("files", PartOfSpeech.NOUN) == frozenset()
    finally:
        english_forms._inflect_cached.cache_clear()
    warnings = [r for r in caplog.records if r.name == english_forms.__name__]
    assert len(warnings) == 1
    assert len(imports) == 1


@pytest.mark.parametrize(
    ("word", "part", "expected"),
    [
        ("delete", PartOfSpeech.VERB, True),
        ("select", PartOfSpeech.VERB, True),
        ("open", PartOfSpeech.VERB, True),
        ("close", PartOfSpeech.NOUN, True),
        ("document", PartOfSpeech.NOUN, True),
        ("significant", PartOfSpeech.VERB, False),
        ("offline", PartOfSpeech.NOUN, False),
        ("robust", PartOfSpeech.VERB, False),
        ("delete", PartOfSpeech.OTHER, False),
        ("c++", PartOfSpeech.NOUN, False),
    ],
)
def test_known_as(word, part, expected):
    assert english_forms.known_as(word, part) is expected


def test_known_as_without_the_library_is_false(monkeypatch):
    _without_the_library(monkeypatch)
    english_forms._known_cached.cache_clear()
    try:
        assert english_forms.known_as("delete", PartOfSpeech.VERB) is False
    finally:
        english_forms._known_cached.cache_clear()
        english_forms._inflect_cached.cache_clear()


def test_lemmas_of_common_forms():
    assert "document" in lemmas("documents", PartOfSpeech.NOUN)
    assert "go" in lemmas("went", PartOfSpeech.VERB)
    assert "document" in lemmas("Documents", PartOfSpeech.PROPER_NOUN)


def test_lemmas_empty_for_odd_input():
    assert lemmas("", PartOfSpeech.NOUN) == frozenset()
    assert lemmas("c++s", PartOfSpeech.NOUN) == frozenset()
    assert lemmas("documents", PartOfSpeech.OTHER) == frozenset()


def test_second_call_is_cached(monkeypatch):
    import lemminflect

    calls = []
    real = lemminflect.getInflection

    def counting(lemma, tag, **options):
        calls.append((lemma, tag))
        return real(lemma, tag, **options)

    english_forms._inflect_cached.cache_clear()
    monkeypatch.setattr(lemminflect, "getInflection", counting)
    try:
        assert inflect("cacheprobe", "NNS") == inflect("cacheprobe", "NNS")
    finally:
        english_forms._inflect_cached.cache_clear()
    assert len(calls) == 1


def test_importing_the_module_does_not_import_the_library():
    code = (
        "import sys; import app.nlp.english_forms; "
        "sys.exit(1 if 'lemminflect' in sys.modules else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0

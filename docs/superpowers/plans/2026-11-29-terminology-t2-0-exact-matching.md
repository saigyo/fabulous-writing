# Terminology T2.0: Exact and Casing Matching on the Phrase Matcher — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Exact and casing matching for English, German, French, Spanish and Italian run through the phrase matcher that Japanese and Chinese use, over a plain split of the text into words; the per-term regular expressions are removed, and the matchers are cached.

**Architecture:** `token_matching.py` gains the word split, two matcher classes and a cache. `PlainMatchers` (western languages) splits a text once, runs one phrase matcher per group of terms and applies the whitespace rule and the same-term overlap; `TokenMatchers` (also used inside `PlainMatchers`) serves Japanese and Chinese on the tokenizer's tokens. The terminology checker asks a content-keyed cache for the matchers of a domain's terms and turns hits into findings as it does today.

**Tech Stack:** Python 3, FastAPI, Pydantic v2, spaCy 3.8 (`PhraseMatcher`, `Doc`, `Vocab`), pytest. No frontend change.

**Spec:** `docs/superpowers/specs/2026-11-29-terminology-t2-0-exact-matching-design.md`. Golden test data: `backend/tests/data/terminology_t2_0/` (read its `README.md` first). A working prototype of spec 5.1 to 5.5 is in a comment on issue #230; it is a reference for the rules, not for the structure.

## Global Constraints

- **Branch:** all work on `terminology-t2-0-exact-matching` (draft pull request #239), which already holds the spec, the golden data and this plan. Never commit to `main`.
- **No new dependency.** No schema change, no change to the API, to `frontend/`, to `clients/` or to the locales.
- **No lost hit.** Every finding of today's path for a western language is still reported, except where a class of spec section 8 says otherwise. Findings for Japanese and Chinese are byte-identical.
- **Golden data is fixed.** `termbase.json`, `cases.json` and `findings-today.json` are not edited. `findings-expected.json` is not edited either; if the implementation cannot reproduce it, stop and report: that is a decision for the owner, not for the implementer.
- **`backend/tests/data/terminology_baseline.json` is not edited.**
- **Commit trailer on every commit:** `Co-Authored-By: <model> <noreply@anthropic.com>`, naming the model that makes the commit.
- **Backend commands** run from `backend/` with `rtk proxy uv run …`. Put `cd /Users/markus/IdeaProjects/fabulous-writing/backend && …` in the same command. A bare `python` does not exist.
- **Backend gate:** `rtk proxy uv run pytest -q` green with zero warnings, once without and once with the prefix `FW_TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54322/postgres`. One run at a time, never two overlapping.
- **Mutation-verify every new behaviour test** by hand edits, never with sed or copies. State in the task report which mutation was run and how the test failed.
- **Pipelines in tests** come from the session fixture `nlp_registry` (`backend/tests/conftest.py`).
- **Suite runtime:** 29.8 s on SQLite at the start of the branch (2426 passed). The controller records the Postgres time before Task 1. Report a task that adds more than 2 s.
- **No comments that retell the code.** Prefer the simplest correct solution.
- **Ports 5173 and 8000** belong to the owner's dev servers. Never touch them, `backend/data/fabulous.db` or `backend/config.yaml`.
- **The logbook entry is the last commit of the branch, before the pull request is merged**, on the owner's cue.

## Review Focus

Conditions the spec implies but does not spell out as tests. Each has its test in the task named.

1. **A term is edited between two checks** (renamed, case flag toggled, a case-sensitive term changed from forbidden to preferred, a candidate made active): the next check reflects it; the cache never serves a stale matcher. Task 3.
2. **The same term text in two concepts of one domain:** both findings are reported, in the order of the old path. Task 3.
3. **Texts without words and texts with odd characters** (empty, whitespace only, symbols only, an emoji sequence with a zero-width joiner, a NUL character), and a domain whose group of terms is empty: no error, and every span is where the text has it. Tasks 2 and 3.
4. **Large input:** 100,000 characters checked against the test termbase, and 10,000 terms registered: the check stays linear in the text and does not grow with the number of terms after the first check. Tasks 2 and 5.
5. **Two checks of the same domain at the same time**, with a cold cache: both get complete findings. Checks run on the event loop today and do not overlap (spec section 3); the test keeps the cache safe for the day the check moves off the loop. Task 3.

## Readings of the spec that this plan fixes

The spec leaves these to the builder. They are decided here so that the tasks agree.

1. **Word split** (spec 5.1): `re.compile(r"\w+|[^\w\s]")` on the `str`, so Unicode classes apply. Verified: no-break space, narrow no-break space, tab, line separator and ideographic space are skipped; soft hyphen, zero-width space, byte-order mark and a combining mark are words of their own.
2. **Vocabulary** (spec 5.2): `Vocab(lex_attr_getters={LOWER: str.lower})`. Each matcher object owns one. Each word document of a text gets a new one, which is dropped with the document.
3. **Three groups** (spec 5.3), by index: `0` reported and case-sensitive, compared by `ORTH`; `1` reported and not case-sensitive, compared by `LOWER`; `2` casing (preferred and admitted terms with `case_sensitive`), compared by `LOWER`.
4. **Order of status findings.** As on the old path: by the position of the term in the sequence "entry by entry, term by term" (`entry.reported` over the sorted entries), then by start. Group 0 and group 1 hits are merged into this order.
5. **Cache key** (spec 7): `(language.value, source, texts)` where `source` is `"plain"` for the western languages and the model name (`nlp.model_name`) for Japanese and Chinese, and `texts` is a tuple of three tuples of term texts as stored, one per group in registration order. The cache is bounded by the number of registered terms, not by the number of entries: the terms of all entries together stay at or below 50,000; the least recently used entries are dropped first; the newest entry always stays, whatever its size. Measured in the plan review: the matchers for 10,000 two-word terms hold about 33 MB, and every edit of a large domain leaves its old entry behind until it is dropped, so a bound of 64 entries could reach 2 GB.
6. **Whitespace in comparisons and messages** (spec 5.5): `_one_space(text) = re.sub(r"\s+", " ", text)`; a term text is additionally stripped. It applies to the western exact and casing findings only: the quoted text in the message, the comparison in `_casing_ok`, and the membership test against `entry.accepted`. The span keeps the literal text. Base-form, compound, Japanese and Chinese findings are built as today.
7. **Term check** (spec 6): `_exact_hits` builds a `PlainMatchers` for its one term without the cache. The editor checks a draft on every pause in typing; caching drafts would fill the cache with entries nobody asks for again.
8. **Japanese and Chinese** (spec 5.6): a term's words are the token texts of `pipeline.make_doc(term.text)`. The haystack is `analysis.tokens()`, handed to the matcher as it is (hash values do not depend on the vocabulary). No whitespace rule, no same-term overlap. The substring fallback without a model is untouched. One accepted difference: two findings of different terms on the same span come out in the order of the terms; today their order follows the phrase matcher's internal order. The findings themselves are the same.
9. **`phrase_matches` stays** for `term_forms._example_forms`, with its test.
10. **Documents that need a model** (spec 9.3): the pipeline tests of this repository are not marked; they use `nlp_registry` and the models are installed locally and in CI. The golden test therefore runs all nine documents unmarked, and a second test runs the five model-free documents in an app without models.
11. **Regenerating `findings-expected.json`:** after Task 3 one test of the golden suite rewrites the file when `FW_UPDATE_TERMINOLOGY_GOLDEN` is set, and is skipped otherwise. This replaces the prototype for any later decision that changes the data.

## File Structure

| File | Change |
|---|---|
| `backend/tests/terminology_golden.py` | New. Loads the golden data, builds the app with the test termbase, runs documents. |
| `backend/tests/test_terminology_golden.py` | New. The data's own consistency, the nine documents, the standalone texts, the run without models. |
| `backend/app/checkers/token_matching.py` | `Word`, `plain_words`, `TokenMatchers`, `PlainMatchers`, `MatcherCache`, `MATCHERS`. `phrase_matches` stays. |
| `backend/tests/test_token_matching.py` | Extended: the split, both matcher classes, the cache, the reference against the old pattern, large input. |
| `backend/app/checkers/terminology.py` | Western exact and casing passes on `PlainMatchers`; Japanese and Chinese on `TokenMatchers`; `_check_regex`, `_casing_regex` and the regex branch of `_exact_hits` removed. |
| `backend/tests/test_terminology_exact.py` | New. Checker-level tests of Review Focus 1, 2, 3 and 5, the cache, the term check. |
| `backend/scripts/measure_terminology_check.py` | A table for exact terms: first and following checks with 100, 1,000 and 10,000 terms. |
| `backend/tests/data/terminology_t2_0/README.md` | How the expected findings are regenerated after Task 3. |
| `docs/backend-architecture.md`, `docs/terminology-roadmap.md` | Task 5. |
| `docs/LOGBOOK.md` | Last commit, on the owner's cue, before the merge. |

---

### Task 1: The golden data runs against today's path

**Files:**
- Create: `backend/tests/terminology_golden.py`, `backend/tests/test_terminology_golden.py`
- Modify: `backend/scripts/measure_terminology_check.py`

**Interfaces:**
- Produces, in `tests/terminology_golden.py`:

```python
DATA: Path                                   # backend/tests/data/terminology_t2_0
MODEL_FREE: tuple[str, ...]                  # ("de", "en", "fr", "es", "it")
def documents() -> list[dict]                # cases.json["documents"]
def recorded(name: str) -> dict[str, list[dict]]   # "findings-today" or "findings-expected"
def compose(document: dict) -> tuple[str, list[tuple[int, int]]]
    # the text as seed.py's compose builds it, and per case the character range of its own text
def golden_client(tmp_path: Path, nlp: NlpRegistry | None) -> tuple[TestClient, dict[str, int]]
    # an app on a temporary database with both test domains created through the API; domain name -> id.
    # nlp is the session fixture nlp_registry, or None for an app without models
def check(client: TestClient, ids: dict[str, int], document: dict, text: str) -> list[dict]
    # POST /api/checks with checkers ["terminology"]; the findings as the API returns them
def project(findings: list[dict]) -> list[dict]
    # the fields of the golden files (severity, category, source, message, suggestions,
    # suggestions_base_form, span), sorted by start, end and message
def term_texts(client: TestClient, ids: dict[str, int]) -> dict[str, str]
    # rule_id ("terminology.<uid>") -> stored term text, for every term of both test domains
def hits_per_case(findings: list[dict], ranges: list[tuple[int, int]]) -> list[list[str]]
```

  `compose` takes the text from `seed.py` itself (load the module from its path with `importlib.util`), so that there is one definition. With a registry, `golden_client` sets `client.app.state.nlp = nlp` after building the app, as `tests/test_term_check.py` does, so that no test loads the models a second time; with `None` it builds the app with `Settings(nlp=NlpSettings(models={}), …)`. The app is built as in `tests/test_terminology_baseline.py` (`seed_terminology=False`, `auth_headers`).

- [ ] **Step 1: Write the tests** in `test_terminology_golden.py`:
  - `test_data_is_consistent`: 9 documents, 291 cases, 20 standalone texts; every `mark` is `+` when `finds != finds_today` (missing `finds_today` means equal) or `differs` is present, otherwise `=` when `finds` is not empty, otherwise `-`; for both findings files, every finding's `span.text` equals the composed text at its span; for every case marked `=`, the findings inside its range are equal in both files.
  - `test_document_today(key)`, parametrised over the nine keys: `project(check(…))` of the composed text equals `recorded("findings-today")[key]`, and `hits_per_case` equals each case's `finds_today` (or `finds`). On the raw findings, which the golden files cannot pin: every finding has `advice == []`; for the seven documents on the exact domain (`de`, `en`, `fr`, `es`, `it`, `ja`, `zh`), every finding has `suggestions_base_form` false and names the term it matched, that is, with `norm(x) = re.sub(r"\s+", " ", x.strip()).casefold()`, `norm(span text) == norm(term_texts[rule_id])`. (Checked on the old path and with the prototype: holds for every finding. A casing finding names the preferred term, whose text differs from the span only in case.)
  - `test_standalone_today(key)`, over the five keys with standalone texts: for each text, the span texts of its findings equal `finds_today` (or `finds`).
- [ ] **Step 2: Run them.** Expected: all pass. This is the check of spec 9.2 that data and harness agree while the old path is in place. A failure here is a defect of the harness.
- [ ] **Step 3: Measure the old path.** Extend `measure_terminology_check.py` by a table "exact terms": German and English, 5,000 characters, 100, 1,000 and 10,000 forbidden terms without switches (two-word terms `Begriff{i} Wort{i}`, plus one term that occurs in the text), terminology checker only. Two columns, each the median over the runs: the whole check, and the store read alone (`store.list_sections`). The old path has no cache, so there is no first check to tell apart. Run it and put the table into the task report and into the section Measurements. For orientation, from the plan review: about 3, 41 and 427 ms per check, of which the store read is 0.5, 4 and 43 ms.
- [ ] **Step 4: Run the backend gate** on both backends and report both suite times.
- [ ] **Step 5: Commit** `test(terminology): the golden data against today's path`.

---

### Task 2: Word split, matchers and cache

**Files:**
- Modify: `backend/app/checkers/token_matching.py`, `backend/tests/test_token_matching.py`

**Interfaces:**
- Produces, in `app/checkers/token_matching.py`:

```python
class Word(NamedTuple):
    text: str
    start: int
    end: int

def plain_words(text: str) -> list[Word]                       # Reading 1

class TokenMatchers:
    def __init__(self, groups: Sequence[tuple[str, Sequence[Sequence[str]]]]) -> None
        # per group: the attribute ("ORTH" or "LOWER") and, per term, its words
    def matches(self, group: int, doc: Any) -> list[tuple[int, int, int]]
        # (index of the term in its group, start token, end token), sorted; doc may come from any vocabulary

class PlainMatchers:
    def __init__(self, groups: Sequence[tuple[str, Sequence[str]]]) -> None
        # per group: the attribute and the term texts as stored
    def hits(self, text: str) -> list[list[tuple[int, int, int]]]
        # per group: (index of the term, start character, end character), sorted by term index, then start;
        # the whitespace rule first, then the same-term overlap (spec 5.4); the text is split once for all groups

class MatcherCache:
    def __init__(self, max_terms: int = 50_000) -> None
    def get(self, key: Hashable, terms: int, build: Callable[[], T]) -> T
        # terms: how many terms the entry registers, summed over its groups
    def __len__(self) -> int
    def clear(self) -> None

MATCHERS = MatcherCache()
```

  A term with the same words as another term of its group is registered under its own index; both are reported. A group without terms gives no matches. `PlainMatchers` keeps, per term, which neighbouring words are separated by whitespace in the term text; whitespace at the ends of a term text drops out in the split. `MatcherCache.get` guards its table with a lock as `TermFormsCache` does (`app/checkers/term_forms.py`), calls `build` outside the lock, stores nothing when `build` raises, and after storing drops least recently used entries until the terms of all entries are at most `max_terms` or only the new entry is left.

- [ ] **Step 1: Write the failing tests** in `test_token_matching.py`:
  - `plain_words`: `"Der Handy-Vertrag  in\nBetrieb, z.B. C++"` gives the texts `Der, Handy, -, Vertrag, in, Betrieb, ",", z, ., B, ., C, +, +`, and for every word `text[start:end] == word.text`. A table: `"a\u00a0b\u202fc\td"` gives `a, b, c, d`; `"Lo\u00adgin"` and `"Lo\u200bgin"` give three words each; `"Web_App2"` one word; `"u\u0308ber"` gives `u, \u0308, ber`; `""` and `" \n"` give none.
  - `TokenMatchers`: `ORTH` distinguishes "Github" from "GitHub", `LOWER` does not; two terms with the same words are both reported; a document built on another vocabulary matches; an empty group gives `[]`; with `LOWER`, the term "login" does not match the word "handy" (this fails when the vocabulary has no lowercase rule).
  - `PlainMatchers.hits`, one group `LOWER`, as a table of term, text and expected matched texts: `in Gang setzen` in `"es in  Gang\nsetzen."` gives `["in  Gang\nsetzen"]`; in `"inGang setzen"` and in `"in Gang zu setzen"` gives none; `z.B.` in `"gilt z.B. hier"` gives `["z.B."]`, in `"gilt z. B. hier"` none; `can not` in `"You cannot go."` none; `e-mail` in `"an e - mail"` none; `Mail` in `"Die E-Mail, die E-Mails"` gives `["Mail"]`; `&` in `"Müller & Söhne, AT&T"` gives two; `sehr sehr` in `"sehr sehr sehr gut"` gives one and in `"sehr sehr sehr sehr"` two; `a-a` in `"a -a-a"` gives the one hit at characters 3 to 6 (the phrase matcher also reports characters 0 to 3, which the whitespace rule rejects; were the overlap applied first, it would keep that one and the hit would be lost); the term text `"Passwort "` in `"Neues Passwort."` gives `["Passwort"]`; a term stored with no-break spaces, `"State\u00a0of\u00a0the\u00a0Art"`, in the text `"State of the Art"` with normal spaces gives one. Two groups in one object return one list per group.
  - Review Focus 3: `hits("")`, `hits("   \n")` and `hits("?!…")` give empty lists; `"👩\u200d💻 & \x00 a"` with the terms `&` and `a` gives the spans `(4, 5)` and `(8, 9)`.
  - **Reference against the old pattern** (spec 9.3): terms are all term texts of the five western languages in `termbase.json`, those of `tests/terminology_baseline.BASELINE_DOMAINS` and those the application seeds (`app.services.seed.DEFAULT_TERMS`, preferred and forbidden); the corpus per language is every case text and standalone text of `cases.json`, `BASELINE_TEXTS`, and for every seeded term the generated text `f"x {term} y. {term}-z ({term})"`. The test first asserts that the corpus contains none of `\u0130`, `\u017f`, `\u212a`. For every term and text of the same language, `old` is the set of spans of `re.finditer(rf"\b{re.escape(term)}\b", text, re.IGNORECASE)` and `new` the spans of a one-group `LOWER` `PlainMatchers`. A term with whitespace at its start or end is skipped. For a term without whitespace that begins and ends with a word character, `new == old`; for every other term, `old <= new`. (Checked with the prototype without the seeded terms: 13,553 pairs, 8,415 of them strict, no difference.)
  - Review Focus 4: 100,000 characters (a German sentence with hits, repeated) against the German terms of `termbase.json` take under 2 s (the prototype needs about 40 ms; the bound only catches a quadratic implementation).
  - `MatcherCache`: the second `get` of a key does not call `build`; another key does; with `max_terms=10`, three entries of 4 terms each: the third drops the least recently used one, and a `get` of the first before the third makes the second the one that is dropped; an entry of 20 terms drops all others and stays; a `build` that raises leaves the cache unchanged; 8 threads asking for the same new key all get a usable object.
- [ ] **Step 2: Run them.** Expected: fail on the missing names.
- [ ] **Step 3: Implement** the names above. `TokenMatchers` builds one `PhraseMatcher` per group on its own vocabulary (Reading 2) from `Doc(vocab, words=…)`; `PlainMatchers` holds a `TokenMatchers` and builds the text's document on a new vocabulary.
- [ ] **Step 4: Run the tests of the file, then the backend gate** on SQLite.
- [ ] **Step 5: Mutation-verify** the whitespace rule, the same-term overlap, the order of the two (the `a-a` row fails), the lowercase rule of the vocabulary, the eviction, and "nothing stored when `build` raises".
- [ ] **Step 6: Commit** `feat(terminology): word split, phrase matchers and their cache`.

---

### Task 3: The western languages use the new path

**Files:**
- Create: `backend/tests/test_terminology_exact.py`
- Modify: `backend/app/checkers/terminology.py`, `backend/tests/test_terminology_golden.py`, `backend/tests/data/terminology_t2_0/README.md`

**Interfaces:**
- Consumes: `PlainMatchers`, `MATCHERS` (Task 2); the helpers of `tests/terminology_golden.py` (Task 1).
- Produces: `terminology._term_groups(entries: list[_Entry]) -> tuple[list[tuple[_Entry, ConceptTerm]], list[tuple[_Entry, ConceptTerm]], list[tuple[_Entry, ConceptTerm]]]`, the three groups of Reading 3 in registration order. Task 4 uses it. Also `terminology._matcher_key(language: Language, source: str, groups) -> tuple`, the key of Reading 5, used by the western path and, in Task 4, by Japanese and Chinese; Task 5 times it.

- [ ] **Step 1: Write the tests that already hold** in `test_terminology_exact.py`, through `TerminologyChecker` and the store, and run them on the old path. Expected: pass.
  - Review Focus 2 and Reading 4: the forbidden term "Login" in two concepts of one domain, one with the preferred term "Anmeldung" and "Login" not case-sensitive (group 1), one with the preferred term "Zugang" and "Login" case-sensitive (group 0). `TerminologyChecker.check` on "Der Login fehlt." returns two findings on the same span; the one that suggests "Anmeldung" comes first, because its entry sorts first. Assert on the raw result of `check`, not on a sorted copy.
  - Review Focus 3: the empty text, `"   \n"`, `"?!…"` and `"👩\u200d💻 & \x00 Login"` with a domain that holds only "Login"; a domain whose only term is preferred and not case-sensitive (all three groups empty); a section whose only term is a candidate. No error; the one hit lies at its span.
  - Review Focus 1, each as two checks of the same text around one edit through the store: a forbidden term renamed from "Login" to "Logon"; `case_sensitive` of a forbidden term switched on; the case-sensitive term "Github" changed from forbidden to preferred (the text "github" then gives a casing finding, and "Github" no status finding); a candidate term made active. The old path reads the terms on every check, so these pass now; they guard the cache from Step 4 on.
  - Reading 6, the term side: a case-sensitive preferred term stored as `"sign\u00a0in"` (with a no-break space) and the text "Done. Sign in again." with a normal space: no casing finding. Today the term is not matched at all; after the change it is matched, and the capital at a sentence start is accepted only when the term text is normalised too.
  - The existing rule that a check without switched-on terms requests no analysis still has its test (`test_terminology_inflections.py`); do not weaken it.
- [ ] **Step 2: Write the failing tests.**
  - In `test_terminology_golden.py`: rename `test_document_today` and `test_standalone_today` to `test_document` and `test_standalone` and compare with `recorded("findings-expected")` and each case's `finds`; the assertions on the raw findings stay as they are. Add `test_document_without_models(key)` over `MODEL_FREE` with `golden_client(tmp_path, None)`, same expectation. Add the regeneration of Reading 11 as one test of its own, `test_regenerate_expected`, skipped unless `FW_UPDATE_TERMINOLOGY_GOLDEN` is set (the suite runs in parallel workers, so a parametrised test must not write the file): it checks all nine documents and writes `findings-expected.json` once, as `json.dumps(…, ensure_ascii=False, indent=2)` plus a final newline, with the code points U+00A0, U+202F, U+00AD, U+200B and U+0308 written as lower-case `\uXXXX` escapes. Run on the finished code, it must reproduce the committed file byte for byte.
  - In `test_terminology_exact.py`, Reading 6, accepted wordings: a case-sensitive preferred term "ISO 9001" with the admitted term `"Iso\u00a09001"` (stored with a no-break space) in the same concept, and the text "Nach Iso 9001 geprüft." with a normal space: no casing finding. Today this gives one.
  - Cache: two checks of the same domain state call `PlainMatchers.__init__` once (count through a patch; clear `MATCHERS` first); two domains with the same terms share the entry; a check of a domain without terms of the language does not split the text (patch `app.checkers.token_matching.plain_words`, where the call is looked up).
  - Review Focus 5: with a cleared cache, 8 threads call `TerminologyChecker.check` on the German golden document at once, with one checker on the store of an app from `golden_client` (`client.app.state.terminology_store`), so that the termbase is loaded the same way as in the golden tests; each result, as `project([f.model_dump(mode="json") for f in findings])`, equals `recorded("findings-expected")["de"]`.
  - Term check: `find_term("Das gilt z.B. hier.", Language.DE, term, nlp=None, dictionaries_dir=None)` for the draft term "z.B." gives one hit with the text "z.B."; for the term "in Gang setzen" and the text "es in Gang\nsetzen." one hit with the literal text.
- [ ] **Step 3: Run them.** Expected: the golden tests fail for the seven documents that have cases marked `+` and pass for `ja` and `zh`; the accepted-wording test, the cache tests, the thread test and the term-check tests fail.
- [ ] **Step 4: Implement in `terminology.py`.**
  - `_term_groups` (Reading 3) and the cached lookup of a `PlainMatchers` by the key of Reading 5. A domain whose three groups are empty asks for nothing.
  - In `check`, for a language outside `CJK_LANGUAGES`: one `hits(text)` call; status findings from groups 0 and 1 in the order of Reading 4, each through `_status_finding`, and through `_article_finding` for an English term with `match_inflections` exactly as `_check_regex` does; casing findings from group 2 through `_casing_findings`.
  - Reading 6: the western paths quote `_one_space(matched)` in the message and keep `text[start:end]` in the span; `_casing_findings` compares the normalised matched text with normalised term texts and normalised accepted wordings when it is called for a western language, and exactly as today for Japanese and Chinese. `_casing_ok(text, start, matched, term_text)` keeps its signature (`tests/test_terminology.py` calls it); the normalised values are passed in at the western call site.
  - `_exact_hits` (Reading 7): the western branch takes its hits from a `PlainMatchers` with one `LOWER` group; the part of speech and base form are read as today from `doc.char_span(start, end, alignment_mode="expand")`.
  - Remove `_check_regex`, `_casing_regex` and the regex branch of `_exact_hits`. The comment above `CJK_LANGUAGES` no longer fits; reword it.
- [ ] **Step 5: Run the tests of Steps 1 and 2, `test_terminology_baseline.py`, then the backend gate** on both backends. `terminology_baseline.json` and all four golden files are unchanged (`git status`).
- [ ] **Step 6: Mutation-verify:** the group in the cache key (key by texts and case flag only: the forbidden-to-preferred test fails); the normalisation of the matched text in the casing comparison (de-068, de-069 and de-073, correctly cased terms across a no-break space or a line break, get a casing finding); the normalisation of the term text (the "sign in" test of Step 1 fails); the normalisation of the accepted wordings (the test of Step 2 fails); the normalisation of the quoted text (de-037 fails); the article rule (the document `en-switches` fails); the merge of groups 0 and 1 into the order of Reading 4 (the test of Step 1 fails).
- [ ] **Step 7: README.** In the test data's `README.md`, replace the sentence that the prototype is not part of the repository by how the expected findings are regenerated now (Reading 11), and say that the prototype in the comment on #230 no longer runs.
- [ ] **Step 8: Commit** `feat(terminology): exact and casing matching for the western languages on the phrase matcher`.

---

### Task 4: Japanese and Chinese use the shared matchers and the cache

**Files:**
- Modify: `backend/app/checkers/terminology.py`, `backend/tests/test_terminology_exact.py`

**Interfaces:**
- Consumes: `TokenMatchers`, `MATCHERS` (Task 2), `_term_groups` (Task 3).

- [ ] **Step 1: Write the tests that already hold**, and run them on the code of Task 3. Expected: pass.
  - Same-term overlap is not applied: a Japanese domain with the forbidden term "a a", checked with `nlp_registry` on the text "a a a", gives two findings (tokens `a, a, a`; verified on the old path). The same for Chinese.
  - Without a model (`nlp=None`), the Japanese golden cases with a forbidden term are found by the substring fallback as today: "サインインは使わないでください。" gives "サインイン".
- [ ] **Step 2: Write the failing tests.** Two checks of the same Japanese domain state tokenize the terms once: count the calls of the pipeline's `make_doc` whose argument is a term text (patch through a wrapper; clear `MATCHERS` first); the second check adds none. The cache key of a Japanese domain contains the model name: two checkers on the same store whose registries differ only in the model name for `ja` (the second wraps the same pipeline and reports another `model_name`) build `TokenMatchers` twice for the same text (count through a patch; clear `MATCHERS` first).
- [ ] **Step 3: Implement.** `_check_cjk` and `_casing_cjk` take their matches from one cached `TokenMatchers` built from `_term_groups` (Reading 8) and map token ranges to spans as today. `_check_substring` and `_casing_substring` are untouched. Remove what `terminology.py` no longer imports.
- [ ] **Step 4: Run** `test_terminology_golden.py` (the documents `ja` and `zh`), `test_terminology.py`, `test_terminology_baseline.py`, then the backend gate on both backends.
- [ ] **Step 5: Mutation-verify:** apply the same-term overlap to Japanese (the test of Step 1 fails); drop the model name from the key.
- [ ] **Step 6: Commit** `refactor(terminology): Japanese and Chinese on the cached matchers`.

---

### Task 5: Measurements and documentation

**Files:**
- Modify: `backend/scripts/measure_terminology_check.py`, `docs/backend-architecture.md`, `docs/terminology-roadmap.md`, this plan (section Measurements)

- [ ] **Step 1: Measure** on the finished code. Extend the table of Task 1, Step 3, by three columns: the first check (every sample calls `MATCHERS.clear()` before it), a following check, and `_matcher_key` alone. Record old against new in this plan and in the report. Expected: a following check costs the store read, building the entries and the key, plus about 1 ms for splitting and matching, so the matching itself no longer grows with the number of terms; the first check of 10,000 terms adds about 0.3 s once. The first check runs on the event loop (spec section 3), so its time is also how long other requests wait; say so next to the number. Also record the resident memory added by the entry for 10,000 terms. Record both local suite times and the time of the CI test job against the start of the branch; an increase of more than 10 % needs a reason.
- [ ] **Step 2: Documents.** Backend architecture: the tree line of `token_matching.py`; the "Matching" list (status and casing findings no longer use word-boundary regexes; the word split, the three groups, the whitespace rule, the same-term overlap, what stays different for Japanese and Chinese); the sentence that `phrase_matches` "still serves the exact and casing passes for Japanese and Chinese"; the cache (key, bound, no invalidation hook); whitespace in messages and comparisons; the known limits of spec section 10; the golden data and how it is regenerated. Roadmap: the row for #230 says what was delivered.
- [ ] **Step 3: Run the backend gate** on SQLite.
- [ ] **Step 4: Commit** `docs: exact and casing matching on the phrase matcher`.

## Execution Plan

Subagent-driven and sequential, one agent at a time. The controller dispatches, reads each report, and runs the gates itself before accepting a task. Models are the `model` values of the Agent tool. A fix round goes back to the agent that did the task; after three rounds without a clean re-check the task moves to opus.

| Step | What | Model | Why this model |
|---|---|---|---|
| Task 1 | Golden harness on today's path, old measurements | sonnet | A test harness over fixed data; the baseline test is the pattern. |
| Task 2 | Word split, matchers, cache | sonnet | Small pure units with tabulated cases and a reference test over 13,553 pairs. |
| Task 3 | Western languages on the new path | opus | Changes the path every western terminology finding takes and must lose none; touches the casing rule, the article rule and the term check at once. |
| **R1** | Review of Tasks 1 to 3 | opus | Scope: spec sections 5 to 7 and the Readings against the code; that no caller of the removed functions is left; the cache key against every way a term can change; that the western path needs no pipeline; thread safety of a shared matcher; that the golden files and the baseline are byte-identical to the start of the branch. |
| Task 4 | Japanese and Chinese on the cached matchers | sonnet | A mechanical move guarded by unchanged findings. |
| Scoped re-checks | After each fix round | sonnet | They verify named fixes on a small diff. |
| Trial | In the browser, by the controller, on a scratch stack seeded with `backend/tests/data/terminology_t2_0/seed.py`: in the documents `de` and `en`, cases marked `+` show a finding and cases marked `-` none; a multi-word term across a line break and one with a no-break space is replaced correctly by one click; a casing finding on ".Net"; the Japanese document unchanged. Whether the editor keeps tabs, no-break spaces and soft hyphens of the seeded text is noted. | controller | |
| Task 5 | Measurements and documentation | sonnet | A measuring script and a description of finished code. |
| Final review | Whole branch | opus | Also checks that nothing outside "File Structure" changed and that no dependency was added. |

Each review gets the spec, this plan, the task reports and the diff of its range, and returns findings with severity, location and a concrete fix.

Delivery is the draft pull request #239, marked ready after the final review. The logbook entry is its last commit, written before the merge, on the owner's cue.

## Rulings during execution

- **Reviews.** Tasks 1, 2 and 4 each got a task review on sonnet. The task review of Task 3 was R1 on opus over the range of Tasks 1 to 3, as the Execution Plan says. Task 5, documentation and a measuring script, got no review of its own; the final review covered it explicitly.
- **The controller fixed one finding of R1 itself** instead of resuming the implementer: three literal no-break spaces in `test_terminology_exact.py`, replaced by escapes, tests rerun.
- **The architecture atlas** (`docs/architecture-atlas/atlas-data.js`) is outside "File Structure". R1 found two passages there that described the regex path; Task 5 updated them.
- **An extra test in Task 1:** the run without models was added already there, on today's path; Reading 10 asks for it and Task 3 renamed it with the others.
- **An extra test row in Task 3.** The mutation "matched text not normalised in the casing comparison" does not fail the golden cases the plan named, because a correctly cased term is always an accepted wording. The implementer added the row "Done. Sign / in again." (line break inside the term), which does fail.
- **The regeneration test was verified on a temporary copy**, not by rewriting the committed file: it reproduces `findings-expected.json` byte for byte.
- **The full measuring script was not run**, only its new table; the older tables take more than half an hour.
- **After the final review:** Japanese and Chinese take the model name for the cache key from the analysis (`TextAnalysis.model_name`), not from the checker's own registry, and the term groups are computed once per check.

## Reviews during execution

- **R1** (opus, Tasks 1 to 3): no critical or important finding. The reviewer loaded the old checker next to the new one and compared them on 12,000 random domains: no difference for terms that begin and end with a word character, and the old hits always a subset of the new ones for the others. It confirmed the cache key against every way a term can change, that the western path needs no pipeline, and that the golden files are byte-identical. Two minor points, both done.
- **Browser trial** on a scratch stack seeded with `seed.py`: the editor keeps the seeded text exactly, including tabs, no-break spaces and soft hyphens. Terminology findings in the panel: German 81, English 58, Japanese 3, as expected. One click replaces correctly across a line break, a tab and no-break spaces, the casing of ".Net", and "z.B.".
- **Final review** (opus): no critical or important finding in the code; ready after documentation fixes. Six documentation points (a stale passage on the term check, build time and memory figures that the measurements had overtaken, in the architecture document and in spec sections 7 and 10) and five that could wait, among them the model name of the Japanese and Chinese cache key. One fix wave, confirmed by a scoped re-check: all ten fixed, nothing broken.
- **Copilot review of the implementation** (two comments, both accepted): a long term of one repeated word matched at every position and each match was compared in full, which is quadratic; the overlap test now runs first and the text's whitespace pattern is computed once (the result is the same, because the overlap test only looks at accepted hits). And `str.lower` lost hits the regex found, more than the two letters the spec named: a dotless i, a final sigma. The western matchers now compare by the regex engine's own groups of equal characters (`ignore_case`), which closes the row the spec had left open; Reading 2 is superseded in that point. Copilot's file table again does not list the larger JSON files.
- **Left open, for the owner:** the concurrency tests cannot prove that the cache lock is needed, because threads of one process do not race here and checks do not overlap today (#240); the memory figures are rough; the measuring script's older tables were not rerun.

## Measurements

Terminology checker alone, German and English, text of 5,000 characters, forbidden two-word terms without switches, median of 20 runs, milliseconds, SQLite on the development machine. The helper `fill_store` adds one preferred term per 20 forbidden ones, so each row holds about 5 % more terms than its label.

"Old" is the regex path before the branch (Task 1). On the new path, "first" clears the matcher cache before every sample, "following" is a check with a warm cache, "key" is `_term_groups` and `_matcher_key` alone, and "store read" is `list_sections` alone.

| lang | terms | old check | first | following | store read | key | memory added |
|---|---|---|---|---|---|---|---|
| de | 100 | 3.6 | 1.6 | 0.9 | 0.5 | 0.0 | not measurable |
| de | 1,000 | 45.8 | 11.7 | 5.1 | 4.4 | 0.1 | about 3 MB |
| de | 10,000 | 465.5 | 131.1 | 51.1 | 45.0 | 1.4 | about 29 MB |
| en | 100 | 3.5 | 1.6 | 1.0 | 0.5 | 0.0 | not measurable |
| en | 1,000 | 45.2 | 11.6 | 5.2 | 4.4 | 0.1 | not measurable |
| en | 10,000 | 459.4 | 121.7 | 51.8 | 45.9 | 1.5 | about 22 MB |

- A following check costs the store read plus about 0.4 to 0.5 ms at 100 terms and about 6 ms at 10,000 (building the entries, the key, splitting and matching). The matching no longer grows with the number of terms; what remains grows with the store read. A check of 10,000 terms went from 460 ms to 51 ms.
- The first check of 10,000 terms costs about 70 ms (English) to 80 ms (German) more than a following one, once per domain state (the spec expected about 0.3 s). It runs on the server's event loop (spec section 3), so this is also how long other requests wait. The old path held the loop for about 460 ms on every check of such a domain. Moving the check off the loop is issue #240.
- Memory is the growth of the resident set size (`ps`) around the first check of a cleared cache, so it includes anything else the check allocates and is rough: the plan review measured about 33 MB for the matchers of 10,000 two-word terms.
- The old column comes from the report of Task 1; the new columns were measured on the finished branch with `measure_exact_terms`, not with the full script, which takes over half an hour.

Local suite times, backend gate, zero warnings:

| | start of branch | after Task 4 | Task 5 |
|---|---|---|---|
| SQLite | 29.8 s (2,426 passed) | 26.3 s (2,508 passed) | 29.5 s (2,508 passed) |
| Postgres | 44.2 s (3,012 passed) | 36.1 s (3,116 passed) | 39.0 s (3,116 passed) |

CI on the branch: test job 2m52s and Postgres test job 2m37s, against 2m45s for the test job at the start of the branch; about 4 % more, within the 10 % limit. No local run is more than 10 % above the start of the branch.

## Self-review

- **Spec coverage.** 5.1, 5.2, 5.4: Task 2. 5.3, 5.5, section 6 and the western part of section 7: Task 3. 5.6 and the Japanese and Chinese part of section 7: Task 4. Section 8: the golden cases marked `+` (Task 3); the last row, letters whose lowercase forms differ, stays undecided and outside the reference corpus, as the spec says. 9.2: Task 1 (old path gives today's findings), Task 3 (new path gives the expected ones), the reference test of Task 2 for the baseline and the seeded termbase. 9.3: Tasks 1 to 4. 9.4: the trial. Sections 10, 11 and 13: Task 5.
- **Narrower or more specific than the spec, recorded as Readings:** the term check does not use the cache (7); the documents that need a model are not marked (10).
- **Plan review** (opus, 2026-11-29): the reviewer put the prototype into the checker and ran the whole suite (2426 passed, no existing test breaks), confirmed every expectation of the Task 2 tables, the reference comparison with the seeded terms (16,183 pairs, no difference), the run without models and the term check without a registry. Two findings that had to be fixed: a bound of 64 cache entries could hold about 2 GB (Reading 5 now bounds by terms), and the order of the whitespace rule and the same-term overlap was not stated and no test caught the wrong order (now in the interface, with a test row; spec 5.4 says it too). Seven that should be fixed, all worked in: the measurements could not tell first from following checks and expected too little time for the store read; the normalisation of term texts had no failing test; the key function had no name; the order of Reading 4 was not testable as written; regeneration from a parametrised test under parallel workers; the golden app loaded its own models; invisible characters stood literally in this plan. Five minor ones, worked in.
- **Plan review, re-check** (same reviewer): thirteen of the fourteen findings confirmed as resolved. Corrected after it: one of three new tests for Reading 6 failed under neither of its mutations and was dropped; the tests for edited terms and for a term stored with a no-break space pass on the old path and moved to the tests that already hold; the test that the model name is part of the key now goes through the checker; the thread test takes its termbase from the golden app.
- **Copilot review of the draft** (2026-11-29, two comments, both accepted): the golden files keep seven fields and are sorted, so they cannot show a finding that names the wrong term; the harness now checks `rule_id` and `advice` on the raw findings and the files gained `suggestions_base_form`. The spec said checks run in a thread pool; they run on the event loop, which the spec now states together with what a cold build means there. Copilot's file table does not list `findings-expected.json`, so it probably did not read that file.
- **Facts checked before writing:** the reference comparison with the prototype (no difference); 100,000 characters in about 40 ms; two terms with the same text are both reported; Japanese and Chinese report "a a" in "a a a" twice today; the word split on the characters of Reading 1; the suite time at the start of the branch.

# Terminology T2.0b: Protected Spans, Spacing and Capitals — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Terminology findings inside a longer approved term or an address are no longer reported, and a suggestion fits the text around it in spaces and capitals.

**Architecture:** Two new modules without knowledge of terminology: `addresses.py` (ranges of URLs, email addresses, link targets) and `surroundings.py` (capitals and spaces around a hit). `TerminologyChecker` gets one entry point for all domains of a request: it runs today's passes per domain, drops the hits that a protected range covers, fits the suggestions, and only then applies today's overlap rules. The sidebar makes an added space visible.

**Tech Stack:** Python 3.13, FastAPI, Pydantic v2, spaCy 3.8, pytest; React, TypeScript, vitest.

**Spec:** `docs/superpowers/specs/2026-12-22-terminology-t2-0b-protected-spans-design.md`. Section numbers below refer to it. Golden data: `backend/tests/data/terminology_t2_0/` (read its `README.md` first).

## Global Constraints

- **Branch:** `terminology-t2-0b-protected-spans`, which holds spec and plan. Never commit to `main`. `deploy/fly/fly.toml` has an uncommitted change of the owner: never stage, change or revert it (stage files by name, never `git add -A` or `git commit -a`).
- **No new dependency, no schema change, no change to the API, the locales or `clients/`.** Messages, severities, rule ids and the fields of a finding stay.
- **Golden data:** `termbase.json` keeps its two domains unchanged. In the existing nine documents only these cases may change: de-063, de-083, en-046, en-054, fr-031, it-026 (Task 3) and de-028, de-081, en-079 (Task 4). Any other difference: stop and report, it is a decision for the owner. `backend/tests/data/terminology_baseline.json` is not edited.
- **Other existing tests:** a test that fails because it states a behaviour the spec changes is adapted and listed in the task report with the spec section. Any other failure is a defect.
- **A finding disappears only by a rule of the spec**, and a dropped hit displaces nothing.
- **Commit trailer on every commit:** `Co-Authored-By: <model> <noreply@anthropic.com>`, naming the model that makes the commit.
- **Backend commands** run from `backend/` with `rtk proxy uv run …`, with the `cd` in the same command. A bare `python` does not exist.
- **Backend gate:** `rtk proxy uv run pytest -q` green with zero warnings, once without and once with the prefix `FW_TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54322/postgres`. Never two runs at once. Report the time; more than 2 s added by a task needs a reason.
- **Mutation-verify every new behaviour test** by hand edits: remove the rule, see the test fail, restore. State mutation and failure in the report.
- **Pipelines in tests** come from the session fixture `nlp_registry`.
- **No comments that retell the code.** The simplest correct solution.
- **Ports 5173 and 8000**, `backend/data/fabulous.db` and `backend/config.yaml` belong to the owner. Never touch them.
- **The logbook entry is the last commit of the branch**, on the owner's cue.

## Review Focus

Conditions the spec implies but does not spell out as tests. Each has its test in the task named.

1. **A writer applies a suggestion and the text is checked again:** the replaced place is not reported again. Task 4.
2. **A document of one very long line with thousands of hits** (pasted text without line breaks): the look at the neighbours stays linear, it does not walk the line once per hit. Task 3.
3. **An approved term that the user cannot see** (in another user's domain), or in a domain that is not selected, or a candidate term: it does not protect. Task 4.
4. **A term changes between two checks** (preferred to candidate, case flag, text): protection follows at once; no stale matcher from the cache. Task 4.
5. **Texts without words, with symbols only or with emoji, and an empty list of domains:** no error, and every span is where the text has it. Tasks 2 and 4.

## Readings of the spec that this plan fixes

1. **Hits are today's findings.** The passes keep building findings directly. The range of a hit is the span of the finding, or of its fallback (the finding before its span grew). This gives the same result as building findings after the filter (spec 5) with a smaller change.
2. **The casing group of the matchers becomes the approved group:** all enforced preferred and admitted terms, compared by `LOWER`, in the order of `cased` today. Its hits are the written occurrences (6.2); those of case-sensitive terms are also the casing matches. `_entry` returns an entry also for a section that has approved terms only.
3. **Suggestions are fitted before `_taken_back`**, on the finding and on its fallback, because `taken_back_across` may later choose the fallback. Capitals are decided on the hit's own range, spaces on the span of the finding they belong to.
4. **"Longer" in 6.1** means: the occurrence contains the hit and is not equal to it. For a compound hit an equal range is enough.
5. **A line** ends at `\n`. The left neighbours are on the line where the hit starts, the right ones on the line where it ends.
6. **Selection of relevant terms** (6.3) is a text search over the joined, case-folded texts of the approved terms. Measured: 1 to 5 ms for 10,000 terms and up to 50 different hits. The boundary test keeps "in" from selecting "Einrichtung".
7. **New golden documents put the label on a line of its own** (`"own_line": true`), so that the label is no neighbour and a case can begin with a link definition. The six groups of the spec's appendix become documents: `de-suggestions` and `en-suggestions` (section 8, forbidden terms only), `de-protection`, `en-protection`, `ja-protection` and `zh-protection` (sections 6 and 7, both domains).

## File Structure

| File | Change |
|---|---|
| `backend/app/checkers/addresses.py` | New. `address_spans`. |
| `backend/app/checkers/surroundings.py` | New. Capitals and spaces around a range of text. |
| `backend/app/checkers/terminology.py` | `check_domains`; protection; fitted suggestions; the approved group. |
| `backend/app/api/checks.py` | Calls `check_domains`. |
| `backend/tests/test_addresses.py`, `test_surroundings.py`, `test_terminology_protection.py` | New. |
| `backend/tests/terminology_golden.py`, `test_terminology_golden.py`, `data/terminology_t2_0/*` | New domains and documents; several domains per document. |
| `backend/scripts/measure_terminology_check.py` | A table with approved terms. |
| `frontend/src/sidebar/Sidebar.tsx`, `frontend/src/App.css`, `frontend/src/sidebar/Sidebar.spaces.test.tsx` | The visible space. |
| `docs/…` | Task 6. |

---

### Task 1: New golden cases, recorded against today's checker

**Files:**
- Modify: `backend/tests/data/terminology_t2_0/{termbase,cases,findings-today,findings-expected}.json`, `seed.py`, `README.md`; `backend/tests/terminology_golden.py`, `backend/tests/test_terminology_golden.py`

**Interfaces:**
- Produces: a document may have `"domains": [names]` instead of `"domain"`, and `"own_line": true`; `terminology_golden.domains_of(document: dict) -> list[str]`; `check(client, ids, document, text, *, reverse: bool = False)` (domain ids in reverse order); in `test_terminology_golden.py` the tuple `PENDING` of document keys that still show today's findings.

- [ ] **Step 1: Note the suite time** on both backends before any change.
- [ ] **Step 2: Termbase.** Add two domains with the concepts of the spec's appendix, one concept per arrow or approved term: "T2.0b test: forbidden terms" (domain 1) and "T2.0b test: approved terms" (domain 2).
- [ ] **Step 3: Cases.** Add the six documents of Reading 7 with every row of the appendix, `standalone: []`, ids `<key>-001` and so on. Rows of section 8 (spaces, capitals, "Müller & Söhne", "10%", "OPEN A FILE NOW", "Our R&D team.") go to the two `-suggestions` documents with domain 1 only; every other row, among them "GITHUB ACTIONS EINRICHTEN" and "Bei AT&T anrufen.", goes to the `-protection` documents with both domains, forbidden first. `finds` is the expected column, `finds_today` the today column where it differs, `differs: "suggestions"` where only the suggestion changes. The mark follows the rule of `test_data_is_consistent`.
- [ ] **Step 4: Composition.** `compose` in `seed.py` joins label and text with `"\n"` for `own_line`, otherwise with a space. `seed.py` sends all domains of a document and names the new documents "T2.0b test: <key>".
- [ ] **Step 5: Tests.** `test_data_is_consistent` states the new counts. With `PENDING = ("de-suggestions", "en-suggestions", "de-protection", "en-protection", "ja-protection", "zh-protection")`:
  - `test_document(key)` compares for a pending document only the hit texts with each case's `finds_today` (or `finds`), because Task 3 already changes suggestions in pending documents; every other document as before. The rule-id check stays limited to `EXACT_DOMAIN`.
  - `test_document_without_models` keeps its five keys.
  - `test_regenerate_expected` writes `findings-expected.json` as before, now with the new documents. Their entries in `findings-today.json` are the same findings, copied once by a throwaway script in the scratchpad. No test ever writes `findings-today.json`: it is the record from before the change. In both files the entries of the nine old documents stay byte-identical (`git diff` shows additions only).
- [ ] **Step 6: Run** `tests/test_terminology_golden.py`. Expected: all pass. A case whose today column is wrong is reported, not adapted: the column was recorded on this code.
- [ ] **Step 7: README.** The new domains and documents, the two new fields, and that "today" means "before #241" for the new documents and "before #230" for the old ones.
- [ ] **Step 8: Backend gate, commit** `test(terminology): golden cases for protected spans and fitted suggestions`.

---

### Task 2: Addresses

**Files:**
- Create: `backend/app/checkers/addresses.py`, `backend/tests/test_addresses.py`

**Interfaces:**
- Produces: `address_spans(text: str) -> list[tuple[int, int]]`, sorted, not overlapping, none empty.

- [ ] **Step 1: Write the test table** `test_address_spans(text, expected)`, where `expected` is the list of the address texts:

| Text | Addresses |
|---|---|
| `Siehe https://example.org/login/start dort.` | `https://example.org/login/start` |
| `(https://example.org/login).` | `https://example.org/login` |
| `https://de.wikipedia.org/wiki/Login_(Informatik).` | `https://de.wikipedia.org/wiki/Login_(Informatik)` |
| `https://example.org. Login` | `https://example.org` |
| `**https://example.org/a**:` | `https://example.org/a` |
| `„https://example.org“`, `` `https://example.org` ``, `<https://example.org>`, `"https://example.org"`, `\|https://example.org\|` | `https://example.org` |
| `https://example.org/ログイン` | `https://example.org/` |
| `https://a.org/x]`; `{https://a.org/x}`; `https://a.org/x。`; `https://a.org/x?…;'_~` | `https://a.org/x` |
| `ftp://x/y`; `HTTPS://EXAMPLE.ORG` | the text itself |
| `http:// und`; `https://. x` | none |
| `https://a.org/?u=https://b.org/x y` | `https://a.org/?u=https://b.org/x` |
| `a WWW.Example.org/login!` | `WWW.Example.org/login` |
| `www. da`; `xwww.example.org` | none |
| `github.com/login, x`; `github.com/`; `müller.de/login` | `github.com/login`; `github.com/`; `müller.de/login` |
| `GitHub.com/login`; `web.de`; `Login/Logout and/or usw./etc. Node.js` | none |
| `web.de und info@web.de.`; `info@müller.de` | `info@web.de`; `info@müller.de` |
| `メールlogin@example.orgへ` | `login@example.org` |
| `詳細はgithub.com/loginを参照。`; `详见www.example.org/login页面` | `github.com/login`; `www.example.org/login` |
| `a@b`; `@login` | none |
| `[Login](/login "Zum Login")` | `/login` |
| `![a](img/login.png)`; `([Login](/login))`; `[a](b(c)d) Login` | `img/login.png`; `/login`; `b(c)d` |
| `[a](</my login>)` | `/my login` |
| `[a](Login und so)`; `[a](Login`; `[a](Login\nb)`; `[a](/login "offen`; `[a](/login "offen\n)` | none |
| `[hilfe]: /login/start.md`; `[h]: /login "Der Login"`; `[h]: </my login>` | `/login/start.md`; `/login`; `</my login>` |
| `[^1]: Login`; `[^1]: Login ist nötig.`; `[Hinweis]: Login ist nötig.`; `x [h]: /login` | none |
| `[https://a.org/x](https://a.org/login)` | `https://a.org/x`, `https://a.org/login` |
| `[Mail](mailto:info@alt.example.org)` | `mailto:info@alt.example.org` |
| empty text; `🙂 https://a.org 🙂` | none; `https://a.org` |

- [ ] **Step 2: Write the cost test** `test_cost_grows_linearly(unit)` for the units `a`, `@`, `a@`, `](`, `](a `, `(`, `www.a/`, `a.`, `a.aa/`, `://`, `a://`, `[`, `[a]:`, `"(`, `](<`, `](("`, `[a]: b \n`: no bound in seconds. Compare the best of three runs at 50,000 and at 200,000 characters and assert a ratio below 10 (linear gives 4, quadratic 16).
- [ ] **Step 3: Run both.** Expected: import error.
- [ ] **Step 4: Implement.** This code passed the table and the cost test as a prototype (200,000 characters: 1 to 60 ms); type annotations and names of helpers are the implementer's:

```python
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

def _back(text, pos, limit, allowed):          # walk back while the character is allowed
    while pos > limit and allowed.match(text[pos - 1]):
        pos -= 1
    return pos

def _end(text, start, limit):                  # spec 7.3
    opened = dict.fromkeys(_OPENING.values(), 0)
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

def _in_run(text, begin, limit):
    starts = []                                # (start, the least end of a valid address)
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

def _link_targets(text):
    for pattern in (_ANGLE_TARGET, _DEFINITION):
        yield from (match.span(1) for match in pattern.finditer(text))
    if "](" not in text:
        return
    line_end = last_close = -1
    for run in _WORD_RUN.finditer(text):       # one pass per run, brackets on a stack
        if run.start() > line_end:
            line_end = text.find("\n", run.start())
            line_end = len(text) if line_end == -1 else line_end
            last_close = text.rfind(")", run.start(), line_end)
        opened = []                            # (position of "(", it follows a "]")
        for at in range(run.start(), run.end()):
            if text[at] == "(":
                opened.append((at, at > run.start() and text[at - 1] == "]"))
            elif text[at] == ")" and opened:
                begin, link = opened.pop()
                if link:
                    yield begin + 1, at
        after = run.end()                      # the target ended at whitespace: a title must follow
        while after < len(text) and text[after] in " \t":
            after += 1
        if after <= last_close and text[after] in "\"'()":
            yield from ((begin + 1, run.end()) for begin, link in opened if link)
```

  `address_spans` collects the results of `_in_run` for every match of `_RUN` and of `_link_targets`, drops empty ranges, sorts, and merges ranges that overlap (touching ranges stay separate).
- [ ] **Step 5: Run the tests.** Expected: pass. Mutations: the bracket count in `_end`, the trimming, the CJK class, `(?!\^)`, the end anchor of `_DEFINITION`, `if first >= done` (the cost test for `www.a/` must fail; run that mutation with 10,000 and 40,000 characters, since the full size takes minutes).
- [ ] **Step 6: Commit** `feat(checkers): recognise addresses in plain text`.

---

### Task 3: Suggestions fit their surroundings

**Files:**
- Create: `backend/app/checkers/surroundings.py`, `backend/tests/test_surroundings.py`
- Modify: `backend/app/checkers/terminology.py`, `backend/tests/test_terminology_golden.py`, `backend/tests/data/terminology_t2_0/{cases,findings-expected}.json`

**Interfaces:**
- Consumes: `address_spans`.
- Produces, in `surroundings.py`:

```python
class Surroundings:
    def __init__(self, text: str, addresses: Sequence[tuple[int, int]]) -> None
    def in_capitals(self, start: int, end: int, stored: str) -> bool   # spec 8.2, first table
    def spaced(self, start: int, end: int, suggestion: str) -> str     # spec 8.1
def in_capital_letters(text: str) -> str    # spec 8.2: upper case, or unchanged if a word has a fixed spelling
def equal_in_capitals(a: str, b: str) -> bool   # with ẞ and ß written as SS
```

  and in `terminology.py`: `_fitted(pairs: list[_Pair], owner: Mapping[str, tuple[_Entry, ConceptTerm]], around: Surroundings) -> list[_Pair]`, which drops the hits of 8.3 and fits the suggestions of the rest; `owner` maps a finding's `rule_id` to the matched term and its entry.

- [ ] **Step 1: Unit tests** in `test_surroundings.py`:
  - `test_in_capitals(line, hit, stored, expected)`: ("LOGIN PRÜFEN", "LOGIN", "Login", True); ("# LOGIN", …, True); ("LOGIN", …, True); ("GitHub LOGIN EINRICHTEN", …, True); ("Bitte den LOGIN prüfen.", …, False); ("Bitte\nLOGIN\nprüfen", …, True); ("DIE STRASSE ist lang.", "STRASSE", "Strasse", False); ("DIE STRASSE IST lang.", …, True); ("GROßE STRASSE", …, True); ("A LOGIN 5 B", "LOGIN", "Login", True); ("Login PRÜFEN", "Login", "Login", False); ("PC", "PC", "PC", False); ("PC PRÜFEN", "PC", "PC", True); ("Der PC läuft.", …, False); ("Mit TV, PC, USB und Radio.", …, False); ("MÜLLER & SÖHNE", "&", "&", True); ("IBM & SAP liefern", "&", "&", False); ("&", "&", "&", False); ("SIEHE LOGIN https://example.org/seite", "LOGIN", "Login", True, with that URL as an address).
  - `test_in_capital_letters`: "Anmeldung" → "ANMELDUNG"; "Visual Studio Code" → "VISUAL STUDIO CODE"; "Straße" → "STRASSE"; "an archive" → "AN ARCHIVE"; "3D-Druck" → "3D-DRUCK"; "iPhone", "GitHub Actions", "macOS", "VMs", "C++", "AT&T" unchanged.
  - `test_equal_in_capitals`: "STRASSE" with "STRAẞE" and with "STRAßE" true; "STRASSE" with "STRASE" false.
  - `test_spaced`: the four rows of 8.1; "ASP.Net" with ".NET" unchanged; "c++11" with "CPP" → "CPP "; a hit at the start and at the end of the text without error; "Müller&Söhne" with "" → "".
  - `test_neighbours_are_read_once` (Review Focus 2): for a text of one line `"& " * 20_000` the word pattern of the module runs over the text once, however many hits are asked (count the calls or the steps; no bound in seconds). The words are collected once per text with their line, and a hit finds its neighbours by bisection.
- [ ] **Step 2: Run.** Expected: import error. **Step 3: Implement** the module. "ß" is removed before every test for upper and lower case, also in the test for a fixed spelling, so that "GROßE" is a word in capitals.
- [ ] **Step 4: Golden data.** Take `de-suggestions` and `en-suggestions` out of `PENDING`. In `cases.json` change: de-063, en-046, en-054, fr-031, it-026 get `differs: "suggestions"` and the mark `+`; de-083 gets `finds: []`, `finds_today: ["STRASSE"]` and `+`. Write the expected suggestions of these cases and of the two documents into `findings-expected.json` by hand, from the appendix (de-063: " und ", because its document has no domain that approves "AT&T"; en-054: "United States ", fr-031: "ÉVÈNEMENT", it-026: "PERCHÉ"), and remove the findings that go. Run the golden test. Expected: `de`, `en`, `fr`, `it`, `de-suggestions` and `en-suggestions` fail.
- [ ] **Step 5: Wire it into `check`** for all languages except Japanese and Chinese: after the four passes and before `_taken_back`, `_fitted` runs over the status pairs, the base-form pairs and the casing findings (as pairs without fallback). For a hit in capitals: drop it if its text, with `_one_space`, equals in capitals the `in_capital_letters` form of an approved term of its entry; otherwise put the suggestions in capitals. Then `spaced`, on the finding with its span and on the fallback with its own. Equal suggestions once, in order. `suggestions_base_form` stays.
- [ ] **Step 6: Regenerate** `findings-expected.json` with the command in the README and compare with the entries written by hand in Step 4: the only further differences are "Bei AT&T anrufen." and "Bei at&t anrufen." in `de-protection`, whose suggestion is " und " until Task 4. `findings-today.json` has no diff.
- [ ] **Step 7: Checker tests** in `test_terminology_exact.py`: two admitted replacements "E-Mail" and "e-mail" for a hit in capitals give one suggestion "E-MAIL"; an English inflected hit whose span grew by the article gets "AN ARCHIVE", and when the growth is taken back its base form is in capitals too; a dropped hit of 8.3 does not displace an overlapping warning.
- [ ] **Step 8: Mutations** for each row of both tables, 8.1 left and right, 8.3. **Backend gate. Commit** `feat(terminology): suggestions fit spaces and capitals of the text`.

---

### Task 4: Protected spans

**Files:**
- Create: `backend/tests/test_terminology_protection.py`
- Modify: `backend/app/checkers/terminology.py`, `backend/app/api/checks.py`, `backend/tests/test_terminology_golden.py`, `backend/tests/data/terminology_t2_0/{cases,findings-expected}.json`

**Interfaces:**
- Consumes: `address_spans`, `Surroundings`, `_fitted`.
- Produces:

```python
class TerminologyChecker:
    def check_domains(self, text: str, language: Language, domain_ids: Sequence[int], *,
                      owner_id: int, analysis: TextAnalysis | None = None) -> list[list[Finding]]
        # one list per domain id, after the rule across domains (taken_back_across)
    def check(self, text, language, domain_id, *, owner_id, analysis=None) -> list[Finding]
        # check_domains for one domain; the parameter `fallbacks` is gone
```

  `create_check` calls `check_domains` once and keeps its loop with `drop_duplicates`. `_Entry.cased` becomes `_Entry.approved` (Reading 2).

- [ ] **Step 1: Golden data.** Empty `PENDING` and remove it. In `cases.json`: de-028 finds `["web"]`, de-081 and en-079 find `[]`, each with `finds_today` and the mark `+`. Add `test_order_of_domains(key)` for the `-protection` documents: `hits_per_case` with `reverse=True` equals `finds`. Run. Expected: these fail.
- [ ] **Step 2: Rule tests** in `test_terminology_protection.py`, on a `TerminologyStore` with the helpers of `terminology_helpers.py`, each with the hit texts of `check_domains`:
  - *Approved terms (6.1, 6.2):* a term preferred in one domain and forbidden in another is still reported; a hit that overlaps an approved term only partly ("log in" against the approved "in time" in "log in time") is still reported; an approved term in the same concept protects ("Adresse" forbidden, "E-Mail-Adresse" preferred); a section with only approved terms that are not case-sensitive protects; "at&t" gives the one casing finding for "AT&T"; "visual studio code" with "Visual Studio" and "Visual Studio Code" approved gives one finding.
  - *Who protects (Review Focus 3):* a candidate term, a term of another user's domain and a term of a domain not in `domain_ids` do not.
  - *Compounds:* "Vertragspartner" and "Vertragspartners" with the approval in another domain are not reported; "Handyvertrag" is.
  - *Inflected (6.3), `nlp_registry`:* "Two user accounts" and "Two sales reports" are not reported with "user" and "sale" forbidden; without a model the first still is; the approved term's own switch makes no difference.
  - *Only what matters is analysed:* with "Datenbank Server" and "Handbuch der Einrichtung" approved and a hit for the forbidden "in" (exact), `compute_term_forms` is not called for either and `nlp.analyze` is not called; with "user account" approved and a hit for "user" (switch off), it is called for that term only. Count with a `monkeypatch` of `app.checkers.term_forms.compute_term_forms` after emptying the cache (`TERM_FORMS._entries.clear()`). Patching `TERM_FORMS.get` counts nothing, because it is a default argument of `_base_form_hits`.
  - *Addresses (7.1):* a base-form hit, a compound hit and a casing hit inside a URL are dropped; the forbidden term "info@alt.example.org" is reported in running text and not in `[Mail](mailto:info@alt.example.org)`; a two-word hit that reaches into an address ("siehe www" forbidden, text "siehe www.example.org") is dropped.
  - *Displaces nothing:* with "B C" approved, "B" forbidden and "A B" deprecated, the text "A B C" gives the warning on "A B". Today the error on "B" displaces it.
  - *Japanese and Chinese* with the tokenizer and, for Japanese, without a model.
  - *Cache (Review Focus 4):* after a check, the approved term becomes a candidate, or its text changes: the next check reports the hit.
  - *Odd texts (Review Focus 5):* "", " \n", "&&&", "🙂 & 🙂", and `domain_ids=[]`.
- [ ] **Step 3: Run.** Expected: `check_domains` is missing.
- [ ] **Step 4: Implement.** Per domain, in one private object: the entries and terms by rule id, the four result lists, the approved terms, the written occurrences. Then over all domains:
  1. `address_spans(text)` once; written occurrences of all domains together.
  2. Drop hits by addresses (touches one and does not cover it whole) and by occurrences.
  3. Unless the language has no inflection or there is no model: needles of the hits left are `(stored text, True)` and `(matched text, True)` for status, base-form and casing hits, and `(stem, False)` for the stems of a compound hit's term (share the rule for stems with `_compound_hits`); in Japanese always `False`. `_containing(terms, needles)` gives the relevant terms. If there are any, `_base_form_hits` finds them in the analysed document, a hit counts under the guard of `_check_base_forms` for its part of speech and dictionary hits (factor it out; no case test, no accepted wordings), and the hits left are filtered by these ranges.
  4. Per domain: `_fitted` (Task 3), `_taken_back`, `_resolve_overlaps`, sort; then `taken_back_across`.

  Two functions with a fixed algorithm:

```python
def _containing(terms: list[ConceptTerm], needles: Iterable[tuple[str, bool]]) -> list[ConceptTerm]:
    """The terms whose text contains a needle and is longer; with True only as whole words."""
    folded = [term.text.casefold() for term in terms]
    joined = "\n".join(folded)
    starts = [0, *accumulate(len(text) + 1 for text in folded)]
    # for every needle (casefold, whitespace as one space, stripped, not empty): str.find in
    # `joined` until -1, the term by bisect_right(starts, at) - 1; keep it if it is longer and,
    # for a whole word, no word character touches a word character at either end

def _cover_test(ranges: Iterable[tuple[int, int]]) -> Callable[[int, int, bool], bool]:
    """covered(start, end, equal_counts): one of the ranges contains start..end; an equal one only counts if asked."""
    # sort by start, keep the running maximum of the ends; two bisections:
    # a range that starts before `start` and ends at `end` or later, or one that starts at or
    # before `start` and ends after `end`
```

- [ ] **Step 5: Run** the new tests, then the golden tests; regenerate `findings-expected.json` and read the diff: only de-028, de-081, en-079 and cases of the four `-protection` documents. `findings-today.json` has no diff.
- [ ] **Step 6: Applied suggestions** (Review Focus 1): `test_applied_suggestion_is_not_reported(key)` in the golden suite for the six new documents: for each case with a suggestion, replace the span of its first finding by its first suggestion inside the case text, check again with the same domains: no finding at all overlaps the replaced range (a casing finding for the inserted term would have another `rule_id`).
- [ ] **Step 7: Mutations:** strictly longer; the equal range for compounds; ignoring case; candidates; occurrences only from the own domain; the inflected step; the guard; the whole address; filter after instead of before `_resolve_overlaps`; the approved group in the cache key. **Backend gate. Commit** `feat(terminology): approved terms and addresses protect their text`.

---

### Task 5: The added space is visible

**Files:**
- Modify: `frontend/src/sidebar/Sidebar.tsx`, `frontend/src/App.css`
- Create: `frontend/src/sidebar/Sidebar.spaces.test.tsx`

- [ ] **Step 1: Test**, set up as in `Sidebar.baseForm.test.tsx`, for a finding with the suggestions `[" und ", " Prozent", "und"]`: the buttons' text content is "␣und␣", "␣Prozent" and "und"; the accessible name of the first is "und"; each "␣" is in an element with `aria-hidden="true"`; a click on the first calls `applySuggestion` with `" und "`.
- [ ] **Step 2: Run** `npx vitest run src/sidebar/Sidebar.spaces.test.tsx` in `frontend/`. Expected: fail.
- [ ] **Step 3: Implement** a small component in `Sidebar.tsx` for the content of a suggestion button: a leading and a trailing space each become `<span className="space-mark" aria-hidden="true">␣</span>` around the trimmed text. `.space-mark { opacity: 0.6; }`. Held-back candidates and rewrites stay as they are.
- [ ] **Step 4: Run** `npm test`, `npm run lint`, `npm run build` in `frontend/`. Expected: green. **Commit** `feat(sidebar): show the space a suggestion adds`.

---

### Task 6: Measurements and documentation

- [ ] **Step 1: Measure.** Extend the table "exact terms" of `measure_terminology_check.py` by a variant in which every second term is an approved two-word term, one of which contains a term that occurs in the text. The approved terms are admitted, because a concept takes one active preferred term per language. Report first and following check for 1,000 and 10,000 terms before and after; "before" is the changed script run in a temporary worktree of `main` (`_entry` and `_term_groups` exist there too), which is removed afterwards. Build one `TextAnalysis` per language and call `analysed()` before the timer starts, on both sides: the relevant approved term needs the analysis, which the rules checker pays for in a normal check (spec 10). Bound for this number: a following check of 10,000 terms at most 10 ms above `main` (the review's prototype: 3 to 5 ms). Report the time without a prepared analysis as a separate row, without a bound; it is about 60 ms higher. If it is exceeded, report before changing anything. Run only this table.
- [ ] **Step 2: Suite time** on both backends against Task 1.
- [ ] **Step 3: Documents.**
  - `docs/backend-architecture.md`: the file list, "The checker" (order of a check, approved terms, addresses, fitted suggestions, the approved group in the cache, `check_domains`), "Several domains", the known limits of spec section 11, the golden data.
  - `docs/frontend-architecture.md`: the space mark.
  - `docs/terminology-roadmap.md`: the row for #241 as delivered, with what stays open.
  - `docs/architecture-atlas/atlas-data.js`: only passages that are now wrong.
  - This plan: the section Measurements.
- [ ] **Step 4: Commit** `docs: protected spans and fitted suggestions`.

---

## Delivery

One pull request against `main`, closing #241, with the counts per mark and document and the measurements. Before it is marked ready: a browser trial on the scratch server (`docs/scratch-server.md`) with `seed.py`, in which the "␣" button and one click on "Müller&Söhne", "LOGIN PRÜFEN" and "10%" are tried. The logbook entry follows on the owner's cue.

## Rulings during execution

- **Address code** (Task 2): four points differ from the code in this plan, because that code broke
  spec 7. An unclosed link needs a complete title and a closing bracket, quotes and underscores
  around an email address are not part of it, a definition may end with `\r`, and `<target>` in a
  definition is the target without its brackets.
- **Compound hits** also pass through the rule for approved terms in capitals (8.3). The plan left
  them out; spec 5 speaks of all hits.
- **Spelling hits** (6.2, changed after the final review): an approved term no longer hides a
  casing hit, or a hit of a case-sensitive term, if it has the word only in another case. 6.2 ignored
  case because "the text gets the casing finding instead", which is not true for an approved term
  with the default switch. "e-mail-Adresse" would no longer have been reported.
- **8.3 compares the reported term as well**, so that an inflected or compound hit in capitals is
  not replaced by the same text ("ALL WEBSITES").
- **Forbidden host names** inside a full URL are not reported, as the appendix requires.
- **Cost above the bound** for 10,000 concepts with approved terms only (+40 ms, see Measurements):
  accepted, about 4 ms per 1,000 concepts.
- **Suite time:** the two backend suites take several seconds longer than before the branch, for
  about 240 new tests. Accepted; no single test is slow except the cost test of the addresses.

## Measurements

2026-12-23, Apple-silicon laptop, `measure_terminology_check.py --exact-only --runs 9`,
three runs per side, alternating; "before" is the same script on `main` (009d94d). The
terminology checker alone, 5,000 characters, two-word terms without switches. Median and
range of the three runs, in milliseconds. In the variant "approved" every second term is
approved and one of those is relevant for a hit.

| Terms, variant | Check | German before | German after | English before | English after |
|---|---|---|---|---|---|
| 1,000 approved | first | 8.9 (8.8–9.2) | 13.7 (13.7–13.8) | 8.8 (8.7–8.8) | 13.7 (13.6–13.7) |
| 1,000 approved | following | 5.2 (5.2–5.3) | 6.6 (6.6–6.7) | 5.2 (5.2–5.3) | 6.7 (6.6–6.8) |
| 1,000 approved, not analysed | first | 8.7 (8.7–8.8) | 72.1 (71.9–72.1) | 8.7 (8.7–8.9) | 66.3 (66.3–66.5) |
| 1,000 approved, not analysed | following | 5.2 (5.1–5.2) | 65.7 (65.1–65.8) | 5.2 (5.2–5.3) | 59.4 (59.3–59.5) |
| 10,000 approved | first | 89.8 (89.3–91.0) | 153.2 (153.2–154.3) | 89.3 (89.0–90.0) | 133.1 (132.3–133.5) |
| 10,000 approved | following | 51.9 (51.8–52.7) | 55.9 (54.6–56.9) | 51.1 (51.1–51.8) | 56.1 (55.4–56.6) |
| 10,000 approved, not analysed | first | 89.4 (88.8–89.7) | 210.1 (209.3–210.7) | 89.7 (89.4–90.0) | 185.1 (182.7–188.9) |
| 10,000 approved, not analysed | following | 52.0 (51.8–52.3) | 114.0 (114.0–114.3) | 52.1 (52.0–52.1) | 110.9 (108.2–111.1) |
| 10,000 forbidden | first | 145.8 (145.3–146.1) | 131.7 (130.7–138.8) | 127.7 (125.7–128.4) | 150.1 (148.4–151.2) |
| 10,000 forbidden | following | 50.6 (50.5–52.0) | 52.9 (52.4–53.0) | 50.9 (50.6–51.1) | 53.6 (53.2–54.9) |

- **Bound** (a following check of 10,000 terms at most 10 ms above `main`, prepared
  analysis): met, +4 ms in German and +5 ms in English.
- **Selection of relevant terms** among 10,000 approved ones, by the number of different
  reported texts: 4.2 ms for 50, 66 ms for 1,000, 303 ms for 5,000.
- **Not covered by the bound:** 10,000 concepts with one approved term each and nothing
  relevant, checked together with a domain of one forbidden term (English): 76 ms on `main`,
  115 to 117 ms after. `_entry` now builds an entry for each of these sections.
- **Long texts** (after the review fixes): 100,000 characters with about 6,900 findings,
  terminology checker without a model, median of three runs: 62 ms (German) and 70 ms
  (English) on `main`, 106 and 106 ms after. "10,000 approved, following" is unchanged by
  the fixes (about 61 ms before and after them, `main` 56 ms).

## Reviews

- **Plan review** (opus, 2026-12-22): built the plan as a prototype. All appendix rows and all rows of the unit tables come out as stated, exactly the nine named golden cases change, and no other existing test changes its expectation. Eleven findings, five of them important (a pending document that Task 3 would break, the record of today's findings at risk of being overwritten, addresses directly after Japanese or Chinese text, a call count that counted nothing, a test for Review Focus 1 that could not fail). All fixed above.
- **Re-check of the fixes** (same reviewer): all eleven addressed. Two corrections followed: the measurement in Task 6 would have counted the text analysis, and de-063 lacked its hand-written value.
- **Copilot on the pull request** (2026-12-23): eight findings, all reproduced. Seven fixed as proposed: `&` and `*` in email addresses, five cases of link targets (now one scanner that reads complete links), and same-term overlaps, which are now resolved after protection. The eighth, no-break spaces in the check after a replacement, is fixed less strictly than proposed: Chromium also changes untouched ordinary spaces next to an edit, so these are tolerated too.

## Self-review

- **Coverage:** 5 → Task 4; 6 → Task 4; 7 → Task 2 (recognition), Task 4 (rule); 8 → Task 3, the mark in Task 5; 9 → Global Constraints; 10 → Task 6; 11 → Task 6 (documentation); 12 → Tasks 1 to 5; 14 → Delivery.
- **Checked against the code on 2026-12-22:** the address code and its cost, the selection of relevant terms, the rules of section 8 over all recorded findings, and the today column of every appendix row were run as prototypes.

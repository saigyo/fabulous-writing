# Japanese and Chinese Compounds — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The per-term switch "Also match inside compounds" works for Japanese and Chinese.

**Architecture:** A new module cuts a tokenized text and the terms into small units, compares them with the existing phrase matcher and returns the tokens around each hit. The checker's compound pass calls it for the two languages; protection, overlaps and the finding are the existing German code. The term check and the editor's switch follow.

**Tech Stack:** Python 3.13, spaCy 3.8 (`ja_ginza`, `zh_core_web_sm`), pytest; React 19, TypeScript, vitest.

**Spec:** `docs/superpowers/specs/2026-12-26-terminology-t2-1-cjk-compounds-design.md`

## Global Constraints

- **Branch:** `feat/terminology-cjk-compounds`. Never commit to `main`. Stage files by name.
- **No new dependency, no schema change, no new text in the interface.**
- **A term without the switch gives the same findings as before.** The recorded data in `backend/tests/data/terminology_t2_0/` and `terminology_baseline.json` does not change.
- **German behaviour does not change.**
- **Gates:** backend, from `backend/`: `uv run pytest -q`. Frontend, from `frontend/`: `npx vitest run`, `npm run lint`, `npx tsc -b`, `npm run build` and then `npm run check:embed`. Backend and frontend gates can run at the same time.
- **Mutation-verify every new behaviour test:** remove the rule by hand, see the test fail, restore. State mutation and failure in the report.
- **No comments that retell the code.** Comments and documentation that a task makes untrue are corrected in the same task.
- **Commit trailer:** `Co-Authored-By: <model> <noreply@anthropic.com>`, naming the model that makes the commit.
- **Ports 5173 and 8000** belong to the owner.
- **The logbook entry is the last commit of the branch**, on the owner's cue.

## Review Focus

1. **A Japanese token without a finer split.** The tokenizer reports `[[], []]` for it, not `None`. Taking the first list as it is drops the token, and every term at the start of a longer word is silently missed. Task 1.
2. **Whitespace, line breaks and an empty text** with a switched-on term: no failure, and the marked place is right. Tasks 1 and 2.
3. **A server that runs for weeks:** the cached matcher must not collect the words of every checked text. Task 1.
4. **Two switched-on terms in the same word**, one case-sensitive and one not: both are reported, each with its own message. Task 2.
5. **A term made of symbols** ("C++", "（株）") with the switch on: the same findings as with the switch off. Task 2.

---

### Task 1: Terms inside compounds, on tokens

**Files:**
- Create: `backend/app/checkers/cjk_compounds.py`
- Modify: `backend/app/checkers/token_matching.py` (after `_vocab`; `PlainMatchers.hits`)
- Create: `backend/tests/data/cjk_compound_pairs.json`
- Test: `backend/tests/test_cjk_compounds.py`

**Interfaces:**
- Produces, in `token_matching.py`: `words_doc(words: Sequence[str], lower: Callable[[str], str] = str.lower) -> Any`, a `Doc` on a fresh `_vocab(lower)`. `PlainMatchers.hits` uses it with `ignore_case` instead of building its own.
- Produces, in `cjk_compounds.py`:
  - `class Unit(NamedTuple)`: `text: str`, `token: int` (index of its token in the document)
  - `units(doc: Any, language: Language) -> list[Unit]`
  - `compound_matchers(pipeline: Any, language: Language, exact: Sequence[str], folded: Sequence[str]) -> TokenMatchers`: group 0 compares `exact` by `ORTH`, group 1 compares `folded` by `LOWER`; terms are cut with `units(pipeline.make_doc(text), language)`
  - `compound_matches(matchers: TokenMatchers, doc: Any, language: Language) -> list[tuple[int, int, int, int]]`: sorted, without duplicates, each `(group, index of the term, first token, end token)`, end exclusive

- [ ] **Step 1: Write the test data.** One object per pair of the spec's appendix, 121 in all, one per line: `{"language": "ja", "term": "委員会", "word": "選挙管理委員会", "found": "compound"}`. `found` is `exact` for "found today" (7 and 14), `compound` for "found with the switch" (39 and 56) and `none` for "not found" (4 and 1). Convert the appendix with a script instead of typing it.
- [ ] **Step 2: Write the failing tests.** They use the session fixture `nlp_registry`. Helper: `marked(nlp_registry, language, term, text, *, exact=False) -> list[str]` builds the matcher for one term and returns the text of the marked token ranges.

```python
CASES = [
    (JA, "委員会", "選挙管理委員会が発表した。", ["選挙管理委員会"]),
    (JA, "管理委員会", "選挙管理委員会が発表した。", ["選挙管理委員会"]),
    (JA, "情報", "情報処理技術者試験", ["情報処理"]),
    (JA, "処理技術者", "情報処理技術者試験", ["情報処理技術者"]),
    (JA, "試験", "情報処理技術者試験", []),       # a whole token
    (JA, "京都", "東京都の人口", []),
    (ZH, "经理", "总经理和副总经理", ["总经理", "副总经理"]),
    (ZH, "中国", "发展中国家的经济", ["发展中国家"]),
    (ZH, "和服", "产品和服务", []),              # across two tokens
    (ZH, "委员会", "委员会公布了结果", []),       # a whole token
    (ZH, "人", "人人都知道", ["人人"]),          # twice in one word, marked once
    (ZH, "app", "WhatsApp很好", []),
    (ZH, "VIP", "超级VIP卡", ["VIP卡"]),
    (ZH, "app", "手机APP端", ["APP端"]),
]

def test_marked_words(nlp_registry, language, term, text, expected): ...   # parametrized
    assert marked(nlp_registry, language, term, text) == expected

def test_pairs(nlp_registry): ...
    # word placed in "この{}について説明する。" / "请查看{}的说明。"; "exact" when phrase_matches
    # (attr "LOWER") finds the term, else "compound" when compound_matches does, else "none"
    assert wrong == []

def test_units_keep_every_token(nlp_registry): ...
    # JA "A B\n\n 東京都の情報処理。" and ZH "A B\n\n 总经理和VIP卡。"
    assert "".join(u.text for u in cut) == "".join(t.text for t in doc)
    assert {u.token for u in cut} == set(range(len(doc)))

def test_exact_terms_compare_the_case(nlp_registry): ...
    assert marked(nlp_registry, ZH, "APP", "手机APP端", exact=True) == ["APP端"]
    assert marked(nlp_registry, ZH, "app", "手机APP端", exact=True) == []

def test_empty_text(nlp_registry): ...            # "" and " \n\n " in both languages
    assert marked(...) == []

def test_matching_adds_no_words_to_the_matcher(nlp_registry): ...
    before = len(matchers._vocab.strings)
    ...                                           # match a text with words the terms do not have
    assert len(matchers._vocab.strings) == before
```

- [ ] **Step 3: Run them.** `uv run pytest tests/test_cjk_compounds.py -q`. Expected: import error for `cjk_compounds`.
- [ ] **Step 4: Implement.**
  - **Japanese units:** `doc.user_data.get("sub_tokens")` is missing for a tokenizer without finer splits, and per token it is `None` or a list of lists. The units are the `surface` of the entries in the first list; when there is none or it is empty, the token's text.
  - **Chinese units:** `re.compile(r"[^\W_\u2e80-\U0003ffff]+|.", re.DOTALL)`, `findall` per token.
  - **A hit is dropped** when it begins at the first unit of a token and ends at the last unit of a token, or, for Chinese, when its first and last unit belong to different tokens.
- [ ] **Step 5: Run** the new tests and `tests/test_token_matching.py tests/test_terminology_exact.py`. Expected: all pass.
- [ ] **Step 6: Commit** `feat(terminology): find a term inside a Japanese or Chinese compound (#227)`.

---

### Task 2: The checker reports them

**Files:**
- Modify: `backend/app/checkers/terminology.py` (`CJK_LANGUAGES`, `_entry`, `_check_compounds`)
- Test: `backend/tests/test_terminology_compounds.py`
- Modify: `docs/backend-architecture.md` (file tree about line 46; "The passes and their order" about 1158; "Compound pass" about 1303; the matcher cache about 1080; known limits about 1625; the test overview about 3811), `README.md` (about line 657)

**Interfaces:**
- Consumes: `compound_matchers`, `compound_matches` (Task 1).
- Produces: `COMPOUND_LANGUAGES = CJK_LANGUAGES | {Language.DE}` in `terminology.py`, used by `_entry` for `compounded`.

- [ ] **Step 1: Write the failing tests** in `test_terminology_compounds.py`, with `nlp=nlp_registry`:

```python
def test_cjk_compound_finding(store, nlp_registry): ...
    # JA section, definition "選挙を管理する組織。": 委員会 forbidden, switched on, status_reason "曖昧。"; コミッティ preferred
    # text "A B\n\n 選挙管理委員会です。"
    assert (finding.span.text, finding.span.start) == ("選挙管理委員会", 6)
    assert finding.message == (
        "'選挙管理委員会' contains '委員会'. Use 'コミッティ' instead. 曖昧。 選挙を管理する組織。"
    )
    assert finding.suggestions == []

# (language, switched-on term, text, expected spans)
    (JA, "管理", "管理者が管理する。", ["管理者", "管理"])     # compound and exact hit
    (ZH, "经理", "请联系总经理。", ["总经理"])

def test_cjk_switch_off_finds_no_compound: ...              # 经理 without the switch, "总经理" → []
def test_cjk_term_with_a_hyphen_takes_no_part: ...          # メール-管理, "電子メール-管理者" → []

# protection, two domains and one domain
def test_an_approved_word_protects_its_cjk_compound: ...
    # 数据 switched on, 数据库 preferred, "数据库和数据表" → ["数据表"]
    # 処理技術者 switched on, 情報処理技術者試験 preferred in another domain → []

def test_an_approved_word_that_is_cut_differently_alone: ...
    # one domain: 数据 switched on, 数据包 preferred, "请查看数据包的说明。" → []
    # only the _is_accepted filter does this: 数据包 alone is cut into 数据 + 包

def test_an_error_inside_wins_over_a_warning_for_the_whole_word: ...
    # 情報 forbidden and switched on, 情報処理 deprecated, "情報処理"
    assert [(f.severity, f.message) for f in found] == [(Severity.ERROR, "'情報処理' contains '情報'.")]

def test_the_whole_word_wins_at_equal_severity: ...
    # as above, 情報処理 forbidden → one finding, "'情報処理' is forbidden."

def test_two_terms_in_one_word: ...
    # ZH, VIP (case_sensitive) and 卡, both switched on, "超级VIP卡"
    assert sorted(f.message for f in found) == ["'VIP卡' contains 'VIP'.", "'VIP卡' contains '卡'."]
    # "超级vip卡": only "'vip卡' contains '卡'."

def test_cjk_symbol_terms: ...
    # "C++" and "（株）" in JA and ZH: the same spans with the switch on and off, for "C++と（株）と C++。"
    # ZH, switched on: "C++" in "打开C语言教程" and "（株）" in "株洲市" → []

def test_cjk_without_a_model: ...
    # NlpRegistry({}): 经理 in "总经理" gives span "经理", "'经理' is forbidden.", with the switch on and off

def test_cjk_empty_text: ...                                # "" and "\n" → []

def test_cjk_compound_pass_requests_no_analysis: ...        # like test_compound_pass_requests_no_analysis, for JA and ZH

def test_no_compound_matcher_without_a_switched_on_term(monkeypatch): ...
    # app.checkers.terminology.compound_matchers replaced by a function that raises; a term without the switch

def test_the_compound_matcher_is_built_once(monkeypatch): ...
    # MATCHERS.clear(), then two checks of different texts in one domain; compound_matchers was called once
```

  The class `CountingRegistry` in this file has no `model_name`; add it, as in `test_terminology_inflections.py`. If a case is already covered by a parametrized German test, extend that test instead.
- [ ] **Step 2: Run them.** Expected: the tests that expect a compound finding fail with no finding or only the exact one; the ones that expect none already pass and are proven by mutation in step 4.
- [ ] **Step 3: Implement** in `_check_compounds`: for a language in `CJK_LANGUAGES`, a method of its own that
  - returns `[]` when `analysis.pipeline()` is `None`;
  - splits the owners by `term.case_sensitive` into the groups `exact` and `folded`;
  - takes the matcher from `MATCHERS` with `_matcher_key(language, f"{analysis.model_name()} compounds", groups)` and `len(owners)` as its size;
  - matches on `analysis.tokens()` and builds `_compound_finding` with the text and character offsets of `doc[start:end]`, leaving out texts for which `_is_accepted` is true.
- [ ] **Step 4: Run** `uv run pytest tests/test_terminology*.py -q`, then the mutations.
- [ ] **Step 5: Documentation.** Backend architecture: the new module in the tree; the compound pass runs for `de`, `ja` and `zh`; a paragraph for the two languages with the units, the three conditions, the case rule and the cache key; the known limits of spec section 7, including that an approved word which the tokenizer cuts differently on its own protects only within its own domain. README: two sentences on the switch for Japanese and Chinese.
- [ ] **Step 6: Commit** `feat(terminology): report Japanese and Chinese compounds (#227)`.

---

### Task 3: The term check and the switch in the editor

**Files:**
- Modify: `backend/app/checkers/terminology.py` (`find_term`), `backend/app/checkers/term_check.py` (`check_term`)
- Modify: `frontend/src/terminology/termCheck.ts` (`showsCompounds`)
- Test: `backend/tests/test_term_check.py`, `frontend/src/terminology/termCheck.test.ts`, `frontend/src/terminology/ConceptEntry.test.tsx` (about line 1110)
- Modify: `docs/backend-architecture.md` ("The term check", about lines 1473 and 1495), `docs/frontend-architecture.md` (about line 872)

**Interfaces:**
- Consumes: `compound_matchers`, `compound_matches` (Task 1).
- Produces: `TermCheckResult.compounds == "supported"` for `ja` and `zh`, with or without a model. Its allowed values do not change.

- [ ] **Step 1: Write the failing backend tests.**

```python
# (language, term, context, matched, part_of_speech, base_form)
    (JA, "委員会", "選挙管理委員会が発表した。", "選挙管理委員会", NOUN, "選挙管理委員会")
    (JA, "委員会", "選挙管理委員会と委員会", "委員会", NOUN, "委員会")   # the exact hit comes first
    (JA, "管理", "在庫管理する。", "在庫管理", None, "在庫管理")       # tagged as a verb
    (ZH, "经理", "请联系总经理。", "总经理", None, "")

def test_cjk_example_without_the_term: ...     # found is False:
    # JA 京都, "東京都の人口"; JA メール-管理, "電子メール-管理者"; ZH 经理, "没有。" with NlpRegistry({})
def test_cjk_compounds_are_supported: ...      # JA and ZH, with nlp_registry and with NlpRegistry({})
```

  `test_chinese` expects `("unsupported", "unsupported")` today; it becomes `("unsupported", "supported")`.
- [ ] **Step 2: Write the failing frontend tests.** In `termCheck.test.ts`, `showsCompounds` is true for `de`, `ja` and `zh` and false for `en`, `fr`, `es` and `it`; the test's title names the three. In `ConceptEntry.test.tsx`, the Chinese section has the compound checkbox and still no inflection checkbox.
- [ ] **Step 3: Run both.** Expected: failures only in the new and changed assertions.
- [ ] **Step 4: Implement.**
  - **`find_term`:** after the exact and base-form hits, as for German: only when there are none, a pipeline exists and the term is a single word (`_is_single_word`). The term always goes into the `folded` group: `find_term` does not apply the case rule. Each range becomes a `_span_hit`. For Japanese, a part of speech of `NOUN` or `PROPER_NOUN` is reported as `NOUN` and any other as `None`, because the tag describes the whole compound and not the term; otherwise the editor would say that such uses are not matched.
  - **`check_term`:** `supported` for `CJK_LANGUAGES`.
  - **`showsCompounds`:** the three languages.
- [ ] **Step 5: Run** all gates, backend and frontend.
- [ ] **Step 6: Documentation.** The `compounds` row and the paragraph on the example sentence in the backend document; the sentence on which languages show the switch in the frontend document. Search both documents and the README for "German only" and correct what is no longer true. Roadmap (`docs/terminology-roadmap.md`): the row of #227 begins with "Delivered:", like those of #230 and #241, and result T2 in the milestone table names Japanese and Chinese compounds as well.
- [ ] **Step 7: Commit** `feat(terminology): offer the compound switch for Japanese and Chinese (#227)`.

---

## After the tasks

1. Whole-branch review against spec and plan.
2. Browser trial on a scratch server (`docs/scratch-server.md`), never on ports 5173 or 8000: the switch in a Japanese and a Chinese section, the note for an example sentence, a compound finding in the sidebar for each language, and an approved word that removes it (数据 with 数据库, which is one token alone and in a sentence).
3. Pull request with `Closes #227`, then the logbook entry on the owner's cue.

# Maximum Lengths for the Texts of a Concept — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No text of a concept can be saved that is longer than its limit, and the editor says which text is too long.

**Architecture:** The limits are constants in the terminology model. The store's `_validate` refuses longer texts in a save; the request models limit the change comment. The editor has its own copy of the limits in `conceptDraft.ts` and reports a text that is too long as a problem of its section, next to the existing problems.

**Tech Stack:** Python 3.13, FastAPI, Pydantic, pytest; React 19, TypeScript, vitest with happy-dom, Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-23-terminology-length-limits-design.md`

## Global Constraints

- **Branch:** `feat/terminology-length-limits`. Never commit to `main`. Stage files by name.
- **Limits:** term text 200, example sentence (`context`) 1,000, definition, source, status reason and change comment 2,000 each. Counted in Unicode code points on the text as stored, untrimmed.
- **No limit on `TermInput` or `SectionInput`:** the migration builds them from old rows, and an error there stops the server from starting.
- **No new dependency, no schema change.** `term_forms.py` keeps its two length checks.
- **Gates:** backend, from `backend/`: `uv run pytest -q`. Frontend, from `frontend/`: `npx vitest run`, `npm run lint` and `npx tsc -b`, which can run at the same time.
- **Mutation-verify every new behaviour test:** remove the rule by hand, see the test fail, restore. State mutation and failure in the report.
- **Existing tests stay unchanged** except the two that Task 1 names.
- **No comments that retell the code.** Comments that a task makes untrue are corrected in the same task.
- **Commit trailer:** `Co-Authored-By: <model> <noreply@anthropic.com>`, naming the model that makes the commit.
- **Ports 5173 and 8000** belong to the owner.
- **The logbook entry is the last commit of the branch**, on the owner's cue.

## Review Focus

1. **A language whose stored definition is too long is removed:** the editor sends the old definition with an empty term list; the removal must work. Task 1.
2. **A text of exactly 200 emoji or rare characters:** JavaScript counts 400; it must be accepted in the editor and by the server. Tasks 1 and 2.
3. **The writer changes only the status of a stored term that is too long:** the save is blocked and the section says what to shorten. Task 2.
4. **A stored term in German is too long and the writer uses "Save all" after an edit in English:** it is saved. Tasks 1 and 2.
5. **Several terms of a section are too long:** one line, not one per term. Task 2.

---

### Task 1: The server refuses texts that are too long

**Files:**
- Modify: `backend/app/services/terminology/model.py`, `backend/app/services/terminology/__init__.py`, `backend/app/services/terminology/store.py:59-101` (`_validate`)
- Modify: `backend/app/checkers/term_forms.py:19-20`, `backend/app/checkers/term_check.py:7-15` (import the constants from `app.services.terminology`)
- Modify: `backend/app/api/terminology.py` (`ConceptCreate`, `ConceptSave`, `SectionSave`, `MergeRequest`)
- Test: `backend/tests/terminology_helpers.py`, `test_terminology_store.py`, `test_concept_api.py`, `test_terminology_transfer_api.py`, `test_terminology_transfer.py`, `test_terminology_migration.py`, `test_terminology_inflections.py`
- Modify: `docs/backend-architecture.md` ("What the store enforces", about line 502; the list of 409 codes, about line 810; "Length limits", about line 1277)

**Interfaces:**
- Produces, exported from `app.services.terminology`: `MAX_TERM_TEXT = 200`, `MAX_TERM_CONTEXT = 1000`, `MAX_FREE_TEXT = 2000`.
- Produces: rule code `text_too_long` (409 with `code` and `message`).
- Produces, for tests, in `terminology_helpers.py`: `overwrite(db, table: str, row_id: int, **fields: str) -> None`, an `UPDATE` of one row past the store, for texts from before the limits.

- [ ] **Step 1: Write the failing store tests** in `test_terminology_store.py`. `LIMITS` is a parameter list of (field, limit, subject): `text` 200 "A term", `context` 1000 "An example sentence", `source` 2000 "A source", `status_reason` 2000 "A status reason", `definition` 2000 "A definition". A small helper builds the section with one term and puts the text into the named field.
  - `test_a_text_at_its_limit_is_saved(store, field, limit)`: once with `"x" * limit` and once with `"😀" * limit`; `create_concept` returns a concept that holds the text unchanged.
  - `test_a_text_over_its_limit_is_refused(store, db, field, limit)`: `"x" * (limit + 1)`; `exc.value.rule == "text_too_long"`, `str(exc.value) == f"{subject} can have at most {limit} characters."`, `concept_count(db) == 0`.
  - `test_saving_a_section_checks_the_lengths(store, c, field, limit)`: the same through `save_section`; the stored concept is unchanged.
  - `test_spaces_at_the_ends_count(store)`: a term of 199 `x` with one space on each side is refused.
- [ ] **Step 2: Write the tests for texts from before the limits**, with `overwrite`. After it, read the concept again with `store.get_concept(c.id, owner_id=1)`: the helpers `part` and `removal` build the save from the object they are given, and the old object still has the short text.
  - `test_a_stored_long_term_blocks_only_its_own_language(store, db, c, clock)`: with `add_de`, the German term overwritten to 201 characters: saving the English section works, and so does `save_concept` with only `domain_ids` and `revision`; saving the German one with only a changed status is refused with `text_too_long`; saving it with the text shortened to 200 works.
  - `test_a_language_with_a_long_stored_definition_can_be_removed(store, db, c, clock)`: the German definition overwritten to 2,001 characters; `save_section` with `removal(concept, Language.DE)`, which still carries that definition, removes the section.
  - `test_a_concept_with_a_long_stored_term_can_be_deleted(store, db, c)`.
  - In `test_terminology_transfer.py`: `test_a_long_stored_term_can_be_moved_and_merged(store, db)`: the term keeps its 201 characters after a `move` and after a `merge`.
  - In `test_terminology_migration.py`: `test_a_long_old_row_is_carried_over(db)`: an `Old` row with a preferred wording of 201 characters and a definition of 2,001; both arrive unchanged.
- [ ] **Step 3: Write the failing API tests:**
  - In `test_concept_api.py`, add `("text_too_long", _text_too_long)` to the parameters of `test_rule_violations_are_409_with_their_code`; the attempt saves a term of 201 characters.
  - Same file, `test_text_lengths_through_the_api(client, field, limit)` over the same five fields, with `_save_language` and `_en_body`: `limit + 1` characters answer 409 with `text_too_long`, then `limit` characters answer 200 and come back unchanged.
  - Same file, `test_comment_has_a_maximum_length(client, write)`, parametrized like `test_comment_reaches_the_change_log`: 2,000 characters are accepted and stored, 2,001 answer 422.
  - In `test_terminology_transfer_api.py`, `test_comment_of_a_merge_or_move_has_a_maximum_length(client, kind)`: 2,001 characters answer 422 and both concepts are unchanged.
- [ ] **Step 4: Run** `uv run pytest -q tests/test_terminology_store.py tests/test_concept_api.py tests/test_terminology_transfer_api.py tests/test_terminology_transfer.py tests/test_terminology_migration.py`. Expected: the tests that expect a refusal or a 422 fail. The others pass now and guard against limits in the wrong place. Their mutations, after Step 5:
  - text at its limit: `>=` instead of `>`
  - migration: a limit on `TermInput.text`, then one on `SectionInput.definition`
  - removed language: check the definition of a section without terms too
  - delete, move and merge: call the length check on the loaded concept in that path
- [ ] **Step 5: Implement.** In `_validate`, after the check of the term ids and before `duplicate_text`: for each given section **that has terms**, its definition and the four texts of each term. Messages: `A term can have at most 200 characters.`, and with the same ending and the field's limit `An example sentence …`, `A source …`, `A status reason …`, `A definition …`. The four request models get `comment: str = Field(default="", max_length=MAX_FREE_TEXT)`; `MoveRequest` inherits it.
- [ ] **Step 6: Adapt the two tests that save longer texts** in `test_terminology_inflections.py`: `test_long_example_is_not_analysed` and `test_long_term_text_is_not_analysed_alone` create the term with a short text and then set the long one with `overwrite`. Their assertions stay.
- [ ] **Step 7: Run the backend gate.** Expected: all pass.
- [ ] **Step 8: Correct the architecture document:** a bullet for `text_too_long` with the limits, that it applies to every text of a saved section, and that stored longer texts, moves, merges and the migration are not checked; the code in the list of 409 codes; the 422 for a comment. In "Length limits": only texts from before the limits can be longer now, and the constants live in the model.
- [ ] **Step 9: Commit** `feat(terminology): maximum lengths for the texts of a concept (#249)`

### Task 2: The editor shows which text is too long

**Files:**
- Modify: `frontend/src/terminology/conceptDraft.ts`, `LanguageSectionEditor.tsx` (`problemText`), `useTermCheck.ts`, `ConceptEntry.tsx` (the comment input)
- Modify: `frontend/src/i18n/messages.ts` and `en.ts`, `de.ts`, `fr.ts`, `es.ts`, `it.ts`, `ja.ts`, `zh.ts`
- Test: `frontend/src/terminology/conceptDraft.test.ts`, `useTermCheck.test.tsx`, `ConceptEntry.test.tsx`
- Modify: `docs/frontend-architecture.md` (about lines 842, 866-880 and 920-936), `docs/backend-architecture.md` ("Length limits": the sentences about the editor's term check answering 422)

**Interfaces:**
- Produces, from `conceptDraft.ts`: `TEXT_LIMITS = { text: 200, context: 1000, source: 2000, status_reason: 2000, definition: 2000 } as const`, `COMMENT_LIMIT = 2000`, `isTooLong(text: string, limit: number): boolean` (code points).
- Produces: `SectionProblem` gains `'text_too_long' | 'context_too_long' | 'source_too_long' | 'status_reason_too_long' | 'definition_too_long'`.
- Produces: message `problemTooLong: (field: string, limit: number) => string`.

- [ ] **Step 1: Add the message** below `problemNoTerms`:

| | `problemTooLong` |
|---|---|
| en | `${field}: at most ${limit} characters.` |
| de | `${field}: höchstens ${limit} Zeichen.` |
| fr | `${field} : ${limit} caractères au maximum.` |
| es | `${field}: ${limit} caracteres como máximo.` |
| it | `${field}: al massimo ${limit} caratteri.` |
| ja | `${field}: 最大 ${limit} 文字です。` |
| zh | `${field}:最多 ${limit} 个字符。` |

- [ ] **Step 2: Write the failing tests** in `conceptDraft.test.ts`:
  - `reports a text over its limit and accepts one at it`, `it.each` over the five fields: `'x'.repeat(limit)` gives `[]`, one more gives `[`${field}_too_long`]`.
  - `counts characters, not UTF-16 units`: a term `'😀'.repeat(200)` gives `[]`, 201 gives `['text_too_long']`.
  - `reports a field once for several terms`: two different terms of 201 characters give `['text_too_long']`.
  - `reports nothing for a removed section`.
- [ ] **Step 3: Write the failing tests** in `useTermCheck.test.tsx`:
  - `makes no call while the term or its example sentence is too long`, `it.each` with a text of 201 and a context of 1,001 characters: no call after 1,000 ms.
  - `drops the last answer when the term becomes too long`: after an answer, rerender with 201 characters; `result` is `null`.
- [ ] **Step 4: Write the failing tests** in `ConceptEntry.test.tsx`. Long texts go in with `fireEvent.change`, not `user.type`.
  - `disables both save buttons and names the field for a text that is too long`, `it.each` over the five fields with their labels (`termLabel`, `contextLabel`, `sourceLabel`, `reasonLabel`, `definitionLabel`; context and source after opening the term's details): `en.problemTooLong(label, limit)` is shown in the German section, and "Save Deutsch" and "Save all" are disabled. The field still holds the whole text.
  - `asks for a shorter text once a stored one is touched`: the concept has a German term of 201 characters; no line is shown at first; after a change of its usage status the line is shown and saving is blocked.
  - `saves another language while a stored text is too long`: the same concept, an edit in English, "Save all"; the one request contains only the section `en`.
  - `limits the reason for a change`: `reason().maxLength` is `2000`.
- [ ] **Step 5: Run** `npx vitest run src/terminology`. Expected: the new tests fail except `reports nothing for a removed section` and `saves another language while a stored text is too long`, which guard against a check in the wrong place. Their mutations, after Step 6: drop the early return for `section.removed` in `sectionProblems`; drop the `unsavedParts` condition from `blocked` in `ConceptEntry.tsx`.
- [ ] **Step 6: Implement.** `sectionProblems` adds the new problems after the existing ones, in the order `text`, `context`, `source`, `status_reason`, `definition`. `useTermCheck` is active only while neither the untrimmed text nor the context is too long. The comment input gets `maxLength={COMMENT_LIMIT}`; the other fields get no `maxLength`, so that a pasted text is not cut off. `maxLength` counts UTF-16 units, so the comment can stop before the server's limit, never after it; the frontend document says so.
- [ ] **Step 7: Run the frontend gate** and `npm run build && npm run check:embed`. Expected: all pass.
- [ ] **Step 8: Correct the architecture documents:** the new problems and where the limits live; when the term check is not called; `text_too_long` in "Refused saves" (generic text, because the editor blocks such a save first); and in the backend document that the editor no longer sends a term check it knows will be refused.
- [ ] **Step 9: Commit** `feat(terminology): the editor names a text that is too long (#249)`

---

## After the tasks

The decision for the import is already recorded on #208, and the remaining gaps are issue #255. The PR closes #249.

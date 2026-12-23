# Terminology View Under Late or Failed Answers — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In the terminology view every failure stays visible until it is dealt with, and an open entry survives the loss of its domain from the list.

**Architecture:** `useCrudError` counts reported failures so that a success clears only what was there when its action started. A new module `terminology/refreshDomains.ts` holds the one ordered domain fetch, used by the header and the view. The view keeps a load error for the concept list and the domain an entry was opened in.

**Tech Stack:** React 19, TypeScript, zustand, vitest with happy-dom, Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-23-terminology-late-answers-design.md`

## Global Constraints

- **Branch:** `fix/terminology-late-answers-218`. Never commit to `main`. Stage files by name.
- **No new dependency, no backend change, no retry button.**
- **Commands** run from `frontend/`. Gate for each task: `npx vitest run`, `npm run lint` and `npx tsc -b` without errors. Task 2 also: `npm run build && npm run check:embed`.
- **Mutation-verify every new behaviour test:** remove the rule by hand, see the test fail, restore. State mutation and failure in the report.
- **Existing tests stay unchanged.** One that fails is a defect or a question for the owner, except where a task names it.
- **No comments that retell the code.** Comments that a task makes untrue are corrected in the same task.
- **Interface text** is informal (du/tu/tú) and exactly as given here; `i18n/register.test.ts` checks the register.
- **Commit trailer:** `Co-Authored-By: <model> <noreply@anthropic.com>`, naming the model that makes the commit.
- **Ports 5173 and 8000** belong to the owner.
- **The logbook entry is the last commit of the branch**, on the owner's cue.

## Review Focus

1. **The interface language is switched while an entry has unsaved changes:** the entry stays open with its text. Task 3.
2. **Every domain disappears while an entry is open, and one comes back later:** the entry stays; after leaving, the returning domain is selected. Task 4.
3. **A shared domain disappears while a reader without admin rights has an entry open:** the entry stays read-only. Task 4.
4. **A save succeeds in an entry whose domain is gone** (concept also in another domain): the entry stays open and says it was saved. Task 4.
5. **The writer opens an entry while the deletion of its domain is under way:** the view ends on the next domain, not on a held entry. Task 4.

---

### Task 1: A success clears only what was there when it started

**Files:**
- Modify: `frontend/src/hooks/useCrudError.ts`
- Create: `frontend/src/hooks/useCrudError.test.tsx`
- Modify: `docs/frontend-architecture.md` ("Shared CRUD-error handling", about line 810)

**Interfaces:**
- Produces: `run(action: () => Promise<void>, formatFailure?: (message: string) => string): Promise<void>`; `formatFailure` defaults to the hook's `format`. `error`, `fail`, `clear` keep their signatures. `run`, `fail` and `clear` stay stable between renders as today.

- [ ] **Step 1: Write the failing tests** with `renderHook`, `format = (e) => \`failed: ${e}\`` defined outside the callback, and promises resolved by hand:

| Test | Order | `error` at the end |
|---|---|---|
| keeps a failure when an action started earlier succeeds later | start A, start B, B rejects `'b'`, A resolves | `'failed: b'` |
| keeps a failure when an action started later succeeds | start A, start B, A rejects `'a'`, B resolves | `'failed: a'` |
| clears a failure when a retry succeeds | A rejects `'a'`; then start B, B resolves | `null` |
| keeps a message set by `fail` while an action was under way | start A, `fail('load')`, A resolves | `'load'` |
| formats a failure with the formatter given to `run` | `run(rejects 'x', (e) => \`load: ${e}\`)` | `'load: x'` |

- [ ] **Step 2: Run** `npx vitest run src/hooks/useCrudError.test.tsx`. Expected: tests 1, 2, 4 and 5 fail, test 3 passes.
- [ ] **Step 3: Implement.** A `useRef` counter is raised by every reported failure (in `run`'s catch and in `fail`). `run` reads it before calling the action and on success clears only if it is unchanged. Correct the doc comment of the hook.
- [ ] **Step 4: Run the gate.** Expected: all pass.
- [ ] **Step 5: Correct the architecture document:** the rule for clearing, the optional formatter, and the sentence about `RulesView` (a load error that was there before a save is cleared by its success; one that arrives during the save is not).
- [ ] **Step 6: Commit** `fix(frontend): a success no longer clears another action's error message`

### Task 2: One ordered domain fetch

**Files:**
- Create: `frontend/src/terminology/refreshDomains.ts`, `frontend/src/terminology/refreshDomains.test.ts`
- Modify: `frontend/src/header/useHeaderData.ts:21-54`, `frontend/src/terminology/TerminologyView.tsx:74-94`
- Modify: `frontend/src/i18n/messages.ts` and `en.ts`, `de.ts`, `fr.ts`, `es.ts`, `it.ts`, `ja.ts`, `zh.ts`
- Test: `frontend/src/App.domains-guard.test.tsx`, `frontend/src/terminology/TerminologyView.ownership.test.tsx`
- Modify: `docs/frontend-architecture.md` (about lines 84-103, 1118-1130, 1783-1790)

**Interfaces:**
- Consumes: `run(action, formatFailure)` from Task 1.
- Produces: `export function refreshDomains(): Promise<void>`; message `couldNotLoadDomains: (error: string) => string`.

- [ ] **Step 1: Add the message** next to `changeFailed`, with the punctuation of `couldNotLoadRules` in the same file:

| | `couldNotLoadDomains` |
|---|---|
| en | `Could not load domains: ${error}` |
| de | `Domänen konnten nicht geladen werden: ${error}` |
| fr | `Impossible de charger les domaines : ${error}` |
| es | `No se pudieron cargar los dominios: ${error}` |
| it | `Impossibile caricare i domini: ${error}` |
| ja | `ドメインを読み込めませんでした: ${error}` |
| zh | `无法加载领域:${error}` |

- [ ] **Step 2: Write the failing unit tests** in `refreshDomains.test.ts` (`vi.mock('../api/client')` for `getDomains`, answers resolved by hand, two domains `A` and `B`):
  - `applies only the answer to the latest request`: request 1, request 2; 2 answers `[B]`, then 1 answers `[A]`; the store holds `[B]`.
  - `settles an older request with the latest one`: 1 answers first; its promise is still pending until 2 answers; then it resolves and the store holds 2's list.
  - `does not report the failure of an older request`: 1 rejects, 2 answers `[B]`; both promises resolve.
  - `rejects and leaves the list alone when the latest request fails`: store `[A]`, the request rejects `'offline'`; the promise rejects with `'offline'`, the store holds `[A]`.
  - `drops an answer and a failure from an earlier session`: raise the session generation with `logout()` between request and answer; the promise resolves in both cases and the store is not written. Mock `../documents/documents` and `postLogout` as `TerminologyView.ownership.test.tsx` does.
- [ ] **Step 3: Write the failing view and header tests:**
  - In `App.domains-guard.test.tsx`, `keeps the domains when the refetch after a same-user re-login fails`: the first fetch answers `[{ id: 3, name: 'Fresh', … }]`, the second rejects; after `login()` as the same user and the rejection, the store still holds `Fresh`. Drain with a `setTimeout(0)` before asserting, as the neighbouring tests do.
  - In the block `TerminologyView domain actions and late answers`, `says that the domains could not be loaded`: `getDomains` rejects `new Error('offline')`; expect the text `en.couldNotLoadDomains('offline')`.
  - Same block, `keeps a failure message when the interface language changes`: a rename rejects `new Error('nope')`, then `act(() => useStore.setState({ uiLocale: 'de' }))` and a `tick()`; `en.changeFailed('nope')` is still shown and `getDomains` was not called again. This one passes before the change and guards Step 6: verify it with `m` in the dependencies.
  - Same block, `clears the message about the domains once a rename has refreshed them`: `getDomains` rejects `new Error('offline')` and the text is shown; then `getDomains` answers and a rename succeeds; the text is gone.
- [ ] **Step 4: Run the three files.** Expected: the new tests fail (missing module, emptied list, missing message) except `keeps a failure message when the interface language changes`; the existing ones pass.
- [ ] **Step 5: Implement `refreshDomains`.** Move the view's function into the module: request number and latest promise become module variables. In both the success and the failure branch, first return if `sessionGeneration()` has changed, then return the latest promise if the request is not the latest; only then write the store or rethrow.
- [ ] **Step 6: Use it.** The header calls `refreshDomains().catch(() => {})`. The view's effect calls `void run(refreshDomains, (e) => currentMessages().couldNotLoadDomains(e))` with `[run, authGeneration]` as dependencies. So that `run` stays the same when the interface language changes, the view passes `useCrudError` a function defined at module level, `(e) => currentMessages().changeFailed(e)` (`currentMessages` from `../i18n`). A switch of the language must not fetch the domains: its success would clear an unrelated message. The view's own function and its two refs go away. The comments in `useHeaderData.ts` about the guard stay true or are corrected.
- [ ] **Step 7: Run the gate and the embed check.** Expected: all pass.
- [ ] **Step 8: Correct the architecture document:** the module in the file tree, and the two passages that describe two separate fetches with different error handling, including "two `getDomains` call sites" (about line 1137): there is one now.
- [ ] **Step 9: Commit** `fix(terminology): header and view share one ordered domain fetch`

### Task 3: A failed concept list load says so

**Files:**
- Modify: `frontend/src/terminology/TerminologyView.tsx` (`loadConcepts` and the effect on `activeDomainId`), `frontend/src/terminology/ConceptList.tsx`
- Modify: the eight files under `frontend/src/i18n/` named in Task 2
- Test: `frontend/src/terminology/TerminologyView.ownership.test.tsx`

**Interfaces:**
- Produces: `ConceptList` prop `loadError?: string | null`, an already formatted message; message `couldNotLoadConcepts: (error: string) => string`.

- [ ] **Step 1: Add the message** below `couldNotLoadDomains`:

| | `couldNotLoadConcepts` |
|---|---|
| en | `Could not load concepts: ${error}` |
| de | `Konzepte konnten nicht geladen werden: ${error}` |
| fr | `Impossible de charger les concepts : ${error}` |
| es | `No se pudieron cargar los conceptos: ${error}` |
| it | `Impossibile caricare i concetti: ${error}` |
| ja | `概念を読み込めませんでした: ${error}` |
| zh | `无法加载概念:${error}` |

- [ ] **Step 2: Write the failing tests** in the block `TerminologyView domain actions and late answers`. `failed` is `en.couldNotLoadConcepts('GET failed')`, the rejection is `new HttpError(500, 'GET failed')`:
  - `says that the concept list could not be loaded`: `getConcepts` rejects; `failed` is shown. This replaces `does not leave a failed list fetch unhandled`, which goes away.
  - `keeps the rows when a reload fails`: `alpha` is listed; open it, delete it with `deleteConcept` resolved while `getConcepts` now rejects; `failed` and the row `alpha` are both shown.
  - `clears the load message when another domain is selected`: Private A rejects, Private B answers; `failed` is shown; after a click on Private B `beta` is shown and `failed` is not.
  - `keeps the load message when a rename succeeds`: A rejects; after a successful rename of Private B `failed` is still shown.
  - `ignores the failure of an older list request`: two loads of the same domain are under way (as in the existing tests for late list answers); the second answers, then the first rejects; `failed` is not shown.
  - `keeps an unsaved entry open when the interface language changes`: open `alpha`, type a definition, `act(() => useStore.setState({ uiLocale: 'de' }))`; the field with the label `de.definitionLabel` still holds the text.
- [ ] **Step 3: Run the file.** Expected: tests 1 to 4 fail; 5 and 6 pass now and must fail under their mutations (dropping the check for the latest request; formatting inside `loadConcepts` with `m` as a dependency).
- [ ] **Step 4: Implement.** The view keeps the raw error text in a state `conceptsError: string | null` and formats it when rendering. Do not make `loadConcepts` depend on `m`: the effect that closes the entry depends on `loadConcepts`. The failure branch has the same condition as the success branch. A success and a change of the active domain reset the state to `null`. `ConceptList` shows the message as `<p className="crud-error" role="alert">` between its controls and the table.
- [ ] **Step 5: Run the gate.** Expected: all pass.
- [ ] **Step 6: Commit** `fix(terminology): a failed load of the concept list shows a message`

### Task 4: An open entry survives the loss of its domain

**Files:**
- Modify: `frontend/src/terminology/TerminologyView.tsx`, `frontend/src/terminology/ConceptEntry.tsx`
- Modify: the eight files under `frontend/src/i18n/` named in Task 2
- Test: `frontend/src/terminology/TerminologyView.ownership.test.tsx`
- Modify: `docs/frontend-architecture.md` (the section on the terminology view)

**Interfaces:**
- Produces: `OpenConcept` gains `domain: Domain`, set when the entry is opened; `ConceptEntry` prop `domainGone?: boolean`; message `domainGone: string`.

- [ ] **Step 1: Add the message** below `leaveUnsaved`:

| | `domainGone` |
|---|---|
| en | `This domain is no longer available. Changes may not be saved; copy what you need.` |
| de | `Diese Domäne ist nicht mehr verfügbar. Änderungen lassen sich möglicherweise nicht mehr speichern; kopiere, was du brauchst.` |
| fr | `Ce domaine n’est plus disponible. Les modifications ne pourront peut-être pas être enregistrées ; copie ce dont tu as besoin.` |
| es | `Este dominio ya no está disponible. Es posible que los cambios no se guarden; copia lo que necesites.` |
| it | `Questo dominio non è più disponibile. Le modifiche potrebbero non essere salvate; copia ciò che ti serve.` |
| ja | `このドメインは利用できなくなりました。変更を保存できない可能性があります。必要な内容をコピーしてください。` |
| zh | `此领域已不可用。更改可能无法保存，请复制你需要的内容。` |

- [ ] **Step 2: Adapt two existing tests** that close the entry with `setDomains([privateB])`, which no longer closes it: `only reloads the list of the domain then active when the entry was closed meanwhile` and `only reloads the list of the domain then active when the entry was closed while the merge ran`. In both, replace that line with a click on the row of Private B. They pass before and after the change.
- [ ] **Step 3: Write the failing tests** in the block `TerminologyView domain actions and late answers`. "A disappears" is `act(() => useStore.getState().setDomains([privateB]))`:
  - `keeps an unsaved entry when its domain leaves the list`: open `alpha`, type a definition, A disappears; the text is still in the field, `en.domainGone` is shown, the row of Private B is not selected. Click Back: the question `en.leaveUnsavedConfirm` appears; confirm with `en.leaveUnsaved`; `beta` is shown and Private B is selected.
  - `keeps an unchanged entry when its domain leaves the list`: the same without typing; Back leads to `beta` without a question.
  - `asks before leaving a held entry for another domain`: unsaved, A disappears, click Private B; the question appears and the entry is still there.
  - `drops the notice when the domain comes back`: A disappears, then `setDomains([privateA, privateB])`; the notice is gone, the entry and its text are there.
  - `selects a returning domain after a held entry was left`: `setDomains([])` while the entry is open; the entry stays; Back; then `setDomains([privateB])`; `beta` is shown.
  - `keeps a held entry read-only for a reader`: user without admin rights, entry open in `globalDomain`, the domain disappears; the button `← Global Domain` and `en.domainGone` are shown, and there is no save button `en.saveLanguage('English')` and no `en.deleteConcept`.
  - `keeps a held entry after a successful save`: `alpha` is in domains 2 and 3; A disappears, `saveConceptLanguage` answers the concept in domain 3 only; after saving, the entry is still open, `✓ ${en.sectionSaved}` is shown.
  - `moves on after deleting a domain although an entry was opened meanwhile`: start the deletion of Private A with `deleteDomain` pending, open `alpha`, then resolve it with `getDomains` answering `[privateB]`; `beta` is shown.
- [ ] **Step 4: Run the file.** Expected: all but the last fail. The last passes now and guards the implementation: verify it by removing the `showEntry(null)` from the effect on `activeDomainId`.
- [ ] **Step 5: Implement in the view.**
  - The effect that selects the first remaining domain does nothing while an entry is open, and depends on `open`.
  - The entry renders whenever one is open and `activeDomainId` is not `null`, with the listed domain or else `open.domain`; `readOnly` and the domain passed to `conceptGone` come from the same value. `domainGone` is true if the active domain is not listed.
  - The list still needs a listed domain. Places that already spread the open entry (`{ ...entry, … }`) keep its domain.
  - `conceptTransferred` and `conceptReloaded` stay as they are: after a merge, a move or "Load current version" in a dialog, a held entry closes, because its concept no longer belongs to the domain. The spec accepts this.
- [ ] **Step 6: Implement in the entry:** with `domainGone`, `<p className="entry-error" role="alert">{m.domainGone}</p>` below the header row, above the header's own error.
- [ ] **Step 7: Run the gate.** Expected: all pass, including `selects the first remaining domain when the active one vanishes from the list`.
- [ ] **Step 8: Document** in the architecture document: the list load message and the held entry, two or three sentences. Correct the passage at about line 1012: the view selects the first remaining domain only when no entry is open.
- [ ] **Step 9: Commit** `fix(terminology): an open entry stays when its domain leaves the list`

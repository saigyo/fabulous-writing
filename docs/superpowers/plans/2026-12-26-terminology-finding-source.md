# The Finding Names Its Term — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The line under a terminology finding shows the matched term, its status and its domain, and links to the term in the terminology screen.

**Architecture:** The checker sets a new optional field `term` on its findings, at the one place all of them pass through. The sidebar renders it; the link is a callback that only `App` passes, so the embed page shows plain text. The callback stores a target and switches the view; `TerminologyView` takes the target when it mounts and opens the term once the domain's concepts have loaded.

**Tech Stack:** Python 3.13, FastAPI, Pydantic, pytest; React 19, TypeScript, zustand, vitest with happy-dom, Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-26-terminology-finding-source-design.md`

## Global Constraints

- **Branch:** `feat/terminology-finding-source`. Never commit to `main`. Stage files by name.
- **The rule id does not change**, and neither do `frontend/src/findings/equivalence.ts` and the recorded golden data.
- **No new endpoint, no schema change, no new dependency.**
- **`Sidebar.tsx`** must not import anything from `frontend/src/terminology/`: it is part of the embed page, which has no terminology screen.
- **Texts in all seven interface languages** (`en`, `de`, `fr`, `es`, `it`, `ja`, `zh`), informal address.
- **Gates:** backend, from `backend/`: `uv run pytest -q`. Frontend, from `frontend/`: `npx vitest run`, `npm run lint`, `npx tsc -b`, `npm run build` and then `npm run check:embed`.
- **Mutation-verify every new behaviour test:** remove the rule by hand, see the test fail, restore. State mutation and failure in the report.
- **No comments that retell the code.** Comments and documentation that a task makes untrue are corrected in the same task.
- **Commit trailer:** `Co-Authored-By: <model> <noreply@anthropic.com>`, naming the model that makes the commit.
- **Ports 5173 and 8000** belong to the owner.
- **The logbook entry is the last commit of the branch**, on the owner's cue.

## Review Focus

1. **The writer clicks the link, then another domain while the concepts are loading:** the writer's choice stays. Task 3.
2. **The writer comes back to the terminology screen later:** the old term does not open again. Task 3.
3. **A finding whose span was taken back across domains** is a different object from the one first built: it still names its term. Task 1.
4. **A document saved before this change is opened:** the line shows no id and nothing fails. Task 2.
5. **The link is clicked in a selected finding:** the click must not also deselect the finding. Task 2.

---

### Task 1: The finding carries its term

**Files:**
- Modify: `backend/app/core/models.py` (before and in `Finding`), `backend/app/checkers/terminology.py` (`check_domains`, about line 948)
- Test: `backend/tests/test_terminology_golden.py`, `backend/tests/test_check_api.py`
- Modify: `docs/backend-architecture.md` (the finding's JSON, about line 103; the paragraph on the rule id, about line 902)

**Interfaces:**
- Produces: `MatchedTerm(BaseModel)` in `app/core/models.py` with `uid: str`, `text: str`, `usage_status: Literal["preferred", "admitted", "deprecated", "forbidden"]`, `domain_id: int`; `Finding.term: MatchedTerm | None = None`. `Literal`, because `core` cannot import `UsageStatus` from the terminology package.

- [ ] **Step 1: Extend the golden test.** At the end of `test_document` in `test_terminology_golden.py`, which already runs the check (a test of its own would run all 15 documents again), with `domains_of` imported from `tests.terminology_golden`:

```python
    texts = term_texts(client, ids)
    checked = {ids[name] for name in domains_of(document)}
    for finding in findings:
        term = finding["term"]
        assert finding["rule_id"] == f"terminology.{term['uid']}"
        assert term["text"] == texts[finding["rule_id"]]
        assert term["domain_id"] in checked
```

  `test_document` computes `texts` only for some documents, inside its `if`; move that line in front of the `if` instead of computing it twice.
- [ ] **Step 2: Write the failing API tests** in `test_check_api.py`:
  - In `test_concept_shared_by_two_domains_is_reported_once`: for `[first, second]` the finding's `term` equals `{"uid": <uid of the term>, "text": "login", "usage_status": "forbidden", "domain_id": first}`; for `[second, first]` and for `[second]` its `domain_id` is `second`.
  - In `test_grown_span_is_taken_back_across_domains`: the findings' `(term["text"], term["domain_id"])` in order of position are `("a", first)`, `("fast", second)`, for both parameters.
  - `test_casing_finding_names_the_approved_term(client)`: a domain with the preferred, case-sensitive term "GitHub", the text "We use github."; `term["text"] == "GitHub"` and `term["usage_status"] == "preferred"`.
  - In `test_rules_only_check_returns_findings_inline`: every finding has `term` equal to `None`.
- [ ] **Step 3: Run** `uv run pytest -q tests/test_terminology_golden.py tests/test_check_api.py`. Expected: the new assertions fail with `KeyError: 'term'`.
- [ ] **Step 4: Implement.** Add the model and the field. In `check_domains`, after `taken_back_across`, set `term` on each finding from `domain.owner[finding.rule_id]` and the domain id, then return the lists. Nothing is set where findings are built.
- [ ] **Step 5: Run** the full backend gate. Expected: all pass, without a change to any other test.
- [ ] **Step 6: Mutation:** set the field before `taken_back_across` instead of after it. The grown-span test must fail.
- [ ] **Step 7: Documentation:** the field in the JSON example, with one sentence that it is `null` for rule and LLM findings; next to the rule id, where `term` is set and which domain a shared term names.
- [ ] **Step 8: Commit** `feat(terminology): a finding carries the term it matched (#232)`

### Task 2: The sidebar shows the term

**Files:**
- Modify: `frontend/src/types.ts`, `frontend/src/sidebar/Sidebar.tsx`, `frontend/src/i18n/messages.ts` and the seven catalogs
- Create: `frontend/src/sidebar/Sidebar.source.test.tsx`
- Test: `frontend/src/embed/EmbedApp.test.tsx`
- Modify: `docs/frontend-architecture.md` (the paragraph on the sidebar, about line 396; the section on the embed surface)

**Interfaces:**
- Consumes: the JSON of `Finding.term` from Task 1.
- Produces, in `types.ts`: `MatchedTerm { uid: string; text: string; usage_status: UsageStatus; domain_id: number }`, `Finding.term?: MatchedTerm | null`, and `TermTarget { uid: string; text: string; domainId: number; domainName: string }`.
- Produces: `Sidebar({ onOpenTerm }: { onOpenTerm?: (target: TermTarget) => void })`.
- Produces: message `matchedTerm: (text: string, status: string) => string`: `` `${text} (${status})` ``, in `ja` and `zh` with full-width parentheses and no space: `` `${text}（${status}）` ``.

- [ ] **Step 1: Write the failing tests** in `Sidebar.source.test.tsx`, set up like `Sidebar.baseForm.test.tsx`, with the interface in English, the domain `{ id: 7, name: 'Product docs' }` in the store and a finding with `rule_id: 'terminology.u1'` and `term: { uid: 'u1', text: 'leiten', usage_status: 'forbidden', domain_id: 7 }`. The assertions are on the text of `.finding-source`:
  - `shows term, status and domain as a link`: with `onOpenTerm`, the text is `terminology · leiten (forbidden) · Product docs`; the button's name is `leiten (forbidden) · Product docs`; a click calls `onOpenTerm` once with `{ uid: 'u1', text: 'leiten', domainId: 7, domainName: 'Product docs' }` and does not call the port's `selectFinding`.
  - `shows the same line without a link when there is no onOpenTerm`: same text, no button in the line.
  - `shows neither domain nor link for a domain that is not in the list`: with `onOpenTerm` and `domains: []`, the text is `terminology · leiten (forbidden)`, no button in the line.
  - `shows no id for a terminology finding without a term`: for `term` missing and for `term: null`, the text is `terminology`.
  - In `src/embed/EmbedApp.test.tsx`, which renders the real sidebar, `names the term of a finding without a link`: a selected finding with a term, and `getDomains` answering with its domain (`mockResolvedValueOnce`), because the page fetches the list on mount; once the domain name is shown, the line has the full text and no button.
  - `keeps the rule id of a rule finding`: `source: 'rule'`, `rule_id: 'style.test'`, text `rule · style.test`, no button.
  - `cuts a long term but hands on the whole text`: a term of 80 `x`; the line has 60 `x` and `…`, the target's `text` has 80.
- [ ] **Step 2: Run** `npx vitest run src/sidebar/Sidebar.source.test.tsx src/embed/EmbedApp.test.tsx`. Expected: all new tests but the rule finding's fail.
- [ ] **Step 3: Implement** a component `FindingSource({ finding, onOpenTerm })` in `Sidebar.tsx` that replaces the `finding-source` paragraph; `FindingRow` passes the prop on. The link is a `<button type="button" className="link-button">` that stops the click from reaching the row. Give a long term in the button room to wrap (`text-align: left` for `.finding-source .link-button` in `App.css`).
- [ ] **Step 4: Run** the frontend gates. Expected: all pass.
- [ ] **Step 5: Mutations:** remove `stopPropagation`; render the button without checking `onOpenTerm`; show `rule_id` when `term` is missing. Each must make its test fail.
- [ ] **Step 6: Documentation:** what the line shows for each source, and that the embed page passes no `onOpenTerm`.
- [ ] **Step 7: Commit** `feat(terminology): the sidebar names the matched term (#232)`

### Task 3: The link opens the term

**Files:**
- Modify: `frontend/src/state/store.ts`, `frontend/src/App.tsx:76`, `frontend/src/App.css`
- Modify: `frontend/src/terminology/TerminologyView.tsx`, `ConceptEntry.tsx`, `LanguageSectionEditor.tsx`
- Modify: `frontend/src/i18n/messages.ts` and the seven catalogs
- Create: `frontend/src/terminology/TerminologyView.openTerm.test.tsx`
- Test: `frontend/src/state/store.test.ts`, `frontend/src/App.leave-guard.test.tsx`
- Modify: `docs/frontend-architecture.md` ("Terminology screen")

**Interfaces:**
- Consumes: `TermTarget` and `Sidebar`'s `onOpenTerm` from Task 2.
- Produces, in the store: `termToOpen: TermTarget | null` (initially `null`); `openTerm(target: TermTarget)`, which sets it and `activeView: 'terminology'` in one step; `clearTermToOpen()`.
- Produces: optional `termId?: number` on `OpenConcept`; optional prop `openTermId?: number` on `ConceptEntry` and `LanguageSectionEditor`; optional prop `initiallyOpen?: boolean` on `TermRow`.
- Produces: message `termNotInDomain: (text: string, domain: string) => string`:

| | |
|---|---|
| en | The term “{text}” is no longer in the domain “{domain}”. |
| de | Der Begriff „{text}“ ist nicht mehr in der Domäne „{domain}“. |
| fr | Le terme « {text} » n’est plus dans le domaine « {domain} ». |
| es | El término «{text}» ya no está en el dominio «{domain}». |
| it | Il termine «{text}» non è più nel dominio «{domain}». |
| ja | 用語「{text}」はドメイン「{domain}」にはもうありません。 |
| zh | 术语“{text}”已不在领域“{domain}”中。 |

**How the view uses the target:**
- It keeps the target in a ref, read from the store when it mounts, and a mount effect calls `clearTermToOpen`. The initial `activeDomainId` is the target's domain.
- When the concepts of the target's domain have arrived (in `loadConcepts`, after `setConcepts`), it looks for the concept that has a term with this `uid`. Found: `showEntry` with the concept, the language of the term's section and the term's `id`. Not found: the note. Either way the target is dropped.
- The `domain` of the opened entry comes from `useStore.getState().domains`. If it is not there, the term counts as not found.
- `showEntry(next)` with `next !== null` also drops the target and clears the note. `showEntry(null)` does neither: the effect on `activeDomainId` calls it on mount and on every change of domain.
- The effect on `activeDomainId` drops a target of another domain. It never clears the note.
- If the effect that selects the first remaining domain runs while the target is pending, it sets the note and drops the target before it selects.
- The writer's click on a domain row and the creation of a domain clear the note and drop the target, inside their `leaveEntry` action. The creation has to do it itself, because the domain changes only after the server has answered.
- `loadConcepts` keeps its empty dependency list; the note's state holds text and domain name and is formatted when rendered.
- The note is a `<p role="status" className="term-note">` above the domain list, like the error line.
- The term is opened once: `ConceptEntry` keeps `openTermId` in state and clears it in a mount effect, and `conceptTransferred` and `conceptReloaded` pass `termId: undefined` on. Otherwise a row that mounts again, for example after "Remove language" and "Discard", would take the focus.
- `TermRow` with `initiallyOpen` starts with its details open and, in an effect after mounting, scrolls its row into view (`{ block: 'center' }`) and focuses its toggle with `preventScroll`.

- [ ] **Step 1: Write the failing store and app tests:**
  - `store.test.ts`: `openTerm` sets view and target; `clearTermToOpen` removes the target and leaves the view.
  - `App.leave-guard.test.tsx`: change the `Sidebar` stub to render a button that calls `onOpenTerm` with a target; a click in the editor view leads to `activeView === 'terminology'` and `termToOpen` equal to the target.
- [ ] **Step 2: Write the failing view tests** in `TerminologyView.openTerm.test.tsx`, with the mocks and builders of `TerminologyView.ownership.test.tsx`. Two domains, global 1 and private 2; the target `{ uid: 't201', text: 'widget', domainId: 2, domainName: 'Private Domain' }` is set in the store before rendering:
  - `opens the concept with the details of the term open`: the domain's concepts are `conceptOf(200, …)` and `conceptOf(201, 'widget', [2])`, where 201 has a second term; `getConcepts` was called with 2 and not with 1; the way back `← Private Domain` is there; the toggle `en.termDetailsOf('widget')` has `aria-expanded="true"` and the focus; a spy on `scrollIntoView` was called with `{ block: 'center' }`; the other term's toggle has `aria-expanded="false"`.
  - `opens it in StrictMode too`: the same inside `<StrictMode>`.
  - `opens a term that was renamed since the check`: the target's `text` is "gadget", the stored term with uid `t201` is "widget".
  - `opens a term of another language section`: the term is in the German section; the heading uses the German label.
  - `opens a term of a global domain read-only`: target in domain 1, no admin; the term field is disabled and the details are open.
  - `says so when the term is no longer in the domain`: the list of domain 2 is shown with `en.termNotInDomain('widget', 'Private Domain')`; the note is gone after opening an entry, and, in a second test, after selecting another domain.
  - `says so when the domain is gone`: the store still lists both domains, `getDomains` answers with domain 1 only, `getConcepts(2)` rejects with a 404 `HttpError`; domain 1's list and the note are shown.
  - `stays with the domain the writer selects meanwhile`: `getConcepts(2)` is pending, the writer selects domain 1, then the answer arrives, then the writer selects domain 2 again: its list is shown and no entry opens.
  - `opens nothing when the writer has opened an entry meanwhile`: `getConcepts(2)` is pending; with `custom_domains` the writer uses "+ Concept" and goes back with `← Private Domain`; then the answer arrives: the list is shown and no entry opens.
  - `opens nothing while a new domain is being created`: `getConcepts(2)` and `createDomain` are pending; the writer adds a domain, then the concepts arrive: no entry opens; with an answer that lacks the term, no note is shown.
  - `does not open the details again after a move`: with the entry opened from the target and its details closed, a move of the other term that keeps the source: the toggle has `aria-expanded="false"`.
  - `opens the details only once`: after opening, close the details, "Remove language", "Discard": the toggle has `aria-expanded="false"`.
  - `does not open the term again on the next visit`: unmount, render again: the list is shown, `termToOpen` is `null`.
- [ ] **Step 3: Run** `npx vitest run src/state src/App.leave-guard.test.tsx src/terminology/TerminologyView.openTerm.test.tsx`. Expected: the new tests fail.
- [ ] **Step 4: Implement** as described above; `App` renders `<Sidebar onOpenTerm={openTerm} />`.
- [ ] **Step 5: Run** the frontend gates. Expected: all pass, including `npm run check:embed` after a build.
- [ ] **Step 6: Mutations:** do not clear the store's target; do not drop the target when another domain becomes active; do not drop it in `showEntry`; do not drop it when a domain is created; pass `termId` on after a move; do not show the note in the effect that selects the first domain; look the term up by text instead of `uid`; keep `openTermId` after mounting; leave out the scrolling. Each must make its test fail.
- [ ] **Step 7: Documentation:** a paragraph "Opening a term from a finding" in "Terminology screen", covering how the target travels and when it is dropped.
- [ ] **Step 8: Commit** `feat(terminology): the finding links to its term (#232)`

## After the tasks

1. A check in the running app against a scratch server (`docs/scratch-server.md`), never the owner's ports or database: a German text with an inflected and a compound finding, the link for both, a global domain as a non-admin user, a deleted term, the embed page without a link, light and dark mode, and a narrow sidebar with a long term.
2. A final review of the whole branch, then the pull request with "Closes #232".
3. The logbook entry as the last commit, on the owner's cue.

## Plan review

One round and a re-check on 2026-12-26 by an independent reviewer, who built Task 1 and the store and view part of Task 3 in a scratch copy. Three important and five minor findings, all applied: a test that could not fail, when the note is cleared, the toggle's name, opening the details only once, the source of the entry's domain, missing tests (scrolling, renamed term, embed page), a stricter golden test inside `test_document`, and the wording of the embed rule. The re-check found two more minor points, also applied: creating a domain drops the target, and the embed test needs its domain from `getDomains`.

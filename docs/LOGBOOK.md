# Development log book

Session summaries with commit pointers, written by the coding assistant as work
lands. Newest entries at the bottom; each entry names the commits it covers.
Commit messages record the *what*; this file keeps the *why*, the verification
evidence, and the observations that didn't fit a commit message.

---

## 2026-07-03 — Initial build: editor, rule engine, terminology, LLM checking
Commits: `a775dab`…`9beda95`

Fabulous Writing scaffolded end to end: FastAPI backend with a Vale-style YAML
rule engine (existence, substitution, occurrence, repetition), SQLite-backed
terminology domains/terms, and pluggable LLM providers (local Ollama, Claude
API). React/CodeMirror frontend with continuous checking (rules ~1s after
typing pauses, LLM on longer pause), category-grouped findings sidebar,
click-to-highlight, one-click suggestions. Key design decision: the LLM must
quote each problem verbatim; quotes are re-anchored deterministically (exact →
whitespace-tolerant → fuzzy) and unanchorable findings are discarded — the
deterministic gate over non-deterministic output. Findings survive edits via a
CodeMirror StateField; stale LLM results are discarded when the text changed.
Notable fix found in E2E: the UI displayed the first installed Ollama model but
sent null, so the backend fell back to an uninstalled default — fixed on both
sides.

## 2026-07-03 — On-demand LLM suggestions and sentence rewrites
Commits: `72483a3`…`3dc2820`

Style-class findings had no ready-made fix, so a "Suggest fix" button asks the
LLM for drop-in replacements on demand (cached per finding, single-flight), and
"Rewrite sentence" — available on all findings — rewrites the whole containing
sentence, with splitting allowed. Rewrites are never applied by stale offsets:
the fetched original text is re-located in the current document and must
overlap the finding. Increased the Ollama timeout to 300s after a silent
ReadTimeout with an empty error message; all LLM errors now fall back to the
exception type name.

## 2026-07-04 — Ollama model research notes
Commit: `617131f`

Web research on smaller/faster local models for suggestion/rewrite tasks,
recorded in `docs/notes/2026-07-04-ollama-model-research.md`. Recommendation:
gemma4:26b-mlx (MoE, 3.8B active) as best quality/speed trade-off; 2B-class
models ruled out for German language adherence. Parked idea: per-task model
config (`providers.suggestion_model`).

## 2026-07-04 — spaCy NLP layer, M1 (EN/DE)
Commits: `48e8a82`…`c0119a5`

Design spec + implementation of the NLP core: lazy, thread-safe `NlpRegistry`
(one spaCy pipeline per language, NER excluded), two new rule types in the same
YAML formalism — `token_pattern` (Matcher) and `dependency` (DependencyMatcher)
with load-time pattern validation against a blank vocab — spaCy-backed sentence
splitting with a CJK-aware regex fallback, and graceful degradation: missing
model → NLP rules skipped and reported in `skipped_rules`, regex rules
unaffected. The EN passive-voice regex was replaced by a dependency rule; its
old false positives ("was tired") became regression tests. Python pinned to
3.13 (spaCy had no cp314 wheels). Verified live: EN first check 0.13s including
model load, ~4ms steady state.

## 2026-07-04 — MIT license
Commit: `62f1ac0`

MIT LICENSE at the root, license fields in backend/frontend manifests, README
section.

## 2026-07-04 — Seven languages, M2
Commits: `c5d3657`…`7cd6a0e`

Language enum expanded to en/de/fr/es/it/ja/zh across backend, LLM prompts, and
frontend. New `GET /api/languages` reports per-language NLP availability
without loading models (installed-package check) and drives the header/
terminology selectors with a "basic checks only" hint. CJK terminology matching
switched from meaningless `\b` regexes to spaCy PhraseMatcher over tokens, with
substring fallback. `occurrence` rules gained `count: tokens` (doc-dependent,
skip-reported like NLP rules). Starter rules for the five new languages.
Real-world hitch handled: GiNZA 5.2 is spaCy-3.8-compatible but its pipeline
config is rejected by newer confection (`split_mode: None`); the registry
transparently retries with the documented default mode C. GiNZA's actual lemmas
(する, できる) differed from the Sudachi normalized forms planned on paper —
patterns use the verified ones. Verified live incl. Japanese demo text with
exact offsets and a browser pass over all seven languages.

## 2026-07-04 — FR/ES/IT models installed; illustrative rule cookbook
Commits: `c81088d`, `7421786`

All seven languages now have full NLP checking locally (FR/ES/IT models also
became dev dependencies, killing the "uv sync drops them" caveat). Twenty new
rules act as a pattern cookbook: REGEX (EN a/an), TAG+POS+OP (split
infinitive), token-level DEP (expletive openers), MORPH (DE würde-Stil, ES voz
pasiva), dependency via `aux:pass` (FR/IT passive), lemma sets (ES dequeísmo),
optional tokens (ZH 进行+了?+noun), comma-count occurrences (DE/JA/ZH), and
substitutions with one-click fixes. Probing caught three would-be bugs before
they shipped: the ES model doesn't emit `aux:pass`, the ZH model has no lemmas,
and ZH sentence segmentation splits artificial comma lists.

## 2026-07-04 — Rule catalog README
Commit: `87da09a`

`backend/rules/README.md` catalogs all 49 rules per language with links, check
types (NLP-backed marked), what each flags, and a "Demonstrates" column — the
cookbook index. All links and completeness verified programmatically.

## 2026-07-04 — Demo texts with an Example button
Commit: `bedac7c`

Deliberately flawed demo texts per language live in `backend/demos/` and are
served via `GET /api/languages/{code}/demo`; parametrized golden tests assert
each text triggers its language's marquee rules. The header's Example button
fills the editor for the selected language, re-running all checks. Each text
plants LLM bait (misspellings like "recieve"/"Standart", a free-vs-subscription
contradiction, hyperbole); live check with gemma4:e4b returned 9 LLM findings
on the EN text on top of 18 rule findings. Observation: small local models read
past the factual contradiction; larger models catch it as correctness.

## 2026-07-04 — Live rule catalog API + Rules tab
Commit: `dd42179`

`GET /api/rules` gained `?language=`, a `requires_nlp` flag, and type-specific
`detail`; entries serialize via a `RuleInfo` model whose (language, rule_id)
identity is the anchor for future enable/disable, checking profiles, and custom
rules. New Rules tab between Editor and Terminology shows the selected
language's catalog live: category groups, type/NLP/severity badges, human-
readable match summaries, expandable spaCy patterns, and load errors.

## 2026-07-04 — Seeded terminology; demo texts trigger terminology findings
Commit: `eaf46a3`

Fresh installations seed a "Product docs" domain with 2–3 style-guide terms per
language (sign in←login, Anwendung←App, 用户←使用者, the 登录/登陆 homophone
trap, …) — only when no domains exist, opt-out via `seed_terminology: false`.
Demo texts each contain one forbidden variant, enforced by golden tests; the
Example button auto-selects the first domain so terminology participates in the
demo. Also cleaned a stale e2e domain out of the dev DB.

## 2026-07-04 — Suggestion vetting M1: deterministic gate on LLM fixes
Commits: `19bfc53`…`dcaf68c` (+ cleanup `771dbbf`)

Trigger: claude-sonnet-5 suggested archaic Konjunktiv forms („empföhle") for a
würde-Stil finding. LLM findings already passed a deterministic gate
(anchoring); now fixes do too: (1) sanity filters, (2) a spell gate against
pyspellchecker frequency dictionaries with every document word whitelisted
(protects names and German compounds), (3) a rule-engine re-check that splices
the candidate in and rejects fixes that don't decrease the triggering rule's
findings or that introduce new ones. Prompts additionally tell the model the
rule message "is not a transformation recipe". All-rejected responses return
`rejected: n` and the UI says "No reliable suggestion — n candidates failed
local checks." Verified live in both directions: garbage rejected (3/3), good
rewrites pass untouched. Kill switch: `vet_suggestions: false`.

## 2026-07-04 — Suggestion vetting M2: morphology-aware spelling
Commits: `fa580f4`…`dd6c2c9`

Hunspell dictionaries (downloaded on demand from wooorm/dictionaries — own
licenses, gitignored) parsed by spylls form a union gate: frequency-unknown
words are rescued when morphologically valid (affix forms, German compounds).
Lucky break confirmed by probing: igerman98 doesn't contain empföhle/empfähle
either, so the M1 regression holds. Benchmark on the demo texts (empty
whitelist): false rejects ES 12→1, IT 6→1, FR 2→0; every planted error still
caught. The ES frequency list didn't even know "fue" — Spanish was quietly M1's
weakest link.

## 2026-07-04 — README screenshots + capture helper
Commits: `96d0d0f`, `6ce22f4`

Three 2×-scale screenshots (editor with findings + one-click fix, DE rule
catalog with expanded pattern, seeded terminology) embedded in the README,
captured live via Playwright. The capture script is committed as
`npm run screenshots` with dynamic Chromium resolution and documented
prerequisites; verified to reproduce the images byte-identically.

## 2026-07-04 — Severity filter + open card survives checks
Commit: `890f5ac`

Error/warning/suggestion counters under the Findings header double as filter
toggles; counters and filtered groups derive live from tracked findings, so
resolutions and automatic re-checks update them without resetting the filter.
Root cause of the disappearing detail card: every check issues fresh finding
ids — the findings field now re-selects the *equivalent* finding (same
category, rule, quoted text, overlapping span; nearest wins). Caveat noted:
clicking non-finding editor text still deselects by design.

## 2026-07-04 — Fetched suggestions survive checks
Commit: `8051622`

The equivalence matcher moved to a shared module with `mapEquivalentIds`
(injective old→new mapping); `setTracked` migrates the keys of all per-finding
caches (extra suggestions, rewrites, both error maps) instead of pruning them.
Verified live: fetched chips reappear instantly on the migrated finding after a
re-check. Known edge: a fetch completing mid-check writes under the dead id and
is dropped. Lesson from verification: the auto LLM check hogs Ollama's
sequential queue — suggest requests can wait minutes behind a slow full check.

## 2026-07-04 — Sticky sidebar header
Commit: `ba109b9`

The Findings title, counters, and check status stay pinned (position: sticky
inside the scrolling sidebar, own background + separator) while finding rows
scroll underneath. Screenshots refreshed to show the severity filter
(`e484c2c`) — the sticky header incidentally improved the hero shot: counters
and the scrolled-to card now fit one frame.

## 2026-07-04 — Live LLM progress: streaming tokens + animated status
Commits: `9f206a8`, `2129781`, screenshots `04ebdee`

Question answered: real progress info exists — Ollama streams a chunk per
token, the Claude API streams cumulative `output_tokens`; a percentage is
impossible (total unknown), hence a counter, like Claude Code. Providers stream
when given a progress callback (non-streaming paths untouched); the check job
emits `llm_progress` SSE events throttled to every 25 tokens. The sidebar shows
`✳ LLM checking… (12s · ↓ 340 tokens)` with a pulsing sparkle (disabled under
prefers-reduced-motion) and a per-second timer. Verified live: 0s → 16s,
76 → 1,051 tokens. Side benefit: the counter makes it obvious why the e4b
model takes a minute per full check.

## 2026-07-04 — Log book established
This file: session summaries with commit pointers now live in the repository
and are updated whenever a substantial piece of work lands.

## 2026-07-05 — CI workflows, Dependabot, build badges
Commit: `422b2f3`

Separate GitHub Actions workflows for backend and frontend, each
path-filtered to its subtree (plus its own workflow file) and triggered by
pushes to main and PRs. Backend CI gets full coverage because the spaCy
models are dev dependencies (`uv sync --locked` installs them) and the
Hunspell dictionaries install in one script call — all 185 tests ran on the
runner, zero skips, in 45s. Frontend CI runs lint (oxlint, previously not
part of the routine), vitest, and the type-checked build. Dependabot covers
uv, npm, and the workflow actions weekly with grouped PRs per ecosystem;
it validated itself immediately by opening five PRs on push (uvicorn, two
node deps, and newer majors of setup-uv/checkout/setup-node — the workflows
deliberately pin known-good majors and let Dependabot propose bumps); the
setup-uv bump landed on main minutes later (`d3ca9d7`).
README carries the two status badges for main. Verified live: both
workflows green on the trigger push.

## 2026-07-05 — Terminology table: sorting, language filter, live search
Commit: `d7c7ffb`

Table headers Lang/Preferred/Do-not-use are click-to-sort with a
three-state cycle (ascending → descending → off); clicking additional
headers appends secondary criteria, so click order defines priority —
shown as numbered arrows (▲¹ ▲²). A language select narrows the table to
one language and a search field filters across all text fields (language,
preferred, forbidden variants, definition) immediately on each keystroke;
both compose with sorting. The pure logic (toggleSort/sortTerms/
filterTerms) lives in `termTable.ts` — 16 vitest cases, case-insensitive
localeCompare, stable and non-mutating so "off" restores server order.
The add-term row stays visible even when a filter matches nothing (with a
"no terms match" hint). Verified live against the seeded 19-term domain:
sort cycle, ▲¹/▲² multi-sort, de-filter → 3 rows, "app"+de → Anwendung,
"login" → sign in, search+sort combined.

## 2026-07-05 — UI localized into all seven languages
Commit: `0da09fa`

Homemade typed i18n instead of react-i18next: each locale is a TypeScript
object implementing a shared `Messages` interface (~75 keys), and every
parameterized message is a *function*, which handles what template DSLs
fight with — German plural forms, French gendered "Aucune erreur / Aucun
avertissement", Japanese counters (エラー 3件), per-locale number
formatting (1,200 / 1.200 / １２００…), and CJK word order in rule
summaries. TypeScript enforces catalog completeness at compile time; a
runtime test double-checks key parity. Display language = persisted
`uiLocale` ?? browser locale (primary-subtag match over
navigator.languages, English fallback); a compact 🌐 selector sits at the
right end of the header. Sentences with embedded `<code>` (the rules
hint) go through an `interpolate()` placeholder-splitter so translations
control the word order around the nodes. Non-React code (suggest
handlers) uses `currentMessages()`. Deliberate boundaries: rule messages
from rule files, language names, and the English welcome document are
content, not chrome — untranslated. Verified live with Playwright
contexts: de-DE browser → German UI (2 Fehler | 8 Warnungen |
10 Vorschläge), switch to ja → instant 検出結果, reload keeps ja despite
the de-DE browser, French rules hint interpolates correctly, da-DK falls
back to English. 91 frontend tests green.

## 2026-07-05 — Header redesign: stacked labels, fixed 50px height
Commit: `b4fe7d9`

Localization made the header overflow (Spanish didn't fit even at
1280px). Markus's idea, implemented: selector labels sit *above* their
selects in small uppercase type, so each control costs only its select's
width — and the header height stays exactly 50px (min-height pin,
slimmer padding). Probing per locale × width found a second bug the
screenshots had hinted at: CJK button labels wrap between characters, so
编辑器 became a 56px column and silently grew the header to 66px —
white-space: nowrap on all header buttons. Selects cap at
min(10.5rem, 12vw) so a long Ollama model name can't blow up the layout
(the dropdown still shows full values). Two graceful tiers below that:
<1200px tightens type/gaps, <1080px drops the wordmark. Result, measured
headless: every locale fits at 1024px with zero overflow and constant
50px height; the practical floor is ~960px (Spanish). README screenshots
refreshed — the hero now shows the stacked header plus live token
counter. Follow-up `204faf5`: label left edges aligned with the text
*inside* the selects (label padding = select text inset, negative margin
keeps the select in place) — verified with pixel guide lines at 4× scale.

## 2026-07-05 — Header rearranged: locale by wordmark, Example into editor
Commit: `7e8be3f`

Usability review by Markus: the 🌐 locale selector next to the Check
button read as the *check*-language selector (the real one being far
left), and auto belonged beside Check. Three alternatives were mocked up
(locale by the wordmark / divider-isolated at far right / Example
demoted to the editor pane); Markus picked the third, the cleanest cut:
app-level chrome (wordmark, icon-only 🌐, view tabs) lives on the left,
check settings and the ☑ auto + Check action pair on the right — and
Example leaves the header entirely, becoming a localized ghost button
floating over the editor's top-right corner, discoverable exactly where
it acts. The icon-only switcher overlays a transparent select on the
globe so a click opens the native dropdown (aria-label + title keep it
accessible). Known trade-off, accepted in review: the example loader is
no longer reachable from the Rules/Terminology views. Verified live:
switcher works from its new spot, demo text loads via the ghost button
(11 findings), header still 50px with zero overflow down to 1024px in
Spanish. Message key `example` renamed to `loadExample` across all seven
catalogs; README screenshots refreshed.

## 2026-07-05 — OpenAI, Mistral, and AWS Bedrock providers
Commit: `cfef3e4`

Three new LLM providers behind the existing protocol; the frontend needed
zero changes because it renders whatever `/api/providers` returns. OpenAI
and Mistral are a single httpx-based `OpenAICompatProvider` (same
chat-completions protocol) — no new SDKs; SSE streaming with
chunk-counted progress, corrected by the final `usage` chunk where the
server sends one (kept opt-in per provider since Mistral's tolerance for
`stream_options` was unverified — chunk counting is the shared floor).
Bedrock rides boto3's Converse API, one request shape across model
families; boto3 is sync, so generation runs in a worker thread and
progress crosses back via `call_soon_threadsafe`. Keys stay env-only
(OPENAI_API_KEY / MISTRAL_API_KEY / AWS chain). `/api/providers` now
gathers five entries concurrently (~190ms with live Ollama+network
checks); model discovery per provider: `/models` for the compat pair
(OpenAI's list filtered of embeddings/whisper/dall-e/…), foundation
models + inference profiles for Bedrock, falling back to configured
`bedrock_models` without list permissions. Verified against real AWS with
the `bedrock` profile: credentials resolve, discovery correctly denied
(IAM), and `us.anthropic.claude-haiku-4-5` streamed a live response
through the thread bridge. Field notes from probing: profile ids are
region-family-bound (`eu.` ids are invalid in us-east-1, so the config
default is `us.` with a comment), and Bedrock's
`claude-3-5-sonnet-20240620` now returns "reached end of life" — static
model lists rot, which justifies the discovery-with-fallback design.
193 backend tests.

## 2026-07-05 — README restructure
Commit: `cceebdd`

Reordered the README along the reader's journey instead of its growth
history: first a user-facing tour ("What it does" — editor, checking
phases, rule catalog, terminology, languages) with each screenshot
captioned in its own section, then "Setup and running" (quick start,
provider table, configuration, optional spaCy models and Hunspell
dictionaries), and only then "Development" (repo structure, tests/CI,
rule authoring, terminology internals, API, contributing). Content
survived nearly verbatim; what moved was implementation detail that had
accreted into the intro — the Hunspell install instructions, GiNZA
version caveats, and the vetting benchmark now live in the setup and
developer sections. Cross-references use GitHub heading anchors
(quick-start, writing-rules, the spaCy-models section).

## 2026-07-05 — Terminology case sensitivity
Commits: `9b67051`, `138233d`, `2d82eea`, `45c391a` (spec/plan: `a7887c3`)

The `case_sensitive` flag on terms now means "casing matters" in full:
forbidden variants keep matching exact-case, and wrong casing of the
*preferred* term is flagged too, with the correct form as the one-click
fix ("github" → "GitHub"). Previously the preferred term was never
checked, and it couldn't be emulated with variants — a case-insensitive
"github" variant would flag the correct "GitHub" as well. A
sentence-start heuristic (text start, sentence punctuation + whitespace,
newline + markdown markers) permits conventional capitalization of
lowercase terms ("Sign in to…" passes, mid-sentence "Sign In" doesn't);
casing findings overlapping a variant finding are dropped (variants
win). All three matching paths covered: regex, CJK PhraseMatcher (a
LOWER-attr pass catches Latin terms embedded in ja/zh text; pure CJK is
case-free so lowercasing is identity), and the substring fallback.
UI: the cryptic wrap-prone checkbox in the add row became a match-case
"Aa" toggle button (aria-pressed + accent styling) sitting next to the
forbidden-variants input it governs, and existing rows show an "Aa"
badge — the flag was write-only before. No new i18n keys (the localized
tooltip serves both), no API/DB changes. Verified live: API check
flagged github/GITHUB/mid-sentence Sign In and allowed sentence-start
"Sign in"; headless browser confirmed toggle state, badge, and one-line
layout at 900px. 205 backend tests, 91 frontend tests.

## 2026-07-05 — Sidebar reveals the selected finding
Commit: `8951161`

Markus noticed that clicking flagged text in the editor expands the
finding in the sidebar but doesn't scroll it into view when it sits
below the fold. Fixing that surfaced two sibling holes with the same
root cause (selection state and row visibility were independent): a
collapsed category or an active severity filter could hide the selected
row entirely. The Sidebar now reacts to a *new* selection (guarded by a
ref against re-triggering on re-renders) by clearing a hiding severity
filter and un-collapsing the finding's category, and the row itself
scrolls into view via `scrollIntoView({block: 'nearest', behavior:
'smooth'})` on selection — 'nearest' keeps sidebar-originated clicks
from jumping. Verified headlessly by driving the real editor: clicking
the last finding's text scrolled its row into view, and both the
collapsed-category and severity-filter variants recovered too (the
first probe clicked mid-line and deselected — CodeMirror decorations
split text nodes, so the click must hit the decorated span).

## 2026-07-05 — Model recommendations integrated into docs
Commit: `58a0d45`

Markus researched per-language model recommendations (API and Ollama)
in a separate session; the resulting document was checked against the
implementation, polished, and added as `docs/model-recommendations.md`,
linked from the README's LLM-providers section. Corrections from the
implementation check: the app's providers are ollama/claude/openai/
mistral/bedrock (Google/DeepSeek/Qwen/OpenRouter are not built in, but
reachable by repointing the configurable `openai_base_url`/
`mistral_base_url` slots — the slot determines the env key variable);
API keys stay environment-only, so the sketch's `api_key: env:…` lines
were dropped; `claude-sonnet-4-6` corrected to the real `claude-sonnet-5`
(the app's default); Bedrock with `bedrock_region: eu-central-1` named
as the existing EU-residency path for Claude. The language-routed
routing YAML is explicitly framed as a design sketch (not read by the
app), noting that `OpenAICompatProvider` already covers every
`openai_compatible` entry. Cross-linked with the earlier Ollama latency
research note (2026-07-04).

## 2026-07-05 — Sidebar header: count badge no longer wraps
Commit: `f0408ab`

When the check-status label in the sidebar header grows long (e.g.
"LLM-Prüfung… (13s · ↓ 276 Tokens)"), it wraps to a second line —
acceptable — but it also squeezed the heading, pushing the findings
count badge onto its own line below "Ergebnisse". The header h2 now
has `flex-shrink: 0; white-space: nowrap` (plus a small header gap),
so only the status label wraps and the badge stays beside the heading.
Verified with Playwright by injecting the long wrapped label and
measuring that the badge stays on the heading's line.

## 2026-07-05 — Sidebar header: wrapped status label vs. severity chips
Commit: `9ca9c5c`

Follow-up to `f0408ab`: with the badge fixed in place, a wrapping
check-status label now overlapped the severity chips, because the gap
before the chips came from the h2's own bottom margin — a two-line
status label is taller than the h2 and spilled into that margin. The
bottom spacing moved from the h2 to the `.sidebar-header` row (so it
sits below the row's tallest child), the status label is right-aligned
per Markus' suggestion, and `.severity-filter` lost its -0.3rem top
margin for a little more vertical air. Playwright-verified: wrapped
label right-aligned with a 12px gap above the chips; settled state
unchanged. Note: Vite's file watcher missed the CSS edit and served a
stale transform until the file was touched — worth remembering when a
verified CSS change seems to have no effect.

## 2026-07-05 — Source filter chips: rule-based vs. LLM findings
Commit: `03e67ed`

New second chips row in the sidebar below the severity chips, counting
findings by source group: "rule-based" (rule engine + terminology —
both deterministic) vs. "LLM". Each chip toggles a filter independent
of the severity filter; the two combine, so "rule-based errors" or
"LLM suggestions" are each one click. Chips render in neutral grey
(`var(--text-dim)`) until Markus picks dedicated colors. New
`findings/source.ts` mirrors `severity.ts` (TDD, 6 tests); the
severity-specific empty-state message became a generic `noFilterMatch`
across all seven locales (dropping the now-unused `sevNone` tables in
fr/es/it); reveal-on-select clears whichever filters hide the clicked
finding. 98 frontend tests green, build clean, Playwright-verified
live: chip geometry/color, exclusive toggling within the row,
combined severity+source filtering (20 findings → 2 rule-based
errors), rule+LLM counts summing to the total, and the empty-state
message for "0 LLM".

## 2026-07-05 — Check API: domain_ids, rule_config, llm_instructions (Task 7)
Commit: `d21fab3`

The check API is now profile-agnostic-but-capable: `CheckRequest`
replaces `domain_id` with `domain_ids` (terminology findings are the
union across selected domains, deduped with `drop_overlapping` so two
domains forbidding the same variant on the same span yield one finding
— first selected domain wins), and gains `rule_config` (None = all
rules) and `llm_instructions` passthroughs to the rule engine and
LLMChecker respectively. `_run_llm` threads `instructions` into
`checker.check(...)`. The per-language demo endpoint
(`GET /api/languages/{code}/demo`) is gone — profiles carry example
texts now — though the demo `.txt` files stay as the seed source and
`test_demo_texts.py` keeps them honest. README's curl list now points
at `GET /api/profiles?language=en` instead.

TDD throughout: union, dedup, rule_config (strengthened after review —
"The cat cat sat." ensures a non-style grammar finding survives, so the
`all()` can't pass vacuously), and a `RecordingProvider` capturing the
system prompt to prove instructions reach the LLM, synchronized via the
existing SSE `_read_sse_events` pattern. Full backend suite: 235
passed. Known follow-up: `frontend/src/api/client.ts` still calls the
removed demo endpoint and needs to switch to profile example texts.

## 2026-07-05 — Profile state, dirty helpers, and check request fields (Task 9)
Commit: `58a12e3`

Frontend counterpart to Task 7's API change: new `profiles/profile.ts`
with pure helpers — `applyProfileToHeader` (profile → header selector
values, falling back to the current provider when the profile records
none), `isProfileDirty` (set-based domain comparison so order never
matters; a null profile provider means "no preference recorded" and is
never dirty), `effectiveRuleConfig` (profile → RuleConfig payload), and
`activeProfile` (shared profileId lookup, added on review to head off
three upcoming duplications). The zustand store swaps
`domainId: number | null` for `domainIds: number[]`, gains `profiles`,
`profileId`, and persisted `lastProfileByLanguage`, plus `setProfiles`
and `selectProfile(profile, apply)` where apply=true copies the
profile's values into the header. `runCheck` now sends `domain_ids`,
`rule_config`, and `llm_instructions`; suggestion/rewrite requests
carry `llm_instructions` too (single shared request builder, one edit).
App.tsx got only the mechanical rename (single-select domain dropdown
mapped onto the array; example-button domain defaulting) — its
getDemoText build error stays for Task 11.

TDD for the helpers (8 tests). Review round added a mutation-verified
test: deleting the `a.size !== b.size` guard in `isProfileDirty`
passed all original tests, so a "header has extra domains" case was
added and confirmed to kill exactly that mutant before restoring the
guard. 106 frontend tests green; `tsc -b` shows only the two known
App.tsx errors reserved for Task 11. Old persisted `domainId` localStorage
key is silently dropped (accepted one-time loss).

## 2026-07-05 — Profiles management view (Task 12)
Commit: `eb0ee2f`

New `profiles/ProfilesView.tsx` behind a fourth `Profiles` tab
(`ActiveView` gains `'profiles'`): a create bar plus one card per
profile (domain multi-select, LLM/model selects, instructions and
example-text areas), all fields saving on blur/change via the existing
client functions (`createProfile`/`updateProfile`/`deleteProfile`/
`resetProfile`). The Standard card shows a reset (↺) button instead of
delete (✕); deleting the active profile falls back to Standard (or the
first remaining profile).

Stale-props risk: each card keeps local draft state for the three text
fields so typing doesn't round-trip the store on every keystroke, but
that draft needs to reflect server-driven changes — chiefly Reset —
that don't originate from the card's own onBlur. Fixed with a
composite `key={profile.id}:${profile.name}:${profile.llm_instructions}
:${profile.example_text}` on `ProfileCard` from the parent: unrelated
prop changes (e.g. another card's edit, domain list refresh) don't
touch this key, typing doesn't touch it either (the prop only updates
after blur, by which point local state already matches), and a Reset
does change it, forcing a remount with fresh drafts. Verified live via
a scratchpad Playwright script: renamed a freshly created profile,
blurred, and confirmed the input kept "Blog Posts" after the
save-and-refresh round trip rather than reverting.

`.profiles-view` follows the `.rules-view` scroll-container pattern
(`flex: 1; overflow-y: auto`) so the view scrolls correctly inside the
100vh flex app root — the plan's CSS block omitted `flex: 1`, which
would have made a tall card grid extend past the viewport.

107 vitest tests green, `tsc -b --noEmit` clean, `npm run build` clean.
Live check: 3 EN cards render (Standard/Marketing/Technical
Documentation) plus header PROFILE select showing the same set;
created "Blog", it appeared and became selected; renamed to
"Blog Posts" (survived blur); deleted it back to 3 cards; Standard
confirmed to show ↺ not ✕. Screenshots in the scratchpad
(`profiles-01-initial.png` … `profiles-04-after-delete.png`).

## 2026-07-05 — Rules page becomes the profile rule-selection editor (Task 13)
Commit: `a0bd0b3`

`rules/RulesView.tsx` now doubles as the editor for the selected
profile's rule selection instead of a read-only catalog dump. Added
pure helper `isRuleActive(profile, category, ruleId)` in
`profiles/profile.ts`, mirroring the backend's XOR: a rule is active
iff `(category not in categories_off) XOR (ruleId in
rule_exceptions)`. TDD'd first — appended the failing test to
`profile.test.ts` (9th test), confirmed the `TypeError: isRuleActive
is not a function` failure, then implemented.

RulesView now reads `profiles`/`profileId` from the store, shows a
`m.editingRulesFor(name, language)` banner under the header when a
profile is selected, adds a checkbox to each category `<h3>` that
toggles `categories_off` for the whole category *and clears that
category's exceptions* (fresh start on re-toggle, per spec), and a
per-rule switch on each `RuleCard` that flips `rule_exceptions`
membership. Both write through immediately via `updateProfile` (full
payload, all profile fields carried over unchanged except the one
being patched) and update the store via `setProfiles`. Inactive rule
cards get `.rule-inactive` (`opacity: 0.45`); no profile selected ⇒
checkboxes disabled and all rules render as active (matches the
"Standard fallback" UX elsewhere).

108 vitest tests green (added 1), `tsc -b --noEmit` clean, `npm run
build` clean. Live check via scratchpad Playwright script against the
running dev servers: opened Rules with EN/Standard, saw the banner
"Editing rules for: Standard (English)"; unchecked the `style`
category → all 5 style cards dimmed and `GET /api/profiles?language=en`
showed `categories_off: ["style"]`; re-checked one style rule's own
switch → that card undimmed alone and `rule_exceptions:
["style.exclamations"]` appeared (XOR: off + exception = active);
re-checked the category → exceptions cleared and all style cards
active again. Confirmed the Standard profile ended back at
`categories_off: []`, `rule_exceptions: []` (its original clean
state). One snag during verification: Playwright's `.check()`/
`.uncheck()` assert the DOM `checked` attribute flips synchronously
after the click, but here it only flips once the PUT round-trip
resolves and the store re-renders — switched to plain `.click()` with
an explicit wait. Screenshot of the dimmed state in the scratchpad
(`task13-02-style-off-dimmed.png`).

## 2026-07-05 — Checking profiles: feature complete
Commits: `909d18c`..`bbcfe58` (26 commits, spec `6f97627`+amendments, plan `96c0a95`+syncs)

Language-specific checking profiles landed end to end, executed via
subagent-driven development (fresh implementer per plan task, two-stage
spec + quality review each, fix loops on findings). A profile bundles
rule selection (category toggles XOR per-rule exceptions), terminology
domains (multi-select, union at check time with cross-domain overlap
dedup), LLM provider/model, extra LLM instructions (injected after the
JSON contract in check/suggest/rewrite prompts), and a per-profile
example text. Standard profiles are seeded per language (editable, not
deletable, resettable); Marketing and Technical Documentation examples
are seeded for EN/DE/JA behind `seed_example_profiles` with a marker
table so deletions stick. The check API stays profile-agnostic
(`domain_ids`, `rule_config`, `llm_instructions`); the frontend resolves
profile + ephemeral header overrides (computed dirty ✱ with save/reset).
The rules page is the profile's rule editor (write-through); the new
Profiles view manages the rest. The per-language demo endpoint is gone —
the Load-example button reads the selected profile.

Review loops caught and fixed: a seeding crash loop on name collisions,
missing cross-domain finding dedup, a vacuous rule_config test, an
isProfileDirty superset-mutation test gap, a React-StrictMode bug that
silently overwrote persisted header settings on every dev reload, and
error-handling gaps in both editing views. Backend 235 / frontend 108
tests green; full Playwright e2e pass (8/8) with state restoration.

Known follow-ups (non-blocking): profile/selector changes don't trigger
an auto re-check (pre-existing behavior — click Check or type);
DomainMultiSelect a11y polish (aria-expanded, Esc); possible future
migration of the store into slices.

## 2026-07-05 — Domain multi-select menu restyled
Commit: `ed1212c`

The dropdown's rows inherited the header label styling (uppercase,
letter-spacing, stacked column) through the CSS cascade — the checkbox
floated above ALL-CAPS text. The menu rows now explicitly reset to a
classic list-box: checkbox left, normal-case text, accent hover/checked
highlight. Verified live (computed styles + screenshot). Search and
select-all from the reference design were deliberately skipped — domain
lists here have two or three entries.

## 2026-07-05 — Profile dirty actions: SVG icons, stable alignment
Commit: `cf02ca2`

The 💾/↩ emoji buttons rendered as flex children of the header's column
label, wrapping under the profile select and knocking it out of line
with the other selectors. Replaced with stroke-outline SVG icons
(feather-style floppy and rotate-ccw) absolutely positioned to the
LEFT of the select — out of the flow, so the selector stays put when
the dirty state appears. One subtlety: the select carries a negative
margin-left from the header label-alignment trick, so the icon anchor
mirrors that offset (right: calc(100% + 0.3rem + 4px)). Playwright-
verified: select position identical clean vs. dirty (dx=0), icons left
of and centered on the select, reset restores the clean state.

## 2026-07-05 — Domain toggle: header label alignment
Commit: `1ddcdfa`

The multi-select toggle (a button, not a select) missed the header's
label-alignment trick — selects are pulled left by 0.3rem + 4px so the
label text aligns with the control's inner text. The toggle now gets
the same negative margin, padding matching the select inset, and
min-width: calc(100% + offset) with align-self: stretch on its wrapper,
so it is always at least as wide as its label regardless of locale.
Playwright-verified in en-US and de-DE: label offsets identical to the
language select (0.0px delta), toggle wider than the label in both.

## 2026-07-05 — Header selector gaps equalized
Commit: `4ca4e42`

Follow-up to the domain-toggle alignment: its min-width of
calc(100% + offset) double-counted the label-alignment offset, because
cross-axis stretch already widens the wrapper by the negative margin —
the toggle overflowed 8.8px into the gap before the LLM selector.
min-width: 100% is exactly right. Playwright-measured: all four
selector gaps equal at 8.8px (spread 0.0) with a wide domain selection
in de-DE.

## 2026-07-05 — Profiles view: stacked cards, two-column interior
Commit: `e4bb327`

Per Markus's design: the profile boxes leave the auto-fill grid for a
strict one-per-row stack. Inside each card a two-column grid: the name
field spans only the first column (delete/reset beside it); domains and
the example text fill the left column, the LLM provider/model/
instructions the right — starting below the title row. Textareas grew
to 0.95rem with more rows; below 900px the card collapses to one
column. Playwright-verified geometry (stacking, half-width title,
right column below the title line, columns side by side) + screenshot.

## 2026-07-05 — Profile cards: bold labels, aligned text boxes
Commit: `f489818`

The two per-column stacks couldn't guarantee the example/instructions
boxes start at the same height, so the card interior became one shared
2x2 grid (domain | LLM+model, example | instructions) — grid rows make
the alignment structural rather than tuned. Labels are bold with an
explicit weight reset on selects/textareas (they inherit); the domain
listbox stretches to fill row one. Playwright-measured: label and
textarea-top y-deltas 0.0, weights 600/400.

## 2026-07-05 — README: profiles section + refreshed screenshots
Commit: `97b3e4d`

All four README screenshots regenerated via the extended capture script
(now also persists the Product docs domain into the EN Standard profile
before the editor shot — the Example button no longer auto-selects a
domain — and captures the new Profiles tab). Added a "Checking
profiles" section between the checking-phases and rule-catalog
sections; updated the editor blurb (example text comes from the
profile), the rules section (profile rule editing), the config
highlights, and config.example.yaml (seed_example_profiles).

## 2026-07-06 — Developer documentation: architecture docs
Commit: `72bc000`

Two comprehensive developer documents written from a fresh read of the
code: docs/backend-architecture.md (module map, the Finding contract,
app assembly via create_app/app.state, the check-job flow with SSE
replay semantics, the YAML rule engine incl. RuleConfig XOR, the NLP
registry, terminology matching incl. CJK paths, the LLM provider layer
with the anchoring and vetting gates, checking profiles, API surface,
testing conventions) and docs/frontend-architecture.md (store slices
and cache migration, the CodeMirror findingsField as source of truth
for spans, the debounce/staleness/supersede checking lifecycle, finding
equivalence across checks, profile apply/dirty semantics, i18n, API
client, testing). The README Development section gained an
"Architecture" subsection introducing the shared Finding contract and
linking both documents.

## 2026-07-06 — Design: language-routed model configuration

Commit: `9c90b4d`

Turned the design sketch in `docs/model-recommendations.md` § 5 into an
approved spec (`docs/superpowers/specs/2026-07-06-language-routed-models-design.md`),
settled with Markus:

- **Phase 1 — provider registry:** `extra_providers` map in `config.yaml`
  for OpenAI-compatible vendors (DeepSeek, Qwen, OpenRouter, …); env key
  derived from the entry name; factory + discovery generalized; no UI change.
- **Phase 2 — quality tiers:** routing table (language × tier → provider,
  model) with code-shipped defaults from the recommendations doc; new
  `GET /api/routing` with per-tier availability; profiles and the header
  become tier-first, with a pinned provider+model escape hatch in a
  collapsed "Advanced" panel (pin wins over tier; both-null keeps today's
  "no opinion" semantics, so existing rows behave identically).
- Explicitly no silent degradation (unavailable tiers greyed out with
  reason; LLM check skipped with an explanatory status), no OpenRouter
  failover (out of scope), fixed four-tier set.
- Check API unchanged; the frontend resolves tier → concrete pair
  (new `checking/routing.ts`), consistent with client-side profile
  resolution.

## 2026-07-06 — Provider registry (phase 1 of language-routed models)

Commits: `62b3597` (config), `84d7055` (factory), `d4708bb` (providers API),
`b9ac3f4` + `7528e1c` (docs)

Implemented phase 1 of
`docs/superpowers/specs/2026-07-06-language-routed-models-design.md` via
subagent-driven development (per-task spec + quality reviews, final
whole-feature review): `providers.extra_providers` in `config.yaml` defines
additional OpenAI-compatible providers (DeepSeek, Qwen, OpenRouter, …) as
first-class named entries — validated names (env key `<NAME>_API_KEY` derived
from the entry name, no collisions with built-ins, fail-fast on load),
constructed generically by the provider factory, listed by
`GET /api/providers` with live model discovery. Zero frontend changes: extras
render generically in the header dropdown. E2E-verified both availability
paths (no key → unavailable with default model; key + live OpenAI-compat
endpoint → available with discovered models). Docs updated:
`config.example.yaml`, `backend-architecture.md`, README provider table,
`model-recommendations.md` § 1/§ 3 (the "repoint a slot" workaround is
replaced by the registry). Full suite: 245 passed.

## 2026-07-06 — Fix: duplicate model ids from OpenAI-compat discovery

Commit: `6af041b`

Mistral's `/v1/models` returns some ids twice (72 entries, 61 unique);
`OpenAICompatProvider.list_models` passed them through, and the duplicate
React keys broke the model dropdown's reconciliation — stale `<option>`s
accumulated across provider switches, so selecting `claude` showed piles of
mistral models. Fixed at the source: `list_models` now dedupes (set before
sort) for openai/mistral/extras alike, with a regression test. E2E-verified
against the live Mistral API (61 unique). Also relevant for operators:
Gemini discovery prefixes ids with `models/`, so a configured
`default_model` must use that prefix or it is replaced by the first
discovered model; `exclude_model_fragments` tames Gemini/Qwen non-chat
listings.

## 2026-07-06 — Claude live model discovery

Commit: `c610cd4`

The `claude` provider entry was the only one without live discovery (static
`[anthropic_model]`). `ClaudeProvider.list_models()` now queries Anthropic
`GET /v1/models` via the SDK (newest-first order preserved so the best
default surfaces on top), and `_claude_entry` discovers with the shared 5 s
timeout, falling back to the configured model on failure — same semantics as
openai/mistral/extras. TDD (stub-client unit test + two API tests with
patched discovery); E2E-verified against the live API: 10 models, configured
default `claude-sonnet-5` preserved. Docs updated (backend-architecture
discovery paragraph, README provider table, model-recommendations § 1).

## 2026-07-06 — Fix: LLM findings swallowed by overlap dedup

Commit: `1dc3d99`

Markus reported no LLM findings on the example texts for any
language/model. Stage-by-stage instrumentation showed the pipeline healthy
(FR/claude: 9 candidates parsed, 9/9 anchored, 9/9 vetted) — then
`drop_overlapping` discarded all of them: any overlap with any fast finding
counted as a duplicate, so whole-sentence rule spans (`clarity.phrase-longue`
etc.) shadowed every LLM finding inside them, and the example texts are
rule-saturated by design. Replaced with `drop_duplicates`: drop only on
overlap with a same-category finding, or when both flag substantially the
same span (overlap ≥ half the combined extent) in any category. Terminology
cross-domain dedup (same category throughout) is unaffected. Before/after on
the Standard example texts — FR/claude: 0 → 3, EN/claude: 2 → 5,
EN/ollama(mistral-nemo): 2 → 3 LLM findings; genuine duplicates (e.g. LLM
re-flagging `Malgré que`, clichés, weasel words) still dropped.

## 2026-07-06 — Fix: click-to-select shadowed by whole-sentence findings

Commit: `7259158`

Clicking any short finding inside a sentence flagged by
`clarity.phrase-longue` always jumped the sidebar to the sentence-length
card: the editor click handler took the *first* array hit containing the
position. New pure helper `findingIdAt` in `editor/findings.ts` (TDD, 4
tests): the smallest finding under the click wins, and when the currently
selected finding is part of the stack the next-larger one is chosen — so
repeated clicks cycle outward and the sentence finding remains reachable.
Frontend suite 112 passed; lint/build clean. Architecture doc updated.

## 2026-07-06 — Quality tiers with language routing (phase 2)

Commits: `4388010` (routing config), `81d682e`+`b38d0cf` (routing API),
`cdbb543` (profile llm_tier), `9ec568a` (store), `8ed8ac8` (i18n),
`745f43c` (resolution), `d629979`+`f025219` (header), `0bb383e`
(profile semantics/UI + PUT tightening), `19aa8f4`+`fef19d9` (docs)

Implemented phase 2 of
`docs/superpowers/specs/2026-07-06-language-routed-models-design.md` via
subagent-driven development (per-task spec + quality reviews with four fix
loops, final whole-feature review): a `routing` config section with
code-shipped per-language defaults (per-language override, fail-fast
validation), `GET /api/routing` with bounded per-tier availability checks
and human-readable reasons, a nullable `llm_tier` profile column
(pin > tier > no-opinion; idempotent migration; existing rows unchanged;
fresh seeds tier=balanced), client-side `resolveModel` (the check API is
untouched), the tier-first header `LlmSelector` and ProfilesView tier chips
with collapsed Advanced pin panels, mode-aware apply/dirty/save semantics,
seven-locale i18n, a persisted-store v0→v1 migration keeping pre-tier users
pinned, and `ProfileUpdate.llm_tier` made required once all senders carried
it. No silent degradation: unavailable tiers grey out with the reason and
an unresolvable tier skips the LLM check explicitly while fast checkers
still run. E2E-verified: fresh-DB seeding/validation, the live routing
table fully available with real keys, and a DE check through the
tier-resolved mistral pair (10 rule + 4 LLM findings). Suites: backend 265,
frontend 127, build clean.

## 2026-07-06 — Fix: header Advanced panel closes on outside click

Commit: `80eb747`

Markus found the header's Advanced popover (LlmSelector) stayed open on
outside clicks — native `<details>` behavior that reads as broken for an
overlay. Converted to the controlled popover pattern DomainMultiSelect
already uses (useState + outside-mousedown listener + toggle button with
aria-expanded); the ProfilesView card keeps its inline `<details>` (static
layout). Frontend suite 127 passed, lint/build clean.

## 2026-07-07 — Fix: Advanced panel shows the resolved pair, one-click pin

Commit: `bce40da`

Markus found that in tier mode the header's Advanced panel displayed the
stale last-pinned provider/model instead of the tier's resolved pair, with
no way to pin the displayed values (native selects fire no change event
for re-choosing the shown option). The panel now displays what a check
would actually use; changing the model pins the displayed provider (new
atomic `setPinned` store action, tested); a localized "Pin this model"
button adopts the displayed pair and closes the panel; a resolved model
missing from the discovered model list is prepended to keep the controlled
select honest. Frontend 128 tests, lint/build clean; architecture doc
updated. Follow-up `d0f95c9`: the pin action became a stylized
icon-button (matching the save/reset icons) with "Pin this model" as hover
text.

## 2026-07-07 — Fix: profile cards mirror the header's resolved-model display

Commit: `cafd9c4`

Markus spotted that the header showed the tier's resolved model but the
ProfilesView cards did not (and their Advanced panels showed blank selects
for tier-mode profiles). New pure helper `resolveProfileModel` in
`profiles/profile.ts` (pin > tier > no-opinion, resolved per the profile's
language; 4 tests): the card now shows the same resolved caption as the
header, its Advanced panel displays the resolved pair, model changes pin
the displayed provider, and the pin icon-button adopts the displayed pair
into the profile (card writes are immediate profile saves, unlike the
header's ephemeral override — intentional). Frontend 132 tests, lint/build
clean; architecture doc updated.

## 2026-07-07 — Header layout: aligned LLM selector, gear-icon advanced toggle

Commit: `8b30928`

Markus flagged the untidy header: the LLM selector's caption and Advanced
label made it taller than its siblings, and the pin icon floated
misaligned. Now the LLM select sits on the same row as the other selectors
with a gear icon-button to its right (hover "Advanced model selection",
localized in seven locales) opening the advanced popover; the resolved
caption is absolutely positioned below the select — the header reserves
bottom padding for it, so the selector never moves when it appears; pin
and selects are bottom-aligned in both advanced panels. Verified with
Playwright screenshots against a production preview build (dev-server
transforms were stale again — its file watcher is unreliable). Frontend
132 tests, lint/build clean. Follow-up `29b17a6`: pin/gear icons flex-centered
on their neighboring selects with the popover's 8px gap (screenshot-verified). Follow-up `1701c87`: the caption padding had decentered
branding/tabs/Check — back to symmetric padding with min-height 68px, so
everything centers and the caption still fits (screenshot-verified).

## 2026-07-07 — README screenshots refreshed for the tier-first UI

Commit: `cfdf9ac`

Regenerated all four README screenshots against the restarted dev servers:
the header now shows the tier selector with gear icon and resolved caption;
the profiles shot captures both modes (Standard on the Balanced tier,
Marketing pinned with the pinned-note); the editor shot shows LLM findings
alongside rule findings post-dedup-fix.

## 2026-07-07 — Header controls aligned on one center line

Commit: `16da706`

Close inspection of the screenshots showed the header controls drifting off
a shared center line: the labeled selector columns were centered as blocks
(dropping the selects ~6px below the unlabeled auto checkbox and Check
button), and the domain toggle — a styled `<button>` — came out shorter
than the native selects, more so in Chromium than WebKit. All header
controls now share an explicit `--control-h: 26px` and the row is
bottom-aligned, so equal bottoms give identical center lines regardless of
engine; the gear/pin icon boxes and the Check button adopt the same height.
The whole block is lifted 6px so the control row sits optically on the
tab-button line and the resolved-model caption clears the header divider.
Verified numerically via Playwright bounding boxes (all controls at
center y=33.3 vs tabs 33.5) and visually against a production preview;
README screenshots regenerated.

## 2026-07-07 — Rule examples backfilled and made mandatory

Commit: `9660c81`

Backfilled `examples:` (bad/good sentences) into the 48 rule files that
lacked them — `en/style/weasel-words.yml` already had one, so all 49 rules
now self-document with trigger/clean sentence pairs. Ran
`tests/test_rule_examples.py` against the full catalog (99 tests: 49 rules
x bad/good + the catalog-loads check) — every proven sentence from
`test_starter_rules.py` worked first try, no adjustments needed. Then
flipped `RuleSpec.examples` from `RuleExamples | None = None` to a required
field in `app/checkers/rules/loader.py` (also moved the field declaration
up next to `pack`, before the pack-slug validator, per review), so a rule
file without an `examples:` block now fails to load with a reported
`RuleError` instead of loading silently. `test_rule_examples.py` no longer
filters `RULES` by `spec.examples is not None` — it's just
`ENGINE.list_rules()` now. Inline rule YAML snippets in
`test_rule_engine.py` (and the `_engine_with_two_rules` helper, which wrote
files directly rather than through `write_rule`) get an auto-appended stub
`examples:` block when they don't already have one, so unit tests for the
engine mechanics don't need to invent sentences that don't relate to what
they're testing. Added `test_rule_without_examples_is_reported` as a
regression test for the new required-field behavior. Full suite: 368
passed.

## 2026-07-07 — Rules API exposes pack, examples, and discovered packs

Commit: `40d6497`

Task 4 of the use-case-packs plan. `RuleInfo` (`backend/app/api/rules.py`) gained
`pack: str | None` and `examples: dict[str, list[str]]`, populated in `_rule_info`
from `rule.spec.pack` and `rule.spec.examples.model_dump()`. `_payload` now also
returns a top-level `packs` key: `sorted({rule.spec.pack for rule in rules if
rule.spec.pack})`, computed from the same (possibly language-filtered) rule list
used for `rules`, so `GET /api/rules?language=en` and the unfiltered endpoint each
report only the packs actually present in their result. All shipped rules still
have `pack=None`, so `packs` is `[]` today — EN pack rules land in a later task.
Added `test_rules_carry_pack_examples_and_packs_index` to
`backend/tests/test_rules_api.py` (TDD: confirmed it failed with `KeyError: 'pack'`
before the implementation). Full suite: 369 passed.

## 2026-07-07 — Profiles carry packs_on

Commit: `df0729b`

Task 5 of the use-case-packs plan. Added a `packs_on TEXT NOT NULL DEFAULT '[]'`
column to `backend/app/services/profiles.py` (`_SCHEMA`, `_migrate` guard mirroring
`llm_tier`, `Profile.packs_on`, `create_profile`/`update_profile` plumbing), exposed
it on `ProfileCreate`/`ProfileUpdate` in `backend/app/api/profiles.py`, and added it
to `standard_defaults` in `backend/app/services/seed_profiles.py`. The check API
already passed `RuleConfig.packs_on` through untouched, so
`test_check_accepts_packs_on` only pins that contract. Full suite: 373 passed.

## 2026-07-07 — Seed Marketing/TechDoc profiles with packs_on, add Blog for EN/DE

Commit: `30ae4df`

Task 6 of the use-case-packs plan. `seed_profiles.py` now sets `packs_on=
["marketing"]` / `["techdocs"]` on the seeded Marketing / Technical Documentation
examples, and seeds a new "Blog" example (`packs_on=["blog"]`) for EN/DE only
(`BLOG_LANGUAGES`), backed by new `demos/en-blog.txt` / `de-blog.txt`. Appended
one extra sentence each to the EN/DE marketing and techdoc demo files so the
still-unwritten pack rules will have something to trigger on later — packs with
no rules yet are a no-op, so this ships safely ahead of the rules themselves.
Adapted `test_create_update_delete_profile` in `test_profiles_api.py`, which
previously created a profile named "Blog" for EN and now collides with the
seeded example; renamed it to "Notes". Full suite: 374 passed.

## 2026-07-07 — 18 new English rules + greedy LONGEST matching

Commit: `3c9140a`

Task 7 of the use-case-packs plan. Added a TDD regression
(`test_quantified_pattern_yields_longest_match_only` in
`backend/tests/test_nlp_rules.py`) proving a `{4,}`-quantified `token_pattern`
produced three overlapping spans instead of one; fixed by registering the
spaCy `Matcher` with `greedy="LONGEST"` in
`backend/app/checkers/rules/checks/token_pattern.py`. Added 18 EN rule files:
4 grammar + 3 style + 2 clarity general rules, plus 9 pack rules (4
`marketing`, 4 `techdocs`, 1 `blog`) under `backend/rules/en/`. All 58
parametrized `test_rule_examples.py` cases (29 EN rules x bad/good) passed
without needing any pattern/example adjustment. Strengthened
`test_rules_carry_pack_examples_and_packs_index` in `test_rules_api.py` to
assert `payload["packs"] == ["blog", "marketing", "techdocs"]` now that real
pack rules exist. Full suite: 411 passed.

## 2026-07-07 — Task 7 review fixes: could-of lookahead guard, noun-string limitation note

Commit: `39c8c85`

Review follow-up to Task 7. `grammar/could-of.yml` swap keys now carry
`(?!\s+(?:course|necessity))` so "could of course" / "must of necessity" no
longer trigger the ERROR-level autofix (lookahead verified to survive the
engine's `\b(?:KEY)\b` wrapping; pinned by two new good examples). For
`clarity/noun-string.yml`, a dependency-informed candidate (`{DEP: compound,
OP: "{3,}"}` + head noun) was probed against the engine and did not remove the
"The user profile stores preferences." false positive — the "stores" NOUN
mistag cascades into the parse as `compound` — so the POS-based pattern stays,
with the limitation documented in the file comment and good examples left
honest. Full suite: 411 passed.

## 2026-07-07 — 17 new German rules (general + marketing/techdocs/blog packs)

Commit: `9676c34`

Task 8 of the use-case-packs plan. Added 17 DE rule files under
`backend/rules/de/`: 5 grammar (`das-dass`, `seit-seid`, `wie-als`,
`deppenapostroph`, `beliebte-fehler`), 5 general style/clarity
(`funktionsverbgefuege`, `amtsdeutsch`, `doppelmoppel`, `genitivkette`,
`verbklammer`), plus 7 pack rules (2 `marketing`: `superlativ-inflation`,
`hype-anglizismen`; 4 `techdocs`: `man-konstruktion`,
`futur-in-anleitungen`, `bitte-in-anleitungen`, `e-mail-schreibung`; 1
`blog`: `floskel-einstieg`). All 50 parametrized `test_rule_examples.py`
cases (25 DE rules x bad/good) passed with no pattern or example
adjustments needed — parses were checked against `de_core_news_sm` for the
flagged trouble spots (das-dass's `hoffe`→`hoffen` lemma on the
ungrammatical sentence, `wie-als`'s `Degree=Cmp` on `schneller`,
`funktionsverbgefuege`'s `erfolgt`→`erfolgen`, `verbklammer`'s 13-token gap
to the `PTKVZ` "vor", `futur-in-anleitungen`'s `Mood=Ind|Tense=Pres` on
`wird`) and all matched as designed. Two false-positive guards ("Wir
führen die Änderungen jetzt durch." and "Die Zeitung erschien gestern.")
produced no findings through the real engine with all packs on. Full
suite: 445 passed (the plan's "~461" was an estimate of the pre-existing
count, which was actually 395, not 411).

## 2026-07-07 — Task 8 review fixes: seit-seid/deppenapostroph precision, das-dass leak

Commit: `cc44ee8`

Review follow-up to Task 8. `grammar/seit-seid.yml` dropped the always-wrong
`wir` alternation and added a capitalized-noun lookahead guard against the
possessive reading („Seit ihr Vertrag läuft …?" now clean, verified through
the engine). `grammar/deppenapostroph.yml` now requires a capitalized stem
and stoplists common verb contractions (geht's/war's/Gibt's clean; Anna's
and Peter's still fire; McDonald's remains a documented residual FP).
`grammar/das-dass.yml` stoplists indefinite pronouns („das eine/alles") that
POS=PRON let leak. Comment-only notes added to `clarity/genitivkette.yml`
(deliberate strictness) and `style/funktionsverbgefuege.yml` (literal
„treffen" FP); `style/e-mail-schreibung.yml` message switched from Duzen to
Siezen. All 12 review probes matched expectations; catalog 50 passed, full
suite 445 passed.

## 2026-07-07 — Deppenapostroph stoplist extended (reviewer follow-up)

Commit: `443e9f2`

Added Stimmt/Klappt/Passt and the conjunctions Wenn/Ob/Sobald/Solang/Weil to
the `grammar/deppenapostroph.yml` contraction stoplist; „Stimmt's?",
„Klappt's morgen?" and „Wenn's regnet …" verified clean through the engine
while „Anna's Laden" still fires. Catalog 50 passed, full suite 445 passed.

## 2026-07-07 — Task 9: frontend carries packs_on (types, activation, save payloads)

Commit: `ac6768a`

TDD per the implementation plan. `types.ts`: `RuleInfo` gained `pack: string
| null` and `examples: { bad, good }`; `Profile` gained `packs_on: string[]`.
`api/client.ts`: `RuleConfig` gained `packs_on`, `RulesResponse` gained
`packs: string[]`. `profiles/profile.ts`: `effectiveRuleConfig` now forwards
`packs_on`; `isRuleActive` takes a mandatory 4th `pack: string | null` arg and
gates the XOR on `packs_on.includes(pack)` when the rule belongs to a pack
(mirrors the backend's `(pack in packs_on AND category on) XOR exception`).
Every PUT/POST sender updated to carry `packs_on`: `ProfilesView.tsx`
(`create()` and `save()`), `header/ProfileSelector.tsx` (`saveOverrides()`),
`rules/RulesView.tsx` (`saveRuleSelection()`, plus its `isRuleActive` call
site now passes `rule.pack`). `rules/catalog.test.ts`'s `RuleInfo` test
fixture (not named in the plan, but caught by `tsc`) got `pack: null` and
`examples: { bad: [], good: [] }` defaults. Added the plan's
`pack-aware rule activation` describe block to `profile.test.ts` plus
`packs_on` fixture defaults in the existing `profile()`/`base` helpers.
`npx vitest run`: 17 files / 137 tests green. `npm run build` (the real type
gate) clean; `npm run lint` only pre-existing `react-hooks/exhaustive-deps`
warnings, unrelated to this change.

## 2026-07-07 — Task 10: rules view — pack sections + example rendering

Commit: `92711ec`

TDD per the implementation plan. `rules/catalog.ts` gained `splitByPack`
(and exported `PackSection`), separating general (non-packed) rules —
grouped by category as before — from one sorted section per pack, packs
themselves sorted alphabetically; `rules/catalog.test.ts` got the plan's
`splitByPack` describe block, adapted to the file's existing
`rule(overrides: Partial<RuleInfo>)` fixture builder rather than the
positional `rule(id, category, pack)` sketched in the plan. `types.ts`:
extracted the inline examples shape into exported `RuleExamples { bad:
string[]; good: string[] }`, used by `RuleInfo.examples`. `i18n/messages.ts`
gained `rulePacks`, `packName`, `packToggleTitle`, `exampleFlagged`,
`exampleNotFlagged`; all 7 locales implement them (title-casing fallback for
unknown pack slugs, curated names for marketing/techdocs/blog).
`rules/RulesView.tsx`: renders `splitByPack(response.rules).general`
exactly like the old category loop, then a `.rules-pack` section per pack
with a heading checkbox writing `packs_on` (via new `togglePack`, which
clears that pack's rules from `rule_exceptions` on toggle — same
fresh-start semantics as `toggleCategory`); `RuleCard` now renders
`rule.examples.bad`/`good` as "✗ Flags …" / "✓ Doesn't flag …" lines under
the existing detail summary. `App.css` gained `.rule-examples`,
`.rule-example(.bad/.good)`, `.rule-example-mark`, `.rule-badge.pack`
matching the existing `--text-dim`/`--accent-soft` idioms. `npx vitest run`:
17 files / 138 tests green (i18n completeness test included). `npm run
build` clean; `npm run lint` only the same pre-existing
`react-hooks/exhaustive-deps` warnings. Visual verification skipped per
plan (a later task captures screenshots).

## 2026-07-07 — Task 11: profile card — rule-pack chips

Commit: `55f873d`

`profiles/ProfilesView.tsx`: the top-level `ProfilesView` now fetches
`getRules(language).packs` into a `packs` state (re-fetched on language
change, empty on error) and passes it down as a new `packs` prop on
`ProfileCard`. `ProfileCard` renders a `.profile-card-packs` chip row —
reusing the `.tier-options`/`.tier-option` idiom from the LLM tier
selector but with `aria-pressed` (independent multi-select toggles, not a
radio group) — right after the LLM `<details>` advanced block, still
inside `.profile-card-llm` so it stays in the right-hand grid column and
doesn't disturb the row-1/row-2 alignment the surrounding grid comments
call out. Each chip toggles its slug in/out of `profile.packs_on` via the
existing `onSave` patch flow. The row only renders when `packs.length >
0`, so languages with no discovered packs show nothing extra.
`App.css`: added `.profile-card-packs` (margin-top 0.5rem) and
`.profile-card-packs .field-label` (block, margin-bottom 4px) next to the
existing profile-card rules. `npx vitest run`: 17 files / 138 tests green
(unchanged — no new test surface, this is pure UI wiring reusing already-
tested `packs_on`/`getRules` plumbing). `npm run build` clean.

## 2026-07-07 — Task 12: rule packs + self-documenting examples, feature capstone

Commits: `b6ac354`..`75d4c3e` (31 commits)

Feature complete: use-case **rule packs** and mandatory **self-documenting rule
examples**, across 11 implementation tasks plus this documentation pass.

**What shipped.** Rules can carry an optional `pack: <slug>` marking them as
use-case rules — off by default, active only for a profile with that pack
enabled. Activation for a pack rule is `(category on AND pack in packs_on) XOR
exception`; for a general rule (no pack) it stays the original `(category on)
XOR exception`. Pack slugs are free-form and discovered from whatever `pack:`
values appear in the rule files — `GET /api/rules?language=…` returns the
sorted set as a top-level `packs` key, so a new pack needs a YAML file, not a
code change. `RuleConfig.packs_on` is threaded through the engine, the
`profiles` table (its own JSON column, migrated in-place via `PRAGMA
table_info` + `ALTER TABLE`), the profiles API, and the frontend (types,
`isRuleActive`, every profile-saving `PUT`/`POST` sender). A consequential
semantic change: `RuleEngine.check(..., config=None)` now means *general rules
only* (an empty `packs_on` excludes every pack rule), not *every rule* as
before packs existed.

Every rule file now **requires** an `examples: {bad, good}` block — enforced
by the loader (a rule without one fails to load) and exercised by a
catalog-wide parametrized test (`backend/tests/test_rule_examples.py`): each
`bad` sentence must trigger the rule's own id, each `good` sentence must not.
The same examples render on the rule's card in the Rules view, so the catalog
documents and tests itself from one source of truth. `RuleInfo.examples` is
the typed `RuleExamples` pydantic model in the API, not a loose dict.

The catalog grew by 35 rules: 18 English (`negative-phrasing`, `noun-string`,
`based-off`, `could-of`, `dangling-participle`, `fewer-less`, `condescension`,
`double-negative`, `future-tense-instruction`, `hedging`, `hype-words`,
`latin-abbreviations`, `shouting-caps`, `third-person-user`,
`throat-clearing`, `unverifiable-claims`, `very-unique`, `weak-verb-adverb`)
and 17 German (`genitivkette`, `verbklammer`, `beliebte-fehler`, `das-dass`,
`deppenapostroph`, `seit-seid`, `wie-als`, `amtsdeutsch`,
`bitte-in-anleitungen`, `doppelmoppel`, `e-mail-schreibung`,
`floskel-einstieg`, `funktionsverbgefuege`, `futur-in-anleitungen`,
`hype-anglizismen`, `man-konstruktion`, `superlativ-inflation`), split across
three packs (`marketing`, `techdocs`, `blog`) plus general grammar/style/clarity
rules. `noun-string`'s `{POS: NOUN, OP: "{4,}"}` needed the `token_pattern`
`Matcher` switched to `greedy="LONGEST"` so a long noun run reports one
longest match instead of every overlapping sub-match — every other
`token_pattern` rule benefits from the same fix.

Seeding: the Marketing/Technical Documentation example profiles (EN/DE/JA)
now enable their matching packs (`packs_on: ["marketing"]` /
`["techdocs"]`), and EN/DE additionally seed a new **Blog** example profile
with the `blog` pack enabled.

Frontend: `rules/catalog.ts`'s `splitByPack` partitions the catalog into
general (category-grouped, as before) and per-pack sections; `RulesView.tsx`
renders a `.rules-pack` section per pack with its own toggle, and every
`RuleCard` renders its `bad`/`good` examples as "✗ Flags …" / "✓ Doesn't
flag …" lines. `ProfilesView.tsx`'s profile cards grew a row of pack chips,
discovered per language via `GET /api/rules?language=…` and labeled through
`packName()` (a curated map for known slugs, title-case fallback for new
ones).

**Documentation pass (this task).** `backend/rules/README.md`: intro now
explains the mandatory-examples/self-testing catalog and the free-form
`pack:` mechanism; EN/DE tables gained a Pack column and all 35 new rows with
filled-in *Demonstrates* entries; a new "Known heuristic limitations" section
records the deliberate false-positive/negative trade-offs in `noun-string`,
`dangling-participle`, `double-negative`, `weak-verb-adverb`,
`future-tense-instruction`, `shouting-caps`, `deppenapostroph`, and
`das-dass`. `docs/backend-architecture.md` and `docs/frontend-architecture.md`
were largely already up to date from the per-task notes; this pass
consolidated them and fixed one imprecision (the `_engine_with_two_rules` test
fixture appends its examples stub by hand, not via `write_rule()`), and made
explicit the `config=None` semantic change, the `packs_on` migration
mechanism, and the profile-card pack-chip/`packName` details that hadn't been
written down yet. The main `README.md` gained rule packs and self-documenting
examples to the Checking-profiles and Rule-catalog sections, updated the
Writing-rules walkthrough (mandatory `examples:`, optional `pack:`, `greedy`
LONGEST, six check types instead of the stale four-in-the-intro framing), and
noted the new Blog seed profile. `docs/superpowers/specs/2026-07-07-rule-packs-en-de-design.md`
gained an "Implementation notes (phase 1)" section recording ten deviations
from the original sketch (das-dass's verb-lemma gate, seit-seid's
question-form narrowing, could-of's course/necessity lookahead,
deppenapostroph's capitalized-stem + contraction stoplist, packs_on as its
own column, the flat packs index, the config=None semantic flip, greedy
LONGEST, superlativ-inflation's raw-stem approach, and the typed
`RuleExamples` API model).

**Verification.** `cd backend && uv run pytest -q` → 445 passed.
`cd frontend && npx vitest run` → 138 passed; `npm run build` clean; `npm run
lint` clean (only pre-existing `react-hooks/exhaustive-deps` warnings,
unrelated to this feature).

## 2026-07-07 — Task 1: CJK edge-aware boundary helper (`bounded_pattern`)

**Commits:** `eb3c8cd`, `f32b4e6`

**Why.** The upcoming Japanese rules were blocked: both the existence
(`tokens:`) and substitution checks wrap keys in `\b…\b`, and `\b` never
fires between two word characters — kana/kanji count as `\w` in Python's
`re`, so `\b一番最初\b` silently never matched mid-sentence
(「彼は一番最初に確認した。」 produced no finding).

**What.** Added `bounded_pattern(fragment)` to
`backend/app/checkers/rules/text.py`: it drops the `\b` on any side whose
edge character is CJK (Han incl. ext. A + compatibility, Hiragana,
Katakana, CJK punctuation, full-width forms via `_CJK_CHAR`) and keeps it
on Latin-edged sides, so existing EN/DE rules compile to byte-for-byte
identical patterns. Existence and substitution checks now use the helper;
`raw:` entries stay unwrapped as before. Review follow-up (`f32b4e6`):
empty tokens/swap keys previously passed load validation and then crashed
`bounded_pattern` with IndexError at check time, wiping all findings for
the document — the loader's `check_required_fields` now rejects empty
existence tokens/raw entries and empty substitution keys as RuleErrors at
load time. The metachar-edge limitation (a key like `(行か|読ま)せる`
literally starts with `(`, keeps its `\b`, and won't match after kana —
use `raw:` for such patterns) is documented in the helper's docstring
rather than special-cased.

**Verification.** TDD both rounds: 3 new CJK tests failed before the
helper (empty findings / ImportError), 2 empty-key tests failed before
the loader fix; all pass after. Full suite `cd backend && uv run pytest
tests/ -q` → 451 passed. `grep -rn '\\b(?:' app/` confirms no hardcoded
boundary wrapping remains outside the helper.


## 2026-07-07 — Task 8: Japanese rules + consistency check type, feature capstone

**Commits:** `eb3c8cd..62d06df` (12 commits on `main`)

**Spec/plan.** `docs/superpowers/specs/2026-07-07-ja-rules-consistency-design.md`,
`docs/superpowers/plans/2026-07-07-ja-rules-consistency.md`.

**What shipped, end to end.**

- **CJK edge-aware boundaries** (`bounded_pattern`, `backend/app/checkers/rules/text.py`):
  its own entry already exists above (Task 1: CJK edge-aware boundary helper,
  commits `eb3c8cd`/`f32b4e6`) — this task built the 17 new JA rules and the
  `consistency` check type on top of it rather than duplicating the writeup.
- **New `consistency` check type** (7th type, `backend/app/checkers/rules/checks/consistency.py`,
  schema in `loader.py`'s `VariantSpec`): document-scoped sentence classification
  into named `variants:` (pattern variants via spaCy `Matcher`, tried in
  declaration order as priority/tie-break, plus one optional `default: true`
  variant claiming predicate-ending sentences no pattern matched); `anchor: end`
  requires a match to end within 3 tokens of the sentence end after stripping
  trailing punctuation/symbols/particles; every sentence in a non-majority
  variant is flagged. Tests in `backend/tests/test_consistency.py`.
- **17 new JA rules** under `backend/rules/ja/`: grammar (`ranuki`, `ranuki-split`,
  `sa-ire`, `nijuu-keigo`, `nijuu-keigo-honorific`), clarity (`no-renzoku`),
  style (`wo-okonau`, `juufuku-hyougen`, `redundant-phrases`, `desu-masu` —
  the `consistency` reference example), and three use-case packs: `marketing`
  (`hype-words`, `unverifiable-claims`, `exclamation-inflation`), `techdocs`
  (`i-nuki`, `hedging`, `casual-contractions`), `blog` (`kotatsu-cliche`).
  JA now has 22 rules total (5 pre-existing + 17 new) across all three packs.
- **JA Blog profile** seeded (`BLOG_LANGUAGES` extended, JA seed instructions,
  `backend/demos/ja-blog.txt`); pack-triggering fodder appended to the
  `ja-marketing`/`ja-technical-documentation` demo texts.

**Review-driven precision fixes** (one line each, all already committed during
the feature, this task only documents them):
- `nijuu-keigo` is a curated `raw` list, not a token pattern, because the bare
  なる+られる shape also matches 「社長になられました」, a legitimate single 尊敬語.
- `juufuku-hyougen`'s まだ未定 key is narrowed to require a で/だ continuation so
  it can never fire inside 未定義 ("undefined").
- `unverifiable-claims` uses `raw` with negative lookaheads (`世界一(?![周流律時])`
  etc.) to dodge 世界一周/初期費用-style compound collisions.
- `desu-masu` matches surface forms, not lemmas, so plain-register 「くださった」
  (honorific past) doesn't get misread as the request-form ください polite marker.

**Documentation this task.** `backend/rules/README.md`: added a "Check type:
consistency" cookbook section (variant semantics, `anchor: end` window, default
variant, minority flagging, multi-sentence `bad:` requirement, standalone-quote
limitation) using `ja/style/desu-masu.yml` as the worked example; extended the
intro with the CJK-edge-awareness/metachar-limitation note (pointing at
`sa-ire.yml`'s alternation as the case that needs `raw:`); grew the JA catalog
table from 5 to 22 rows with a new Pack column; added a JA "Known heuristic
limitations" section (curated-list recall for ら抜き/さ入れ/二重敬語 and why ら抜き
needs two sibling rules, `desu-masu`'s standalone-quote register limitation,
hype/claim lists being precision-first and extendable, the まだ未定 で/だ
narrowing). `docs/backend-architecture.md`: added a `consistency` row and
paragraph to the check-type table (now seven types); verified the existing
CJK-boundary paragraph from the Task-1 review round (commits `dbe6586`,
`a0610fc`) is still accurate as written — no changes needed there. Fixed a
pre-existing typo a Task-7 reviewer flagged: `backend/demos/ja-technical-documentation.txt`
had どこかにに (double に) instead of どこかに; re-verified the demo still fires
its three techdocs rules (`style.i-nuki`, `style.hedging`,
`style.casual-contractions`) via the engine harness after the fix.

**Verification.** `cd backend && uv run pytest tests/ -q` → 503 passed.
Engine sanity: `RuleEngine(Path('rules')).errors` → `[]`; JA rule count → 22;
JA packs → `['blog', 'marketing', 'techdocs']`.

## 2026-07-07 — Task 1 (phase 3): French rules to parity with EN/DE/JA
Commit: `9cece7d`

Task 1 of a 6-task plan bringing FR/ES/IT/ZH up to the same rule-catalog depth
as EN/DE/JA. This task covers French only: 10 new rules, three pack demo
texts, fodder in the general FR demo, and a slimmer test file pinning
consistency-voting behavior.

**What shipped.**

- **10 new `rules/fr/` rules.** Grammar: `pleonasmes` (substitution swap map
  over fixed pléonasme strings — « au jour d'aujourd'hui », « voire même »,
  « comme par exemple », « puis ensuite », etc. — recall limited to those
  invariant forms since conjugated variants like « il est monté en haut »
  don't match a literal-string swap); `pallier-a` (token_pattern, bare
  `LEMMA: pallier` immediately before à/au/aux, no `POS` gate because
  `fr_core_news_sm` mistags the infinitive `ADJ` in « il faut pallier à … »
  while keeping the correct lemma — the homograph « palier », single l, has
  its own lemma and can't collide); `apres-que-subjonctif` (token_pattern,
  `MORPH: {IS_SUPERSET: [Mood=Sub]}` within an `{0,3}` wildcard of « après
  que/qu' », both apostrophe variants listed since the tokenizer keeps `qu'`
  fused either way); `tutoiement-vouvoiement` (the second `consistency`-type
  rule in the catalog, after JA's `desu-masu` — tu/te/toi/ton/ta/tes vs.
  vous/votre/vos, POS-gated to `{PRON, DET}` so the noun « ton » (tone)
  and other homographs don't misvote; informal declared first so it wins a
  tie). Style, three new packs: `marketing` (`hype-mots`,
  `affirmations-inverifiables` — framed around legal/challengeable-claim
  risk, `inflation-exclamation` via `raw: ["!{2,}"]`), `techdocs` (`hedging`,
  `langage-familier`), `blog` (`cliches-ouverture`).
- **Three FR demo texts** (`demos/fr-marketing.txt`, `fr-technical-documentation.txt`,
  `fr-blog.txt`), each engineered to trip its pack's rules plus at least one
  general grammar rule (`pallier-a` in both marketing and techdocs;
  `apres-que-subjonctif` in techdocs; `pleonasmes` in marketing and blog).
  The blog demo mixes register 2-vs-1 (two `tu` sentences, one `vous`
  sentence) so `tutoiement-vouvoiement` fires exactly once, on the minority
  `vous` sentence — verified live via the engine, not just by the catalog
  tests. Marketing and techdocs stay all-`vous`/no-`tu` so the consistency
  rule doesn't have two variants to vote and stays silent, confirmed the
  same way.
- **Fodder** appended to `demos/fr.txt`: one sentence exercising `pleonasmes`
  (three swap keys at once) and `pallier-a`; `tests/test_demo_texts.py`
  `EXPECTED[Language.FR]` grew by those two rule ids (the consistency rule
  is deliberately not added there, since a single fodder sentence can't
  produce two voting sentences).
- **`tests/test_register_consistency.py`** (new file): pins voting behavior
  the one-bad/one-good catalog example can't — minority-formal and
  minority-informal each flagged exactly once, a single vote staying silent
  (need ≥2 voting sentences), and a uniform-register document staying
  silent. Plus the two straightforward subjunctive-fires/indicative-clean
  cases for `apres-que-subjonctif`.
- **`rules/README.md`**: added a Pack column and 10 rows to the French
  catalog table, plus a "Known heuristic limitations" section mirroring the
  JA one (pléonasme literal-string recall, pallier-a's missing POS gate and
  why, the apres-que morphology window, tutoiement-vouvoiement's blindness
  to impersonal/plural vous).

No engine code touched — this was pure YAML + demos + tests, per the task's
binding constraint. `docs/backend-architecture.md` needed no changes (no new
check type; `consistency` was already documented from the JA task).

**Verification.** `cd backend && uv run pytest -q` → 529 passed (up from 503:
+16 catalog examples across 10 new rules with `bad`+`good` cases, +6 in
`test_register_consistency.py`, +2 `test_demo_texts.py`/`test_rule_examples.py`
net from the fodder and new demo assertions — exact split not individually
recomputed). Engine sanity via a live harness dump: `fr-marketing.txt` trips
`style.hype-mots`, `style.affirmations-inverifiables`,
`style.inflation-exclamation`, `grammar.pleonasmes`, `grammar.pallier-a`;
`fr-technical-documentation.txt` trips `style.hedging`,
`style.langage-familier`, `grammar.pallier-a`, `grammar.apres-que-subjonctif`
(plus incidental `style.voix-passive` hits from existing passive-voice
rule); `fr-blog.txt` trips `style.cliches-ouverture`, `grammar.pleonasmes`,
and `grammar.tutoiement-vouvoiement` exactly once on the `vous` sentence.
`grammar.tutoiement-vouvoiement` confirmed silent on `demos/fr.txt` and on
the marketing/techdocs demos.

**Review-driven precision fix** (commit `dd3179d`): the bare
`numéro 1`/`n° 1` tokens in `style.affirmations-inverifiables` over-fired on
ordinary French at warning level (addresses « au numéro 1 de la rue … »,
magazine issues, bus lines, « priorité numéro 1 »); replaced with the
qualified market-claim forms « numéro 1/n° 1 du marché » and « … mondial » —
the same qualification strategy as EN's `number one`/`#1` and JA's 業界No.1.
Added « Notre priorité numéro 1 est la sécurité. » as a good example, noted
the passé simple « pallia » recall gap in `pallier-a` (fr_core_news_sm does
not lemmatize it to « pallier » — accepted), and mirrored both in the README
limitations section. Verified all four FP probe sentences clean, the demo's
« est le numéro 1 du marché » still fires, and the full suite stays at 529
passed.

## 2026-07-07 — Task 2 (phase 3): Spanish rules to parity with EN/DE/FR/JA
Commit: `7c67242`

Task 2 of the 6-task phase-3 plan (Task 1, French, already merged). This task
covers Spanish only: 10 new rules, three pack demo texts, fodder in the
general ES demo, and ES cases appended to the shared consistency test file.

**What shipped.**

- **10 new `rules/es/` rules.** Grammar: `queismo` (substitution swap map —
  « me di cuenta que », « a pesar que », « estoy segur[oa] que », « no cabe
  duda que » — deliberately narrow so bare « seguro que », legitimate
  colloquial Spanish, never fires; complements the existing `dequeismo`,
  the opposite error). `haber-impersonal` (token_pattern, NLP: existential
  « habían muchos » is impersonal Spanish for « había muchos »; a `POS`
  gate on the following token — `DET`/`NUM`/`NOUN`, verified live against
  `es_core_news_sm` — keeps the auxiliary reading « habían comido » (next
  token `VERB`) from firing). `tuteo-ustedeo` (consistency, NLP: tú/te/tu/tus
  vs usted/ustedes register mixing, POS-gated `PRON`/`DET` variants; « su/sus »
  deliberately excluded from the formal vote as third-person-ambiguous).
  Style: `en-base-a` (RAE-recommended-form swap, « en base a » → « con base
  en » — coexists with the pre-existing `clarity.circunloquios`, which
  flags the same phrase as a circumlocution suggesting « según »; both fire
  together by design, different concerns). Packs: `marketing`
  (`palabras-hype`, `afirmaciones-inverificables` with market-claim-qualified
  digit forms so addresses/issue-numbers/« prioridad número 1 » stay clean —
  same precision decision as the FR sibling rule — and
  `inflacion-exclamacion` via `raw: ["[!¡]{2,}"]` catching both `!!` and
  `¡¡…!!`), `techdocs` (`hedging`, `coloquialismos`), `blog`
  (`cliches-apertura`).
- **Three ES demo texts** (`demos/es-marketing.txt`,
  `es-technical-documentation.txt`, `es-blog.txt`), each engineered to trip
  its pack's rules plus at least one general grammar rule (`queismo` in both
  marketing and techdocs; `haber-impersonal` in techdocs). The blog demo
  mixes register 2-vs-1 (two tú/te sentences, one usted sentence) so
  `tuteo-ustedeo` fires exactly once, on the minority usted sentence —
  verified live via the engine, not just by the catalog tests. Marketing and
  techdocs stay all-tú/no-usted so the consistency rule doesn't have two
  variants to vote and stays silent, confirmed the same way. One test-text
  gotcha found live: `es_core_news_sm` tags « Usted » as `PROPN` (not `PRON`)
  in some sentence positions (e.g. before « decide »), which silently drops
  the formal vote — worked around by picking verbs (« debe revisar »,
  « controla ») that keep « Usted » tagged `PRON`, confirmed with a live
  token dump rather than guessing.
- **Fodder** appended to `demos/es.txt`: one sentence exercising `queismo`,
  `haber-impersonal`, and `en-base-a` at once; `tests/test_demo_texts.py`
  `EXPECTED[Language.ES]` grew by those three rule ids (the consistency rule
  is deliberately not added there, since a single fodder sentence can't
  produce two voting sentences).
- **`tests/test_register_consistency.py`** (existing file from Task 1):
  appended `TestTuteoUstedeo` (minority-formal and minority-informal each
  flagged exactly once, single vote staying silent) and `TestHaberImpersonal`
  (existential plural fires, auxiliary reading stays clean) — no
  restructuring of the FR classes already there.
- **`rules/README.md`**: added a Pack column and 10 rows to the Spanish
  catalog table, plus a "Known heuristic limitations" section mirroring the
  French one (queísmo's deliberately narrow key list, haber-impersonal's
  POS gate and its verified live behavior, tuteo-ustedeo's blindness to
  ustedes-as-plural-tú and its su/sus exclusion, afirmaciones-inverificables'
  qualified digit forms, and the intentional double-coverage of « en base
  a » by two different rules).

No engine code touched — this was pure YAML + demos + tests, per the task's
binding constraint.

**Verification.** `cd backend && uv run pytest -q` → 554 passed. Engine
sanity via a live harness dump: `es-marketing.txt` trips `style.palabras-hype`,
`style.afirmaciones-inverificables`, `style.inflacion-exclamacion`,
`clarity.circunloquios`, `style.en-base-a`, `grammar.queismo`;
`es-technical-documentation.txt` trips `style.hedging`,
`style.coloquialismos`, `grammar.haber-impersonal`, `grammar.queismo`;
`es-blog.txt` trips `style.cliches-apertura` (×4) and
`grammar.tuteo-ustedeo` exactly once, on the usted sentence.
`grammar.tuteo-ustedeo` confirmed silent on `demos/es.txt` and on the
marketing/techdocs demos.

## 2026-07-07 — Task 3 (phase 3): Italian rules to parity with EN/DE/FR/ES/JA
Commit: `757a2f9`

Task 3 of the 6-task phase-3 plan (Tasks 1–2, French and Spanish, already
merged). This task covers Italian only: 10 new rules, three pack demo texts,
fodder in the general IT demo, and IT cases appended to the shared
consistency test file. `rules/it/` already held 7 pre-existing rules from an
earlier phase; this task added 10 more on top, bringing it to parity.

**What shipped.**

- **10 new `rules/it/` rules.** Grammar: `a-me-mi` (token_pattern, NLP —
  fixed 3-token `LOWER` match for pleonastic clitic doubling « a me mi
  piace »); `apostrofo-errato` (substitution — « qual'è »/« qual'era » never
  take an apostrophe, troncamento not elisione; « un pò » → « un po' »,
  elisione of « poco »; both straight `'` and typographic `’` apostrophes
  keyed since substitution matches raw text); `pleonasmi` (substitution swap
  map over fixed infinitive/3rd-person forms « entrare dentro », « uscire
  fuori », etc. — conjugated variants escape, an accepted recall limitation
  same as the FR/ES pleonasm rules); `tu-lei` (consistency, NLP: tu/ti/tuo…
  vs Lei/Le/La register mixing, informal variant POS-gated `PRON`/`DET`,
  formal variant gated on literal `TEXT: {IN: [Lei, Le, La]}` with
  `POS: {IN: [PRON, PROPN]}` — verified live against `it_core_news_sm`
  that « La ringrazio » tags La/PRON while « La casa » tags La/DET,
  correctly excluding the article; PROPN admitted per the ES precedent
  since small models occasionally mistag courtesy pronouns in mixed-register
  contexts, loss-free because of the literal TEXT gate). Packs: `marketing`
  (`parole-hype`, `affermazioni-inverificabili` with market-claim-qualified
  digit forms so addresses/issue-numbers/« priorità numero 1 » stay clean —
  same precision decision as the FR/ES sibling rules — and
  `inflazione-esclamativi` via `raw: ["!{2,}"]`), `techdocs` (`hedging`,
  `colloquialismi`), `blog` (`cliches-apertura`, with both apostrophe
  variants keyed in the « al giorno d['’]oggi » / « nell['’]era digitale »
  tokens).
- **Three IT demo texts** (`demos/it-marketing.txt`,
  `it-technical-documentation.txt`, `it-blog.txt`), each engineered to trip
  its pack's rules plus at least one general grammar rule
  (`apostrofo-errato` and `pleonasmi` in both marketing and techdocs). The
  blog demo mixes register 2-vs-1 (two tu/ti sentences, one Lei sentence) so
  `tu-lei` fires exactly once, on the minority Lei sentence — verified live
  via the engine, not just by the catalog tests. Marketing and techdocs stay
  all-informal/no-Lei so the consistency rule never gets two variants to vote
  and stays silent, confirmed the same way.
- **Fodder** appended to `demos/it.txt`: one sentence exercising `a-me-mi`,
  `apostrofo-errato`, and `pleonasmi` at once; `tests/test_demo_texts.py`
  `EXPECTED[Language.IT]` grew by those three rule ids (the consistency rule
  is deliberately not added there, since a single fodder sentence can't
  produce two voting sentences).
- **`tests/test_register_consistency.py`** (existing file from Task 1):
  appended `TestTuLei` (minority-formal and minority-informal each flagged
  exactly once, an article-only sentence pair not voting at all, and a
  single vote staying silent) — no restructuring of the FR/ES classes
  already there. All four passed against the live model on the first
  attempt; no test-text rework was needed.
- **`rules/README.md`**: added a Pack column to the pre-existing Italian
  table (the 7 legacy rows had none) and 10 new rows, plus a "Known
  heuristic limitations" section mirroring the French/Spanish ones
  (apostrofo-errato's dual-glyph keys, pleonasmi's fixed-form recall
  limitation, tu-lei's documented false-formal and enclitic blind spots,
  affermazioni-inverificabili's qualified digit forms).

No engine code touched — this was pure YAML + demos + tests, per the task's
binding constraint.

**Verification.** `cd backend && uv run pytest -q` → 578 passed. Engine
sanity via a live harness dump: `it-marketing.txt` trips `style.parole-hype`,
`style.inflazione-esclamativi`, `style.affermazioni-inverificabili`,
`grammar.apostrofo-errato`, `grammar.pleonasmi`;
`it-technical-documentation.txt` trips `style.hedging`,
`style.colloquialismi`, `grammar.apostrofo-errato`, `grammar.pleonasmi`;
`it-blog.txt` trips `style.cliches-apertura` (×3), `grammar.a-me-mi`, and
`grammar.tu-lei` exactly once, on the Lei sentence. `grammar.tu-lei`
confirmed silent on `demos/it.txt` and on the marketing/techdocs demos.

## 2026-07-07 — Task 4 (phase 3): Chinese rules to parity with EN/DE/FR/ES/IT/JA
Commit: `eb770a5`

Task 4 of the 6-task phase-3 plan (Tasks 1–3 — French, Spanish, Italian —
already merged). This task covers Chinese only: 10 new rules, three pack
demo texts, fodder in the general ZH demo, and ZH cases appended to the
shared consistency test file. `rules/zh/` already held 4 pre-existing rules
from an earlier phase; this task added 10 more on top, bringing it to
parity.

**What shipped.**

- **10 new `rules/zh/` rules.** Grammar: `de-di-de` (token_pattern, NLP —
  deliberately narrow `ADV + 的(TAG=DEV) + VERB` pattern, leaning on
  `zh_core_web_sm`'s own fine-grained tagging to distinguish adverbial 的
  (misused for 地, tag DEV) from adjectival 的 (tag DEC, never matches) —
  verified live: 慢慢的走过来了 → 慢慢/ADV 的/DEV 走/VERB fires; 美丽的花园
  → 的/DEC does not); `ni-nin` (consistency, NLP: 你/你们 vs 您 register
  mixing — plain `TEXT` matches, no POS gate, unlike the FR/ES/IT sibling
  rules which must disambiguate homographs; documented low-frequency edge
  case: 迷你 can be mis-segmented in some contexts into a standalone 你
  token, casting a spurious informal vote). Style: `dayue-zuoyou`
  (existence, `raw`
  regex catching doubled approximation « 大约/大概 … 左右 » within a
  10-char same-clause gap that excludes 。！？，；, and deliberately
  omitting bare 约 since it occurs inside 预约/合约/条约); `rongyu`
  (substitution swap map for redundant modifier+verb pairs like
  免费赠送→赠送, 涉及到→涉及). Packs: `marketing` (`xuanchuan-ci` empty
  hype words, `wufa-zhengshi` unverifiable superlatives framed around
  广告法 legal risk, `gantanhao-fanlan` via `raw: ["[！!]{2,}"]`),
  `techdocs` (`hedging` — word list plus a `可能(?!性)` lookahead so the
  legitimate noun 可能性 doesn't collide with the hedge 可能; `yuqi-ci` —
  casual sentence-final particles 啦/哦/呗/嘛 anchored to trailing
  punctuation via lookahead, with a lookbehind excluding 干嘛 and
  onomatopoeia 哗啦/呼啦), `blog` (`taoban-kaitou` boilerplate-opener
  phrase list).
- **Three ZH demo texts** (`demos/zh-marketing.txt`,
  `zh-technical-documentation.txt`, `zh-blog.txt`), each engineered to trip
  its pack's rules plus at least one general grammar/style rule. The
  techdocs demo mixes register 2-vs-1 (two 你-sentences, one 您-sentence)
  so `ni-nin` fires exactly once, on the minority 您-sentence — verified
  live via the engine, not just by the catalog tests. Marketing and blog
  stay single-register (no 你/您 mixing) so the consistency rule never
  gets two variants to vote and stays silent, confirmed the same way. The
  blog demo's original 悄悄的告诉大家 draft was swapped to 悄悄的说一句
  ahead of any live-model surprise, since 说 is unambiguously tagged VERB;
  in the event both `de-di-de` catalog examples and both blog-demo
  instances (慢慢的读, 悄悄的说) fired on the first attempt with no
  fallback needed.
- **Fodder** appended to `demos/zh.txt`: one sentence exercising
  `dayue-zuoyou` and `rongyu` at once; `tests/test_demo_texts.py`
  `EXPECTED[Language.ZH]` grew by those two rule ids (the consistency rule
  and `de-di-de` are deliberately not added there — a single fodder
  sentence can't produce two voting sentences, and the de-di-de fodder
  lives in zh-blog instead, per the task spec).
- **`tests/test_register_consistency.py`** (existing file from Task 1):
  appended `TestNiNin` (minority-formal and minority-informal each flagged
  exactly once, a 1-vs-1 tie resolving to the first-declared variant
  `informal` so 您 is flagged, and a single vote staying silent) — no
  restructuring of the FR/ES/IT classes already there. All four passed
  against the live model on the first attempt; no test-text rework was
  needed.
- **`rules/README.md`**: added a Pack column to the pre-existing Chinese
  table (the 4 legacy rows had none) and 10 new rows, plus a "Known
  heuristic limitations" section mirroring the French/Spanish/Italian ones
  (de-di-de's TAG-based precision subcase, ni-nin's simpler no-POS-gate
  design, dayue-zuoyou's bare-约 exclusion, hedging's 可能性 lookahead,
  yuqi-ci's punctuation-anchored lookbehind guards).

No engine code touched — this was pure YAML + demos + tests, per the task's
binding constraint.

**Verification.** `cd backend && uv run pytest -q` → 602 passed. Engine
sanity via a live harness dump: `zh-marketing.txt` trips `style.xuanchuan-ci`
(×4: 极致/颠覆/震撼/尖端), `style.wufa-zhengshi` (×2: 全网第一/史上最),
`style.gantanhao-fanlan` (×2), `style.rongyu` (×2: 免费赠送/提前预约),
`style.dayue-zuoyou`; `zh-technical-documentation.txt` trips `style.hedging`
(可能/大概/我觉得), `style.yuqi-ci` (啦/哦), `style.rongyu` (涉及到), and
`grammar.ni-nin` exactly once, on the 您-sentence; `zh-blog.txt` trips
`style.taoban-kaitou` (×3), `grammar.de-di-de` (×2: 慢慢的读/悄悄的说), and
`style.dayue-zuoyou`. `grammar.ni-nin` confirmed silent on `demos/zh.txt`
and on the marketing/blog demos.

## 2026-07-07 — Task 4 review fixes: 史上最/左右/可能 lookarounds, ni-nin edge-case docs
Commit: `5232db8`

Reviewer follow-up on the Chinese phase-3 rules (2 Important, 2 Minor), all
precision guards for raw-text collisions:

- **`style.wufa-zhengshi`**: 史上最 moved from `tokens` to
  `raw: ["(?<!历)史上最"]` — the bare token fired inside 历史上最… in
  ordinary factual historical prose (历史上最长的河流是尼罗河), which is
  not an advertising claim. New good example pins the fix. The marketing
  demo's 「是史上最受欢迎」 still fires (preceded by 是, not 历).
- **`style.dayue-zuoyou`**: trailing lookahead `左右(?![了着])` excludes
  the verb readings 左右了/左右着 ("influenced/sways"), which the
  approximation pattern hit after 大概 (大概是这些因素左右了结果). Residual
  bare-verb collision (左右大局) accepted and documented. The blog demo's
  「大约读两遍左右就能…」 still fires (左右 followed by 就).
- **`style.hedging`**: `可能(?!性)` widened to `(?<![不尽])可能(?!性)` —
  不可能 is an assertion and 尽可能 an intensifier, neither a hedge; 大概
  moved from `tokens` to `raw: ["大概(?![率念])"]` so 大概率 ("high
  probability", different morphology) no longer fires. Good examples added
  for both; the original bad example still fires on all three hedges.
- **Docs**: softened the "你/您 are unambiguous" claim in the README ZH
  limitations and the LOGBOOK Task 4 entry — 迷你 ("mini") can be
  mis-segmented in some contexts into a standalone 你 token
  (这款迷你相机), casting a spurious informal vote. Documented as a
  low-frequency edge case; the rule itself is unchanged.

**Verification.** `cd backend && uv run pytest -q` → 602 passed. Live
engine re-run confirmed all three pack demos unchanged in behavior:
zh-marketing still trips `wufa-zhengshi` ×2 (全网第一, 史上最) and
`dayue-zuoyou`; zh-blog still trips `dayue-zuoyou` on 「大约读两遍左右」;
zh-technical-documentation still trips `hedging` ×3 (可能/大概/我觉得) and
`ni-nin` exactly once.

## 2026-07-07 — Task 5: seed Marketing/TechDoc/Blog examples for all seven languages

`app/services/seed_profiles.py`'s `EXAMPLE_LANGUAGES` and `BLOG_LANGUAGES`
previously restricted the three example profiles (Marketing, Technical
Documentation, Blog) to EN/DE/JA even though the Phase 3 packs, rules, and
demo files for FR/ES/IT/ZH (Tasks 1-4) had already landed. Both constants
are now `set(Language)`, and `_MARKETING_INSTRUCTIONS`,
`_TECHDOC_INSTRUCTIONS`, `_BLOG_INSTRUCTIONS` gained FR/ES/IT/ZH entries
(one short audience/style-guidance sentence per language, matching the
existing EN/DE/JA tone). `example_text` for the new languages comes from
the existing `demos/{fr,es,it,zh}-{marketing,technical-documentation,blog}.txt`
files — no new demo content was needed.

TDD: extended `test_seed_pack_profiles` in `tests/test_profiles.py` with a
loop over FR/ES/IT/ZH asserting `packs_on`, non-empty `llm_instructions`,
and non-empty `example_text` for all three example profiles; confirmed it
failed with `KeyError: 'Marketing'` before the implementation change.

**Verification.** `cd backend && uv run pytest -q` → 602 passed.

## 2026-07-07 — Phase 3 complete: FR/ES/IT/ZH rule parity + consistency generalization

**Commits:** `9cece7d..a62ecb9` (13 commits on `main`)

**Spec/plan.** `docs/superpowers/specs/2026-07-07-fr-es-it-zh-rules-design.md`.

**What shipped, end to end.**

- **40 new rules**, 10 each across `rules/{fr,es,it,zh}/`: 3 general rules +
  1 address-register `consistency` rule (reusing the JA-introduced check
  type — `fr/grammar/tutoiement-vouvoiement.yml` tu/vous,
  `es/grammar/tuteo-ustedeo.yml` tú/usted, `it/grammar/tu-lei.yml` tu/Lei,
  `zh/grammar/ni-nin.yml` 你/您) + 3 marketing + 2 techdocs + 1 blog pack
  rule, per language. FR/ES/IT/ZH now sit at the same rule-catalog depth
  as EN/DE/JA, each shipping all three use-case packs.
- **12 new demo files** (`demos/{fr,es,it,zh}-{marketing,technical-documentation,blog}.txt`),
  each engineered to trip its pack's rules plus at least one general rule,
  and each pack demo's register mix verified live via the engine harness
  (blog demos mix 2-vs-1 so the new consistency rule fires exactly once on
  the minority sentence; marketing/techdocs stay single-register so it
  stays silent). Fodder sentences appended to the four standard demos
  (`demos/{fr,es,it,zh}.txt`) exercising the new general rules, with
  `tests/test_demo_texts.py` `EXPECTED` grown to match.
- **`tests/test_register_consistency.py`** (new): pins voting behavior for
  all four new consistency rules — minority-formal/minority-informal each
  flagged exactly once, a single vote staying silent, ties resolving to the
  first-declared variant (ZH).
- **Marketing/TechDoc/Blog example profiles seeded for all seven
  languages** (`app/services/seed_profiles.py`): `EXAMPLE_LANGUAGES` and
  `BLOG_LANGUAGES` were still hardcoded to EN/DE/JA after Tasks 1–4 landed
  the FR/ES/IT/ZH packs and demos; both are now `set(Language)`, with
  per-language marketing/techdoc/blog LLM instructions added for the four
  new languages.
- No engine code touched anywhere in Tasks 1–4 — pure YAML + demos + tests,
  per the plan's binding constraint; only Task 5 (profile seeding) touched
  Python.

**Review-driven precision fixes** (headline catches, all already committed
during the feature, this entry only consolidates them):
- **FR** (`dd3179d`): bare « numéro 1 »/« n° 1 » over-fired on ordinary
  French (addresses, magazine issues, « priorité numéro 1 »); qualified to
  the market-claim forms « … du marché »/« … mondial » only, mirroring EN's
  `number one`/`#1` and JA's 業界No.1 precedent.
- **ES** (`2fab113`): `tuteo-ustedeo`'s formal variant hardened to admit
  `PROPN` alongside `PRON` — `es_core_news_sm` occasionally mistags
  « Usted » as `PROPN` in exactly the mixed-register documents the rule
  targets, and the `LOWER` gate (usted/ustedes only) makes the addition
  loss-free; `clarity.circunloquios`'s message template had its `%s` slots
  inverted (labeled the replacement as the circumlocution) and was
  corrected to match the substitution convention; `es-blog.txt` gained a
  second general-rule trigger (queísmo) without disturbing the vote tally.
- **ZH** (`5232db8`): three raw-text collision guards added — `wufa-zhengshi`'s
  史上最 moved to a lookbehind `(?<!历)史上最` so it stops firing inside
  历史上最… historical prose; `dayue-zuoyou` gained a `左右(?![了着])`
  lookahead excluding the verb readings 左右了/左右着; `hedging`'s
  `可能`/`大概` entries gained `(?<![不尽])可能(?!性)` and `大概(?![率念])`
  lookarounds excluding 可能性/不可能/尽可能/大概率. Plus documentation of a
  low-frequency `ni-nin` edge case: 迷你 ("mini") can mis-segment into a
  standalone 你 token and cast a spurious informal vote.

**Documentation this phase.** `docs/backend-architecture.md`: the seeding
paragraph now says every language gets Marketing/TechDoc/Blog example
profiles (was EN/DE/JA-only); the `consistency` check-type paragraph now
notes it backs five rules across two script families (JA desu-masu plus
the four address-register rules); the pack-count sentence now says every
language ships three packs (was EN/DE-only). `backend/rules/README.md`:
French/Spanish/Italian/Chinese sections added (Pack column, catalog rows,
"Known heuristic limitations" sections matching the JA structure); the
pack-count and consistency-check-type intro sentences updated the same way
as the architecture doc; spot-checked ~8 rows against the final rule YAMLs
(ZH lookarounds, FR/ES qualified claim tokens, ES PROPN gate) — no
contradictions found.

**Verification.** `cd backend && uv run pytest -q` → 602 passed (final
count for the phase; individual tasks landed at 529/554/578/602 as
FR/ES/IT/ZH landed in turn, Task 5 added no new tests beyond extending
`test_seed_pack_profiles`).

## 2026-07-07 — UI: stable chip position while LLM status wraps
Commits: `a8398c2`

The LLM status label ("LLM checking… (12s · ↓ 76 tokens)") wraps to two lines
as it grows, and because it was a flex child of the findings header it pushed
the severity/source chips down and up again. Per the owner's choice, the label
is now absolutely positioned (right-aligned, max-width 65%, pointer-events
none) so the header height comes from the heading alone and a wrapped second
line visually overlays the chip row — an accepted, rare collision — instead of
moving it. CSS-only change; verified via frontend build.

## 2026-07-07 — Findings survive tab switches; Vite watcher polling
Commits: see below

Switching from the editor to another view (rules, terminology, profiles) and
back discarded all findings and re-ran the fast check — LLM findings, which
cost time and money, were simply lost. Root cause: `App.tsx` unmounted the
workspace on view switch, and findings live in the CodeMirror `StateField`
(the store's `tracked` is only a mirror), so they died with the editor
instance; an in-flight LLM check could no longer deliver either. Fix: the
workspace stays mounted and is hidden via the `hidden` attribute (plus a
`.workspace[hidden]` CSS rule, since `display: flex` would override it).
This preserves rule *and* LLM findings, scroll position, undo history, and
lets an in-flight LLM check land while the user reads another view.

Verified end-to-end with headless Chrome (playwright-core) against the live
dev servers: 4 findings before switch, workspace `hidden` on the rules view,
4 findings immediately after return, **0 new POST /api/checks** triggered by
the round trip, editor remeasured correctly (screenshot checked).

While verifying, the Vite dev server turned out to be serving stale
transforms (file edits invisible even after `touch` — the previously parked
staleness issue recurring). Added `server.watch.usePolling: true` to
`vite.config.ts` and restarted the dev server.

## 2026-07-07 — Auto-LLM checkbox replaced by ✳ toggle button
Commits: see below

The "auto" checkbox was the only bare checkbox in the header. It is now a
two-state icon button (like the terminology Aa case toggle): a ✳ sparkle —
deliberately the same glyph as the "✳ LLM checking…" status — that shows
accent color + soft fill when auto-checking is on and dim gray when off,
with the existing localized hover title. The unused `autoLabel` i18n key was
removed from all seven locales. Verified in headless Chrome: aria-pressed
toggles per click, both visual states screenshot-checked.
Follow-up: glyph enlarged (1.1rem) and flex-centered in the button.

## 2026-07-07 — Terminology: terms editable in place, domains renamable
Commits: `24a50f8`…`0e1af84` + docs commit

Terms previously supported only create/delete; fixing a typo meant delete +
re-enter. Following the usual spec → plan → execution flow (spec
`2026-07-07-editable-terms-design.md`, plan `2026-07-07-editable-terms.md`,
executed inline): a ✎ per row now swaps it into edit mode using the same
widgets as the add-term row via a shared `TermFieldCells` component driven by
a `TermDraft`; ✓/Enter saves through the (pre-existing) `PUT /api/terms/{id}`,
✕/Escape cancels. The add row moved onto the same draft object and gained
Enter-to-add. Domains rename inline (✎ or double-click, Enter saves via new
`updateDomain` client call, blur/Escape cancels, empty names refused).
Draft/parse helpers (`parseVariants`, `termToDraft`, `draftToTermPayload`)
live in `termTable.ts`, written test-first (6 new tests; suite 144).

E2E with headless Chrome against the live dev servers on a scratch domain:
edit-save round-trip verified in UI and via GET (preferred, variants,
case-sensitivity), Escape discards, rename lands, empty rename refused,
scratch domain cleaned up. One e2e-script pitfall worth remembering: a
Playwright `hasText` row filter stops matching once the name span becomes an
input (values aren't text content).
Follow-up: the add-domain input gets min-width: 0 so the localized
"Hinzufügen" button fits inside the fixed-width domain list.

## 2026-07-07 — Terminology toolbar aligned with table columns
The language filter and term search moved from a free-floating toolbar into
a first thead row (`term-controls-row`), so the selector sits exactly above
and as wide as the language column and the search field matches the
Preferred column — alignment holds in all locales automatically because the
table does the sizing. Verified geometrically and by screenshot (de, en).
Follow-up: the terminology table now shows language endonyms ("Deutsch",
"日本語") instead of raw ISO codes — rows, filter, and add/edit selects —
via a new `languageName(code, languages)` helper (test-first), matching
the header's language selector. Codes remain the stored/API value.
Follow-up: the Preferred column now visually leads each row — semibold,
full text color — while the supporting columns (language, do-not-use,
definition) recede to the dim text color; add/edit widgets unaffected.

## 2026-07-07 — Rules view: category color dots + collapsible sections
The sidebar's category treatment now appears in the rules view: each
section heading is [enable-checkbox] [color dot] name [count] … [chevron],
where dot/name/count/chevron form one collapse button (the checkbox stays
outside it, so enabling/disabling a category never collapses the section;
the checkbox also aligns vertically with the rule-card checkboxes below).
Pack sections share the pattern with the neutral gray dot. Collapse state
is per-visit (component state). Verified headlessly: collapse hides cards,
checkbox clicks don't collapse, dots carry the sidebar palette.
Follow-up: rules-view collapse state moved into the persisted zustand store
(`rulesCollapsed`, survives tab switches and reloads), plus expand-all /
collapse-all icon buttons (VS-Code-style fold/unfold chevron SVGs) in the
title row next to the rule counter, with localized hover titles.

## 2026-07-07 — README screenshots refreshed
All four README screenshots recaptured after today's UI work (sparkle auto
toggle, terminology alignment/endonyms/semibold-preferred + edit buttons,
rules-view dots/collapse/fold buttons). capture-screenshots.mjs reworked:
the editor shot moves last and switches the EN Standard profile to the
local tier (slow mistral-nemo keeps the "LLM checking…" status and the
"Checking…" button on screen; tier restored via API afterwards), catches
the token counter live, and keeps a finding card expanded; the earlier
shots therefore show a pristine idle header. Terminology shot now selects
the fuller "Product docs" domain; rules shot is framed on a section
heading so the new category dot/count/chevron and toggles are visible.

## 2026-07-09 — Overall quality score: mechanics + LLM craft scorecard
Commits: `3c300c8`…`994fc94`

A live 0–100 quality gauge combining a deterministic **mechanics** score with
a six-dimension **craft** scorecard from the LLM. Spec-first: `docs/scoring.md`
is the normative v1 formula spec (word count is script-aware — Han/Hiragana/
Katakana count 0.5 words each — mechanics is `round(100 · e^(−density/15))`
from finding-severity density, craft is `round((mean(six 1–5 scores) − 1) /
4 × 100)`, overall is their 50/50 average with half-up rounding; scores
require ≥40 words or no score is shown at all). `frontend/src/scoring/score.ts`
is the pure reference implementation, golden-tested against the spec's worked
examples (`bb53d48`).

Backend: the full-check LLM prompt now asks for a JSON **object envelope**
`{"findings": [...], "scorecard": {...}}` instead of a bare array, with a
bare-array fallback for models that ignore the wrapping instruction (findings
still parse, just no scorecard) (`612e854`). The scorecard passes a **strict
gate** in `LLMChecker.check()`: it must validate as the `Scorecard` model (all
six dimensions present, each in range) or it is discarded whole — never
partially — with zero effect on the findings list. A valid scorecard is
emitted once as an SSE `scorecard` event and exposed as a nullable `scorecard`
field on both `POST /api/checks` and the `GET /api/checks/{id}` polling
fallback (`3556fd4`).

Frontend: new store fields `scorecard`, `scorecardStale`, and `docWords`
(`95fb371`); `scorecardStale` flips true on any edit after a scorecard is set
(`markScorecardStale`, a no-op with no scorecard) so the badge can tell the
writer the craft component is out of date without discarding it (findings
have no analogous concept — they're position-tracked and self-correct as the
document changes, a scorecard has no offsets to re-anchor). `sidebar/Score.tsx`
adds `ScoreBadge` (header row, colored by score level, ◐ mark when
mechanics-only, ⟳ mark when stale) and `ScorePanel` (expandable: overall,
mechanics/craft split, six dimension bars with notes, freshness copy)
(`994fc94`).

Verified end to end with headless Chrome against the live dev servers: short
default text shows the "too short" badge; loading the flawed EN example and
running the fast check yields a numeric mechanics-only badge (23◐); applying
a one-click fix raises the score (23 → 30) with **zero** new `POST
/api/checks` calls, confirming client-side re-scoring; opening the panel
shows the mechanics-only freshness note; running an LLM check against the
local Ollama tier (mistral-nemo) delivers a scorecard via SSE — six
`.score-dimension` rows render, overall score updates (29); a subsequent
edit flips the badge to the staleness title. Script and screenshot were
scratch/throwaway, not committed. One adjustment: the app's locale follows
the OS/browser locale (German in this run, not English as headless Chrome's
default suggested), so the check button is selected by its stable
`.check-button` class rather than by localized text.

Addendum (`d06a124`): the final whole-branch review found that a wholesale
document replacement (e.g. Load example) kept the previous text's craft
scorecard blending into the badge with only a staleness marker. Added
`clearScorecard` to the store and call it from `setEditorText` — a full
swap leaves no old text for the scorecard to describe, unlike an in-place
edit, which correctly only stales it. Also corrected the SSE payload
notation for `event: scorecard` in the backend architecture doc.
Consciously accepted: a scorecard from a superseded check (typing during
a slow LLM check triggers a new fast check that unsubscribes the old SSE)
is lost rather than kept-stale — inherited supersede semantics, candidate
for a follow-up.

## 2026-07-09 — Sidebar header polish around the quality score

Three small layout fixes after using the score badge in anger
(commit `68126fc`): the LLM status line now lives in a zero-width
flex slot that starts after the heading, so it can never slide under
the score badge and its wrapped second line overlays the free space
right of the counter chips (which stay put, as before); the expanded
score panel gained bottom margin (0.85rem) so it no longer crowds the
severity chips; and the counter/score pills are raised 2px off the
baseline onto the heading's optical middle (scoped to the sidebar h2 —
flex contexts ignore vertical-align). Verified headless in de-DE with
a live local-LLM check: status text starts 9.6px right of the badge
across a two-line wrap, panel→chips gap 13.6px, pill centers within
0.1px of the heading center. 161/161 tests, build green.

## 2026-07-09 — README screenshots refreshed for quality-score badge

All four README screenshots recaptured via `npm run screenshots` to include
the new quality-score badge in the sidebar. The editor shot shows an expanded
finding card with the colored score pill (a small numbered badge) next to the
Findings heading, with the LLM status text starting clearly to its right
without overlap. Terminology, rules, and profiles shots unchanged substantively
but regenerated for consistency.

## 2026-07-09 — Coverage badges in the README (commit `0f4d35b`)

The README now shows test-coverage percentages next to the CI badges,
self-contained (no Codecov/Coveralls): each CI workflow measures
coverage — backend `pytest --cov=app` (97% at introduction), frontend
vitest with the v8 provider (25%) — and a follow-up job on pushes to
main writes shields.io endpoint JSON to the orphan `badges` branch
(seeded manually so the badges rendered immediately). Colors mirror
the app's score thresholds: <50 red, <80 yellow, ≥80 bright green.
The frontend number is honest by construction: `vite.config.ts` counts
every file under `src/`, not just modules the tests import (the
default would have reported 59% by ignoring untested components).
Concurrent badge pushes are handled with a small rebase-retry loop.

## 2026-07-09 — Test results and coverage reports on the CI run page (commit `23f66c4`)

Both CI workflows now publish investigable test evidence to the Actions
run page: pytest/vitest write junit XML, an HTML coverage report is
generated (pytest-cov `htmlcov/`, vitest v8 `coverage/`), and both are
uploaded as run artifacts. New `scripts/ci-summary.py` (backend) and
`scripts/ci-summary.mjs` (frontend) render a markdown table — tests,
passed/failed/errors/skipped, duration, line coverage — plus a per-test
failure list onto the run's Summary tab via `$GITHUB_STEP_SUMMARY`.
Summary and uploads use `if: always()` so failing runs keep their
reports. Failure rendering verified locally against a synthetic junit
file (caught two regex bugs in the vitest parser: `classname=` matching
the `name=` lookup, and a greedy scan swallowing the failure message).

## 2026-07-09 — Frontend lint warnings fixed (commit `1b4946e`)

The five oxlint warnings that every frontend CI run reported are gone:
three `react-hooks(exhaustive-deps)` (App.tsx mount fetch now pulls its
actions from `useStore.getState()` so the empty dep array is honest;
TerminologyView's `refreshDomains` is a `useCallback` and a real dep;
RulesView deps include the stable per-locale catalog `m`, refiring only
on locale switch) and two `no-unused-vars` in capture-screenshots.mjs
(underscore-prefixed destructure-omitted keys). Verified: lint zero
warnings, 161/161 tests, build green, headless smoke check of header
selectors, terminology domains, and rules loading against the running
dev servers.

## 2026-07-09 — Backend pytest warnings eliminated (commit `e706df4`)

The 6,933 warnings in every backend CI run were all one bug: both
`TerminologyStore` and `ProfileStore` used `with sqlite3.connect(...)`,
which manages only the transaction — the connection itself was never
closed, so every store operation leaked one (`ResourceWarning: unclosed
database`, surfacing at GC time under coverage's timing, attributed to
random code like yaml/scanner.py). `_connect()` is now a
`@contextmanager` that commits/rolls back and closes in `finally`; all
21 existing `with self._connect()` call sites kept working unchanged.
Two new close-behavior tests (red before the fix) guard against
regression. Suite: 614 passed, zero warnings, coverage steady at 97%.

## 2026-07-09 — Held-back suggestions with on-demand reveal

When every LLM-suggested fix for a finding fails vetting, the app used to
just say so and stop. Four commits (`0855756` backend vetting, `6547f5f`
API field, `b431095` frontend data layer/i18n, `fd1e8ad` sidebar UI) teach
the whole stack to keep the rejected-but-plausible candidates around and
let the user reveal them on request instead of silently discarding them.
`vetting.py`'s spell gate and rule-recheck now collect their rejects as
`HeldBackCandidate` (`reason_kind` `rules`/`spelling`, with rule ids or
unrecognized words); sanity-filter rejects (empty, identical, garbage
length) stay non-revealable, since there's nothing legitimate to show.
`SuggestionResponse.held_back` carries them to the client, where the
store keeps `suggestHeldBack`/`rewriteHeldBack` per finding (migrated
across re-checks like every other per-finding cache) and the sidebar
adds a "Show N held-back suggestions" button that reveals dashed,
warning-styled options with a localized reason line per candidate.
Applying one goes through the ordinary apply path, so a later check
re-flags whatever made it risky in the first place — no special-cased
edit semantics.

Verified headless end-to-end against the running dev servers
(`frontend/node_modules/playwright-core`, `channel: 'chrome'`), stubbing
`POST /api/suggestions` to force the all-vetoed path deterministically
(the real gate is already covered by Task 2's API tests, and a live LLM
can't reliably produce a 100%-rejected response on demand): typed a
weasel-word sentence, opened the finding, requested a fix, hit the
stubbed all-vetoed response, clicked "Show held-back suggestions", and
confirmed both a `rules`-reason and a `spelling`-reason candidate
rendered (localized text confirmed in the browser's German locale —
`Würde weiterhin auslösen: style.weasel-words` / `Nicht erkannt:
Outstandig`), screenshotted the dashed amber option cards, then applied
the first candidate and confirmed the editor text changed to the
applied string. All assertions passed on the first run. Post-review fix
`25f139f`: readable hover styling on held-back options and stale held-back
state cleared on retry.

## 2026-07-10 — Advice notes instead of fake replacement buttons

Commits: `af6ab30`, `b8e5564`, `5da8205`, `607d8c5`, `2c7c516` (+ docs commit)

Models sometimes disguise advice as a suggested replacement — "(Consider moving
this sentence to its own paragraph)" — which used to render as a normal
one-click fix button that silently spliced the parenthesized commentary into
the text. `vetting.py#split_advice` now classifies any candidate fully wrapped
in `(...)`/`（…）` as advice rather than a replacement, before any vetting runs,
at both LLM surfaces: check-time (`Finding.advice`) and the on-demand
suggestions endpoint (`SuggestionResponse.advice`). Advice is never spell-gated,
never counted as rejected, and never held back — it was never a real candidate.
All three prompt templates already told the model not to disguise advice as a
replacement; the paren convention is the deterministic backstop for when it
does it anyway. On the frontend, check-time `finding.advice` and per-finding
`suggestAdvice`/`rewriteAdvice` fetch maps (mirroring the held-back maps'
lifecycle — populated on fetch, migrated across re-checks by
`setTracked`/finding-equivalence) feed a new `AdviceNotes` component that
renders each note as a plain `<p className="advice-note">💡 {note}</p>` with no
`onClick` — no button, no handler, no `stopPropagation`, so a click does
nothing but bubble to the row's own select/deselect toggle.

Verified headless end-to-end against the running dev servers
(`frontend/node_modules/playwright-core`, `channel: 'chrome'`), stubbing
`POST /api/suggestions` to return one real replacement alongside one advice
string (all-advice output from a real LLM is nondeterministic and the
backend's split/vet behavior is already covered by API tests): typed a
style-flagged sentence, opened the finding, requested a fix, and confirmed
exactly one replacement button ("much better wording") plus one 💡 advice
note rendered as a `<P>` tag; clicking the advice note left the editor text
byte-identical before and after. Screenshot of the rendered note and button
saved to the scratchpad. All assertions passed on the first run.

## 2026-07-10 — Autosave review fixes: backoff integrity, phantom-retry cancel

Commit: `516d773`

Code review on the write-through autosave engine (`frontend/src/documents/autosave.ts`,
introduced in `c1ee2c0`) found that a flush arriving while a save was already
in flight (`pending = true`) got fired immediately from `push()`'s `finally`
block even when the in-flight save had just failed — bypassing the freshly
scheduled backoff retry timer and effectively double-doubling the retry delay
on every failure burst. Fixed by tracking a local `succeeded` flag set only
after a push fully succeeds; `finally` now only fires the queued flush when
`succeeded` is true, otherwise it just drops `pending` back to `false` and
lets the already-scheduled retry timer (which re-collects the latest
snapshot) do the retry — no edits lost, no backoff bypass. Also: a
successful push now cancels any still-pending retry timer (previously a
stale timer could fire a phantom extra `flush()` after a save had already
succeeded), and `onConflict?.(snapshot)` is now wrapped in its own try/catch
so a throwing conflict handler can't escape into the wrong catch branch.
Added two fake-timer regression tests to `autosave.test.ts` covering both the
happy-path coalescing (one queued flush after three overlapping calls) and
the failure path (no immediate bypass-retry, backoff retry still fires).
Also reverted `vite.config.ts`'s global `environment: 'happy-dom'` (added in
`c1ee2c0` for this one test file) back to vitest's default, scoping it
instead to a `// @vitest-environment happy-dom` docblock in
`autosave.test.ts`; full suite (19 files / 179 tests) still green, so the
global setting wasn't needed by any other test. Removed the unused `jsdom`
devDependency (project uses happy-dom) and re-ran `npm install`.

## 2026-07-10 — Document-lifecycle review fixes: re-entrant init, awaitable flush, orphaned-snapshot replay

Commit: `63d77ef`

Three review findings against the document-lifecycle layer
(`frontend/src/documents/documents.ts`, `autosave.ts`). (1, High)
`initDocuments()` wasn't re-entrant: React StrictMode's double-invoked mount
effect raced two concurrent runs — on an empty backend both created a fresh
document, and with a dirty buffered snapshot both replayed the same
revision (one succeeded, the other hit a genuine 409 and spawned a spurious
"(recovered)" copy). Fixed with a module-level in-flight promise memo
(`initInFlight ??= runInit().finally(() => initInFlight = null)`) so
concurrent callers share one run; the memo clears on completion so the
sidebar's retry button still works. (2, Medium) A failed/in-flight save
could be silently lost on document switch, for two cooperating reasons:
`flush()` returned immediately (just setting `pending`) when a push was
already in flight, so `openDocument`'s `await flush()` didn't actually wait
for the save; and the backoff retry calls `flush()`, which collects the
*current* store/editor state, so if the user had switched documents
meanwhile the retry saved the new document while the old document's dirty
buffer slot silently got overwritten by hydration (the buffer is a single
slot for the current document only). Fixed by tracking the in-flight push's
promise (chained through its own queued follow-up) so `flush()` can
genuinely await the whole chain without ever firing a second concurrent PUT
from callers that don't await (the debounce timer, the retry timer,
`beforeunload`); and by adding `replayOrphanedSnapshot()`, run at the top of
`hydrateFromDocument` before it overwrites the buffer — if the buffered
snapshot is dirty and belongs to a different document than the one about to
be hydrated, it attempts one direct replay, routing 409/404 to the existing
recovered-copy path and dropping any other failure (accepted limitation:
single-slot buffer can't survive an offline document switch). (3, Low) Same
fix as (2b) closes this one. Added a `skipRecoveryHydrate` guard so
`recoverSnapshot` (which itself calls `hydrateFromDocument`) doesn't
re-enter hydration for the orphaned document while a *different* target
document is mid-hydration. Added 4 new regression tests (re-entrant init,
awaited-flush-waits-for-follow-up, orphan-replay-success,
orphan-replay-409-recovers); full suite 20 files / 192 tests green, `tsc
--noEmit` clean, `npm run build` clean, `oxlint` zero warnings. Fix report
appended to `.superpowers/sdd/task-6-report.md`.

## 2026-07-11 — Multi-document management, feature capstone

Commits: `4befffb`..`9709e38` (14 commits) plus this documentation commit.

```
4befffb feat: add DocumentStore with revision-guarded updates
c522c0f feat: add /api/documents CRUD with revision-guarded autosave endpoint
9bb5f37 feat: LLM document auto-naming via cheap tier with first-words fallback
771b9eb feat: document API client, store document state, persist v2
1092c5c fix: HttpError without parameter properties (erasableSyntaxOnly)
c1ee2c0 feat: write-through autosave engine with retry, conflict handoff, auto-title
516d773 fix: autosave backoff integrity, phantom-retry cancel, scoped test env
84531f0 docs: log autosave review-fix session in LOGBOOK
d48d976 feat: document lifecycle - open/create/rename/delete, startup replay, legacy migration
63d77ef fix: re-entrant init guard, awaitable flush, orphaned-snapshot replay on switch
a7aa517 docs: log document-lifecycle review-fix session in LOGBOOK
b16c473 fix: cancel pending autosave retry when orphan replay takes over a snapshot
56ccad0 feat: collapsible document sidebar with rename/delete and recency list
9709e38 fix: no-op flush suppression and self-write detection before conflict recovery
```

Feature complete: the app moved from one implicit document (a single localStorage
text blob) to full **multi-document management** — a documents list, per-document
persistence with optimistic-locking autosave, auto-titling, and a sidebar to
create/switch/rename/delete — across 8 implementation tasks. The two mid-feature
review-fix sessions are logged separately above (2026-07-10, "Autosave review
fixes" and "Document-lifecycle review fixes"); this entry covers the feature as a
whole, plus a third fix found and closed during this task's own end-to-end pass.

**Backend.** A `documents` table (`app/services/documents.py`) stores per-document
text, settings (language, domains, LLM provider/model/tier/auto), a check-state
snapshot (`last_findings`, `scorecard`) so a reload restores findings without
re-checking, and a `revision` counter. `DocumentStore.update_document` is a
`WHERE id = ? AND revision = ?` conditional update — a stale revision raises
`RevisionConflictError` (→ HTTP 409), a missing document returns `None` (→ 404).
`set_name` is the deliberate exception: it renames without bumping `revision`, so
server-side naming can never invalidate a client's in-flight autosave. Five CRUD
endpoints plus `POST /api/documents/{id}/generate-name` (`app/api/documents.py`):
auto-titling resolves the **cheap tier** for the document's language from the
routing config, asks that provider for a one-line title (`clean_title` strips
quotes/punctuation, caps at 80 chars), and falls back silently to the first six
words of the text (`fallback_name`, capped at 40 chars) on any failure — both
paths go through `set_name`, never bumping `revision`. See
`docs/backend-architecture.md#documents`.

**Frontend.** `src/documents/`: `buffer.ts` (a write-through `DocSnapshot` cache in
localStorage, never the source of truth), `autosave.ts` (1.5 s debounce, exponential
backoff retry with 409/404 handoff to conflict recovery, one-shot auto-title
trigger past a 20-word threshold), `documents.ts` (open/create/rename/delete
lifecycle, startup replay of a dirty buffer, orphan-snapshot replay on document
switch, legacy single-document migration), and `DocumentSidebar.tsx` (collapsible
list with relative timestamps, rename-in-place, delete with confirm). Persist v2
moved header settings (language, domains, provider/model/tier, `llmAuto`) out of
the global localStorage slice and onto each document's own backend row; the global
slice now keeps only `uiLocale`, `lastProfileByLanguage`, `rulesCollapsed`,
`currentDocId`, and `docSidebarCollapsed`. See `docs/frontend-architecture.md#documents`.

**Third bug, found and fixed during this task's own end-to-end verification.**
Task 8's e2e run initially reproduced a real, deterministic-enough bug: a plain
page reload (zero edits) could leave behind a spurious "(recovered)" duplicate
document. Root cause: `Editor.tsx`'s unconditional `beforeunload → flush()` PUTs
on every reload regardless of whether anything changed; on localhost the round
trip is fast enough that the browser can abort the request client-side during
navigation teardown *after* the server already durably applied the write, leaving
the write-through buffer `dirty` with a now-stale revision. The next boot replayed
that stale revision, hit a genuine 409 against the client's own prior write, and
`recoverSnapshot()` unconditionally spawned a recovered copy without checking
whether the "conflict" was actually identical to what the server already had.
Fixed in `9709e38` with two complementary changes: (1) `flush()` now no-ops when
the buffer is already clean and byte-identical to the fresh snapshot, so a plain
reload with nothing changed issues no PUT at all; (2) `recoverSnapshot()` now
fetches the server's current document first and, if its text already matches the
buffered snapshot, adopts the server's revision and hydrates in place instead of
creating a duplicate — closing the race for the case where a real edit genuinely
was in flight. Two new tests cover both changes (`autosave.test.ts`,
`documents.test.ts`); full detail in `.superpowers/sdd/task-8-report.md`.

**End-to-end verification (this task).** A scratch stack (backend on
`127.0.0.1:8001` with a fresh SQLite DB, `vite preview` on `127.0.0.1:4199` built
with `VITE_API_URL` pointed at it, driven headlessly via `playwright-core`) ran
the full user-facing flow: fresh load creates one document, typing triggers fast
findings and an autosaved PUT, the fallback-name auto-title fires (the scratch
backend has no LLM credentials, so the cheap tier fails and the first-six-words
fallback applies, as expected), a reload restores text and findings from the
persisted snapshot, a second document can be created/switched/deleted, and a
rename survives a reload. A dedicated regression block reloaded the page 4 times
with zero edits afterward and asserted the document count stayed constant, no
document name gained a "(recovered)"/"(wiederhergestellt)" suffix, and the
document's `revision` (fetched via the API) was unchanged before vs. after the
loop — directly re-testing the scenario the bug above was found in. All 27
assertions passed. Final screenshot inspected: sidebar shows exactly one document,
editor and findings panel intact.

**Verification.** `cd backend && uv run pytest -q` → 662 passed. `cd frontend &&
npx vitest run` → 197 passed (21 files); `npx tsc --noEmit` clean; `npm run lint`
(oxlint) clean; `npm run build` clean (only the pre-existing >500kB chunk-size
advisory, unrelated).

## 2026-07-11 — Documents feature: final whole-branch review fixes

Commits: `011d448` (fixes), `8229ad8` (test repair)

The final whole-branch review (commits c5545e5..5b9f3f1) returned NOT READY
with five Important composition-seam findings, all fixed in `011d448`:
offline startup now arms the autosave retry loop after hydrating from the
buffer (I-1); `GET /api/documents/{id}` prunes a deleted `profile_id` to
null at read time, and opening such a document no longer autosaves a
spurious Standard-profile reassignment into it (I-2); `set_name` gained an
`only_if_source` guard so a user rename landing during the title-LLM call
can no longer be clobbered by `generate-name` (I-3); deleting a document
with a still-dirty buffer snapshot clears the snapshot instead of
resurrecting the deleted text as a "(recovered)" copy (I-4); and the legacy
localStorage text key is now removed only after the migration create
succeeds, so a failing backend can no longer lose the pre-feature document
(I-5). A verification review mutation-tested every fix; its one finding — a
vacuous covering test for I-1 — was repaired in `8229ad8` (the test now
fails without the fix). Gates after both commits: backend 666 passed,
frontend 203 passed, tsc/build/lint clean.

## 2026-07-11 — Subtler document-sidebar controls

Commit: `e0fe788`

Restyled the "+ New document" and collapse/expand buttons to match the
Claude app's quiet sidebar controls: the new-document button is now a
chrome-less ghost row (circled + icon, plain-weight label, hover tint) and
the toggle is an icon-only ghost button using a new inline `PanelIcon` SVG
(rounded rectangle with a vertical divider) instead of the ▸/◂ arrows.
Verified visually on a scratch stack (expanded, hover, and collapsed
screenshots). Gates: vitest 203, tsc, oxlint, build all clean.

## 2026-07-11 — Sidebar folder groups (project-folders, final layer)

Commit: `89f0ad0`

Wired the folder lifecycle (Tasks 4–5) into the document sidebar UI,
completing the project-folders feature. `groupDocuments` (TDD'd first, pure
and unit-tested) buckets the flat recency-ordered document list by
`folder_id`, with vanished-folder references falling back to ungrouped
rather than being hidden. The sidebar now renders a folder-plus ghost button
next to "+ New document" for inline folder creation (409-on-duplicate keeps
the input open with a red border instead of closing it), collapsible
`FolderGroup` rows with their own ⋯ menu (new document here / rename /
delete-keeps-documents), and each document's ⋯ menu gained a "Move to
folder ▸" submenu (disabled entry for the doc's current location). All new
strings went through i18n (9 keys × 7 locales). Gates: vitest 210 passed
(incl. i18n parity), tsc, oxlint (zero warnings), build all clean.

## 2026-07-11 — Project folders: full-stack feature capstone

Commits: `bcf0d3b`, `5e1732a`, `068a3a9`, `40625ee`, `6b8b5d3`, `89f0ad0`
(see `94d257c`/`16a9009` for the sidebar-UI-specific entry and doc commit
directly above — this entry covers the whole branch, not just that layer)

Project folders end to end: `documents.folder_id` (nullable, no revision
bump on move — same rationale as `set_name`) plus a new `folders` table
(`FolderStore`: unique names, lossless delete — members drop to ungrouped
in the same transaction as the folder row's removal, never cascade-deleted);
`/api/folders` CRUD (422/409/404), `POST /api/documents/{id}/move`, and
`folder_id` on document creation; frontend folder state (`folders`,
`docFoldersCollapsed` — persisted, additive to persist v2, no version
bump) with lifecycle verbs (`addFolder`/`renameFolderById`/`removeFolder`/
`moveDocumentToFolder`, plus `createNewDocument(folderId?)`) wired into
`runInit`'s startup fetch; and the sidebar folder-groups UI (inline
create with 409-conflict styling, collapsible groups, move submenu)
already logged separately above.

**End-to-end verification** on a scratch stack (backend `127.0.0.1:8001`
against a throwaway DB, `vite preview --port 4199` against a scratch
build with `VITE_API_URL` pointed at it; Playwright driving a pinned
Chromium): fresh load shows one auto-created document and no folders;
folder-plus → `.new-folder-input` → typed name + Enter renders a
`.folder-group`; the folder's ⋯ menu "New document here" creates a
document inside `.folder-docs` and switches the editor to it (empty);
moving the other (ungrouped) document via its own ⋯ menu → move-to
submenu → folder puts both documents in the group, empties the ungrouped
list, and drops the divider; collapsing the folder hides `.folder-docs`
and survives a reload (persisted); expanding and deleting the folder
(confirm dialog accepted) removes the group and returns both documents to
ungrouped with the total document count unchanged (`GET /api/documents`
before/after both 2 — nothing lost); creating a second folder named "X"
after a first "X" already exists 409s and keeps the input open with
`.conflict`. All 19 assertions across the 8 steps passed; final
screenshot inspected and renders sanely (one expanded, empty folder group
plus two ungrouped documents, one marked current).

**Verification.** `cd backend && uv run pytest -q` → 681 passed, zero
warnings. `cd frontend && npx vitest run` → 210 passed (21 files);
`npx tsc --noEmit` clean; `npm run lint` (oxlint) clean; `npm run build`
clean (only the pre-existing >500 kB chunk-size advisory, unrelated).

## 2026-07-11 — Project folders: final-review fixes (move errors, rename conflict, submenu reset)

Three findings from the final capstone review, all in the frontend:

- **I-1 (important, spec-mandated)**: `moveDocumentToFolder` previously rethrew
  every failure and both submenu call sites called it as `void moveDocumentToFolder(...)`,
  so move failures vanished silently. Now the function catches its own errors: a 422
  (target folder deleted meanwhile) calls `refreshFolders()` then `refreshDocuments()`
  so the stale submenu entry disappears; any other failure sets `docListError(true)`.
  The document's `folder_id` is only patched in `store.documents` after the API call
  resolves, so a failed move already left it untouched — no rollback needed.
- **M-1 (minor)**: folder rename's 409 (duplicate name) used to close the inline input
  and show the generic doc-list-error banner. `FolderGroup`'s `commitRename` is now
  async with its own `conflict` state, mirroring `NewFolderInput`: a 409 sets
  `conflict` and keeps the input open with a new `.doc-rename-input.conflict` CSS rule
  (typing clears it); other errors still close the input and set `docListError`;
  Escape cancels and clears conflict.
- **Bonus**: `DocumentItem`'s `moving` submenu state wasn't reset when the ⋯ menu
  closed via `onMouseLeave`, so reopening the menu showed the submenu pre-expanded.
  Fixed by resetting `moving` alongside `menuOpen` in `onMouseLeave` and in the
  Rename/Delete button handlers.

Added two `documents.test.ts` cases covering `moveDocumentToFolder`'s new branches
(422 → both lists refreshed, summaries unchanged, no `docListError`; other error →
`docListError` true, no refresh, summaries unchanged). Updated
`docs/frontend-architecture.md`'s "Error paths" and `moveDocumentToFolder` bullets,
which previously claimed the function rethrows and call sites catch — no longer true
now that the handling lives inside the function itself.

**Verification.** `cd frontend && npx vitest run` → 212 passed (21 files);
`npx tsc --noEmit` clean; `npm run lint` (oxlint) clean; `npm run build` clean (same
pre-existing >500 kB chunk-size advisory, unrelated).

Commit: `fix: handle move failures per spec, inline rename conflicts, submenu state reset`
(not pushed).

## 2026-07-11 — Recency semantics: `edited_at`/`checked_at` split (sidebar no longer reorders on checks)

**Problem.** The sidebar's "most recent" ordering and relative-time label rode
`updated_at`, which every document write bumped — including a background
check-and-save that ran purely because the fast/LLM checker produced fresh
findings, with the writer not having typed anything. A document sitting open
and idle (auto-check firing, findings/scorecard persisted) would silently
jump to the top of the sidebar and its timestamp would say "just now," even
though nothing had actually been edited. `set_name`/`set_folder` already
deliberately skipped `revision` for the same never-invalidate-an-autosave
reason but still bumped `updated_at`, so renames and folder moves reordered
the list too.

**Fix — three-timestamp model** (`backend/app/services/documents.py`):

| Column | Bumped by | Drives |
|---|---|---|
| `edited_at` | text or name actually changed | sidebar ordering + displayed relative time |
| `checked_at` (nullable) | update carries `last_findings`/`scorecard` | check-state bookkeeping only |
| `updated_at` | every write, unconditionally | technical row-write bookkeeping only |

`list_documents()` now orders `edited_at DESC, id DESC` (was `updated_at DESC,
id DESC`). Existing databases migrate idempotently (`PRAGMA table_info` +
`ALTER TABLE ADD COLUMN`, backfilling both new columns from `updated_at` so
pre-migration rows keep a sane starting order). `set_name`/`set_folder`
bump neither new column — confirmed unchanged from before.

Frontend (`frontend/src/state/store.ts`, `autosave.ts`, `documents.ts`):
`touchDocument(id, name?)` (which spliced the touched doc to the front with a
freshly-minted client timestamp) is replaced by `patchDocumentSummary(id,
patch)`, which merges server-returned fields and re-sorts the whole list by
`edited_at DESC, id DESC` — purely reactive, never inventing a timestamp.
`autosave.ts`'s `push()` patches `{ edited_at, checked_at }` from every `PUT`
response; `renameDocument` patches `{ name, edited_at }` (a user rename goes
through `update_document`, which does bump `edited_at`); `maybeGenerateTitle`
patches only `{ name }` (auto-titling goes through `set_name`, which does
not). `DocumentSidebar.tsx`'s relative-time label now reads `doc.edited_at`
instead of `doc.updated_at`.

Commits: `ebf8dd8` (backend: column split, bump rules, migration, ordering),
`f493b61` (frontend: `patchDocumentSummary`, call-site swap, `relativeTime`
on `edited_at`).

**E2E acceptance** on a scratch stack (backend `127.0.0.1:8001` against a
throwaway DB, `vite preview --port 4199` against a scratch build with
`VITE_API_URL` pointed at it; Playwright driving a pinned Chromium): created
two documents A then B via the API (B created second → list `[B, A]`);
loaded the app (sidebar `[B, A]`), opened A, and made **no** further input.
Waited ~4 s for the fast auto-check and its autosave to land — the API
confirmed A's `revision` advanced (a check-save did happen: `checked_at` was
set) while A's `edited_at` stayed byte-identical and `GET /api/documents`
order stayed `[B, A]`; reloaded the page and the sidebar was still `[B, A]`
— **the bug's exact repro, now passing.** Then typed a word into A: within
the 1.5 s autosave debounce the API reordered to `[A, B]`, A's `edited_at`
advanced, and the sidebar re-sorted to `[A, B]` with no reload
(`patchDocumentSummary`). All 10 assertions passed; final screenshot
inspected and shows A on top, edited text applied, both documents' relative
times reading correctly.

**Verification.** `cd backend && uv run pytest -q` → 689 passed, zero
warnings. `cd frontend && npx vitest run` → 213 passed (21 files);
`npx tsc --noEmit` clean; `npm run lint` (oxlint) clean; `npm run build`
clean (only the pre-existing >500 kB chunk-size advisory, unrelated).

## 2026-07-11 — Sidebar polish: guarded example button, edited-at tooltip

Two small usability additions. The editor's "Load example text" button now
renders only while the document is empty (`docWords === 0`): loading an
example replaces the whole document, so it must never be able to erase the
user's writing. And hovering a document in the sidebar now shows the full
localized edited-at date and time (new `absoluteTime` helper —
`Intl.DateTimeFormat` medium/short in the UI locale and local timezone — as
the `title` of the document row, complementing the relative time shown
inline). Gates: vitest 215, tsc, oxlint, build all clean.

## 2026-07-11 — Fix: pruned-profile documents no longer adopt the fallback profile

Commit: `5d857d8`

Real product bug found by the folder-defaults e2e (full repro and root-cause
trace in `.superpowers/sdd/task-5-report.md`): opening a document whose
`profile_id` had been pruned server-side (its profile was deleted; GET
returns `profile_id: null`), on a language switch, silently adopted the
header's fallback profile (remembered-or-standard) into the store — even
though `applyHeaderProfileSelection`'s suppressed branch was documented as
"display only." The `beginHydration`/`endHydration` gate only muted the
synchronous settings-autosave subscription; `selectProfile` still
unconditionally wrote `profileId`/`lastProfileByLanguage`
(`state/store.ts`). That durable-in-memory adoption leaked two ways: the
next autosave PUT silently rewrote the pruned document's profile to
Standard server-side, and `currentSettings()` fed the adopted id into the
next document created via `createNewDocument` — exactly the folder-defaults
e2e's failing assertion ("pruned profile not applied").

Fix: the suppressed branch, when the store's `profileId` is already `null`,
now returns immediately without calling `selectProfile` at all — a pruned
document has no profile, so the header state stays an explicit "no
selection," never touching the store. `ProfileSelector.tsx`'s controlled
`<select value={profileId ?? ''}>` gained an explicit disabled `—`
placeholder option for that empty state (an unmatched controlled value
otherwise renders browser-dependently).

TDD: `documents.test.ts`'s `applyHeaderProfileSelection` suite had encoded
the old buggy expectation (`profileId` becoming the fallback's id after the
suppressed call) — rewrote it to assert `profileId` stays `null`,
`lastProfileByLanguage` is unchanged, and no autosave fires; added a new
case covering the still-correct "suppressed but the document already has
its own profile" adoption path (adopts the id, doesn't reapply the
profile's values onto the header). Confirmed the null-case assertion failed
against the pre-fix code before applying the fix.

**Verification.** `cd frontend && npx vitest run` → 230 passed (22 files);
`npx tsc --noEmit` clean; `npm run lint` (oxlint) clean; `npm run build`
clean (only the pre-existing >500 kB chunk-size advisory, unrelated).

## 2026-07-11 — Per-folder defaults (phase 3): folder settings applied to documents created inside

Folders now carry optional default settings — language, profile, domains,
LLM provider/model/tier, auto-flag — applied when a document is created in
the folder via "New document here" (spec
`docs/superpowers/specs/2026-07-11-folder-defaults-design.md`, plan
`docs/superpowers/plans/2026-07-11-folder-defaults.md`). Moving a document
into a folder never touches its settings; the top-level "+ New document"
is unaffected.

**Backend** (`1c4ede3`, `bd0e723`): seven nullable columns on `folders` via
the reserved idempotent `_migrate()`; `FolderDefaults` model (`Folder`
inherits it); `set_defaults` full replace. `PUT /api/folders/{id}/defaults`
with the 422 matrix (profile default requires a matching-language language
default; unknown profile/domain; tier `Literal`), 404 unknown folder;
read-time pruning of dead profile/domain references in `GET /api/folders`
(the row is never modified). `default_domain_ids` distinguishes NULL
(unset) from `[]` ("default: no domains").

**Frontend** (`5c0e988`, `8d0ba10`): `applyFolderDefaults` overlays the set
fields onto the create payload (LLM triple as one unit; a language-only
default clears a cross-language header profile so an en profile never leaks
onto a de document); `FolderDefaultsDialog` from the folder ⋯ menu with
profile⇒language coupling, NULL-vs-`[]` domains toggle, tri-state
auto-flag, "Take from current document" (the only way pins enter), inline
error handling; nine i18n keys ×7 catalogs.

**E2E + real bug found** (`5d857d8`, `a4e41cb`, see previous entry): the
acceptance run caught the pre-existing pruned-profile adoption bug; after
the fix the full suite passed 10/10 on a fresh scratch stack.

**Docs** (`c9fcf0b`): backend/frontend architecture sections.

Final whole-branch review (fable): READY, no Critical/Important; ten minors
keep-accepted with rationale in `.superpowers/sdd/progress.md` — notably
M1: a 404 on saving defaults (folder deleted elsewhere) shows the inline
error but closing the dialog does not refresh the folder list (spec asked
for a refresh; one-line follow-up if strict conformance is wanted), and the
narrow dialog stale-profiles race (backend 422 + inline error backstop).
Gates at close: backend 696, frontend 230, tsc/lint/build clean.

## 2026-07-11 — README refresh: documents/folders screenshots, scorecard crop, new feature section

Updated the README for the documents & project-folders era. New
"Documents and project folders" section (persistent autosaved documents,
auto-naming, recency semantics, offline recovery copies, folders, per-folder
defaults) with two new screenshots: `documents.png` (sidebar with folders and
an open folder ⋯ menu) and `folder-defaults.png` (the defaults dialog,
pre-filled). New `scorecard.png` — the editor cropped to the expanded quality
scorecard (overall + mechanics·craft split + six LLM-scored dimensions) —
placed at the quality-score bullet. Editor section now mentions the document
sidebar and that ⤓ Example only appears while a document is empty.

`frontend/scripts/capture-screenshots.mjs` reworked for the documents era:
it stages its own scratch folders/documents via the API (aborts on 409
rather than reuse existing folders), captures the two new sidebar shots and
the scorecard (waiting for the local-tier check to complete), and deletes
all scratch content in a finally block. First capture against the live dev
stack showed the owner's real document names in the sidebar shots —
re-captured against a scratch stack (fresh seeded DB on :8001 + built
preview on :4199), now supported via `SHOTS_API`/`SHOTS_APP` env overrides
and documented in the script header and README. All seven images verified
visually; scratch stack torn down and the production dist rebuilt.

## 2026-07-12 — Codebase cleanup iteration: audit-driven correctness fix, dedup, structural splits

Commits: `a3d0b9f`…`ead8c89` (branch `codebase-cleanup`)

A dedicated cleanup pass, driven by an up-front audit rather than a
feature spec: five independent audit slices
(`.superpowers/sdd/audit/s{1..5}-*.md`, backend services/API, LLM
providers, frontend core, frontend views, and rules/anchoring) were
dispatched over the existing codebase, consolidated into one triage
(`.superpowers/sdd/audit/consolidated-triage.md`), and the owner
approved essentially every recommended fix — including two
behavior-visible UX deviations from the usual "no product changes in a
cleanup" freeze, sanctioned explicitly because they were clear bugs an
audit happened to surface. Fourteen tasks executed sequentially on the
`codebase-cleanup` branch (not `main`, this iteration only), each with
its own implementer + independent reviewer pass; full ledger in
`.superpowers/sdd/progress.md`.

**Critical fix first (`ae2d9da`).** The audit's one Critical finding: an
in-flight LLM check was never cancelled when the user switched documents
mid-check. Its scorecard (and `llmError`/`llmTokens`/`checkPhase`) would
land on whatever document was now open and then get **autosaved onto
it** — a cross-document scorecard leak. Fixed by `cancelCheck()`
(`checking/controller.ts`), called first thing in
`hydrateFromDocument`: it unsubscribes the SSE stream, clears the
module-level check id, and resets phase/timer/token state to idle
before the new document's own state is loaded. Landed together with the
audit's other correctness-adjacent recommendation: `controller.ts` and
`suggest.ts` had **zero** direct tests despite carrying the
supersession/staleness/veto logic that makes checks safe across rapid
document switches and re-checks. `controller.test.ts` (late-scorecard
targeting, staleness marking, `cancelCheck()` blocking all late SSE
writes, supersession, stale-text discard) and `suggest.test.ts`
(clean-result population, vetoed-result error+held-back, advice stored
independent of veto outcome, pending-gate) now cover both modules
directly (`969c0fc`).

**Structural splits.** `documents.ts` (570 lines, six responsibilities)
split into `profileApply.ts`, `list.ts`, `folders.ts`, `hydration.ts`,
and `settings.ts`, with `documents.ts` itself narrowed to the document
lifecycle verbs and `initDocuments`/startup replay (`44888cd`) — a
mechanical, verbatim extraction, independently verified byte-identical
at every call site. `DocumentSidebar.tsx`/`Sidebar.tsx`'s pure helpers
moved to sibling modules — `documents/documentTime.ts`,
`documents/grouping.ts`, `sidebar/findingList.ts` (`c7f8b55`) — same
verbatim-move discipline. On the backend, all four SQLite stores
(`documents.py`, `folders.py`, `profiles.py`, `terminology.py`) now
share `app/services/_sqlite.py`'s `connect()` (context-managed
connection + `PRAGMA foreign_keys`) and `migrate_columns()` (idempotent
`ALTER TABLE ... ADD COLUMN` guard), replacing four near-identical copies
(`a363cbd`). The Ollama and OpenAI-compat LLM providers were rebased
onto a shared `HttpChatProvider` skeleton (`app/checkers/llm/_http_chat.py`)
that owns the "POST payload, stream lines, accumulate progress" shape
common to both, leaving each provider only its endpoint path and
response/line parsers (`7a5b75c`); their 15 existing tests passed
unmodified against the rebased implementations.

**Dedup.** A new `app/api/validation.py#validate_name` replaces four
near-duplicate strip-and-reject-empty blocks across
documents/profiles/folders/terminology, and closes a real gap: an empty
`preferred` term could previously be stored via the API (`3093eb7`).
Backend logging: every provider/LLM/auto-title failure site that used to
fail silently now logs via a module logger — LLM check failures, failed
auto-title generation, provider model-discovery failures, the Ollama
availability ping — additive only, no client-visible behavior changed
(`34bd032`). `BUILTIN_ENV_KEYS` (`core/config.py`) is now the single
`{provider: ENV_VAR_NAME}` map for the three built-ins with dedicated
env keys, consumed by `main.py`'s provider factory instead of repeating
the literals (`fe1dafe`). Frontend: `persistConfig` is now one object
the store and its tests both import (no more a hand-copied literal that
could drift from the real `persist()` options); a stray `PersistOptions`
cast was dropped; a stranded profile-apply suppression flag on the
`getProfiles().catch()` path is now consumed; the dead `scheduler.checkNow()`
was removed with its only caller (a test) (`028f93f`, `24387ca`).

**Sanctioned UX fixes** (owner-approved deviations from the usual
cleanup-only freeze, package E of the triage): `TerminologyView` gained
an error surface (`useCrudError`) where none existed before — a failed
domain/term create/rename/delete previously failed silently
(`ef355c9`). Every menu/popover in the app (document ⋯ menu, folder ⋯
menu, domain multi-select, LLM selector's advanced panel) now dismisses
on outside-click via one shared `hooks/useDismissOnOutsideClick.ts`,
replacing three slightly-inconsistent ad hoc listeners, some of which
previously closed on mouse-leave instead (`ef355c9`). `RulesView`'s
single error slot was accidentally split into two independently-set
slots by the `useCrudError` extraction, breaking its original
cross-clearing semantics (a stale load error could survive a successful
save); caught by review and fixed same-day by extending `useCrudError`
additively with `fail`/`clear` and routing both the load and save paths
through one instance (`12747b8`). `FolderDefaultsDialog` now refreshes
the folder list on a 404 save failure and disables the profile select
while its options are being refetched after a language change
(`468be1e`), which also routes `rename_folder`/`set_folder_defaults`
responses through the existing `_pruned` helper so they never echo a
dangling profile/domain reference, matching `list_folders`.

**Folder names, case-insensitively unique.** Folder name ordering was
already `COLLATE NOCASE`, but the `UNIQUE` constraint backing it was
case-sensitive, so `"Blog"` and `"blog"` could coexist. `FolderStore._migrate()`
now also creates `idx_folders_name_nocase`, a `UNIQUE INDEX ... COLLATE
NOCASE` — skipped with a logged warning if a pre-existing database
already has case-duplicate names, so the migration can never crash
startup (`a363cbd`). A rehearsal against a copy of the live database
found zero case-duplicates, so the index is created in practice.

**Anchoring test hardening** (`50491a7`, fix `ead8c89`): additional
pinning tests for ambiguity, whitespace-tolerant matching, and fuzzy
boundary behavior in `anchoring.py`'s quote-resolution tiers; a review
finding that one test wasn't actually reaching its intended tier was
fixed so the assertion is mutation-killable.

**Gates at close**: frontend `npx vitest run` → 238 passed (24 files);
backend `uv run pytest -q` → 709 passed. Both suites green on
`codebase-cleanup` at `ead8c89`; docs (this entry + the two architecture
docs) commit on top, then the final whole-branch review and PR against
`main` for independent review, per this iteration's deviation from the
usual commits-on-main convention.

**Merged** as PR #10 via rebase merge — main head `7a75e2c`. Note for
hash archaeology: the rebase rewrote all 20 branch commit hashes, so
the per-commit pointers cited above refer to the original branch
commits, preserved in PR #10's history
(https://github.com/saigyo/fabulous-writing/pull/10). Copilot review:
two minors — the sqlite-handle one fixed on the branch, the zh-colon
one declined with rationale (matches the catalog's convention). CI on
merged main: green.

## 2026-07-25 — Multi-user capability & authentication: design spec

**Goal**: prepare the app for a limited set of real users, ahead of a
Fly.io deployment with Supabase Auth. This iteration produced a design
spec only — no code.

**Spec**: `docs/superpowers/specs/2026-07-24-multi-user-auth-design.md`,
merged as PR #14 (squash, main head `7ea93ba`; the branch's 20 commits
and the full review history stay in the PR). Sub-project 1 of three:
this covers the multi-user foundation plus local email/password auth;
Supabase Auth integration and the Fly.io deployment each get their own
spec → plan → implementation cycle.

**Shape of the design**: users with basic/premium tiers and a separate
admin flag; the permission model layers onto the *existing* two-
dimensional LLM selection (quality tiers × provider/model) and
**degrades gracefully** rather than erroring, so the global built-in
profiles stay usable by every tier; daily quotas plus a config-only
admin spend ceiling; per-user and server-wide concurrency caps; document
size limits; an append-only `llm_usage` ledger recording the dimensions
that cannot be backfilled later; ownership isolation with `owner_id
NULL` marking global built-ins; local auth behind a pluggable
`TokenVerifier` that Supabase later replaces without touching the
request path; an admin view in the existing view-switch and an operator
CLI for recovery and incident response.

**Review**: two full security/coherence passes by an opus subagent and
eleven Copilot rounds. The first opus pass found seven Important
security items (notably that `/api/suggestions` and name generation
would have bypassed tier policy and quota entirely); the second returned
NOT READY on three schema-grounded Criticals — inline `UNIQUE`
constraints on `folders.name` and `profiles(language, name)` make
per-owner uniqueness impossible without table rebuilds, and the proposed
partial index would have failed on the seeded `Standard` × 7 languages —
plus a Critical of its own making: the backpressure delay had to be
pinned as non-blocking, since a `time.sleep` on the reject path would
stall this single-process asyncio backend for every user. All 23 Copilot
findings and both review rounds were addressed on the branch.

**Planning** (same branch, PR #15): a milestone roadmap
(`docs/superpowers/plans/2026-07-25-multi-user-roadmap.md`) fixing six
milestone boundaries — auth core, enforcement + frontend auth, ownership
isolation, tiers, metering, admin UI — ordered by one constraint: after
every merge `main` must be a working application, which is why
authentication is built before it is enforced and why enforcement ships
together with the frontend that satisfies it. Each milestone gets its own
branch, PR and detailed plan, the latter written just before that
milestone starts so it can use what the previous one revealed. The first
of those, `2026-07-25-multi-user-m1-auth-core.md`, is included here: ten
TDD tasks with complete code for the users/audit tables, bcrypt hashing,
pinned HS256 tokens, per-request identity, login with backoff, the admin
API, the fail-closed bootstrap, and the operator CLI. Writing it caught
two defects before implementation: an HS512 test token signed with a
40-byte key would have tripped the zero-warnings pytest gate, and the
login throttle's table was unbounded against attacker-supplied keys.

**Next**: M1 implementation on branch `multi-user-auth-core`.

## 2026-07-25 — M1: multi-user auth core (users, local login, admin API, operator CLI)
Commits: `e7f19ec`..`8a83b76` + docs commits

Implemented the ten-task plan from the previous entry on branch
`multi-user-auth-core`. **This milestone authenticates no existing
endpoint** — `documents`, `folders`, `checks`, `profiles`, `terminology`,
`rules`, `providers`, `routing`, `suggestions`, and `languages` all stay
exactly as unauthenticated as before, so `main` keeps working against the
current frontend unchanged. Enforcement, together with the frontend that can
satisfy it, is M2.

Delivered: `users`/`admin_audit` SQLite tables and a `UserStore`
(`app/services/users.py`), emails unique and looked up case-insensitively
via `COLLATE NOCASE`; `app/core/auth.py` — fail-closed `FW_AUTH_SECRET`
resolution (min 32 chars, optional dev-only ephemeral secret), bcrypt
password hashing with a dummy-hash timing equalisation so an unknown email
costs the same as a wrong password, a 72-byte bcrypt input ceiling enforced
by raising on the write path and returning `False` on the read path, HS256
token issue/verify pinned to exactly one algorithm and validating
`exp`/`iss`/`aud`/`iat` (60s future leeway), and a `TokenVerifier` protocol
that returns the local `users.id` in every mode — the seam Supabase Auth
will later slot into without touching the request path. `app/api/deps.py`
re-reads the user row on every request rather than trusting token claims,
so deactivation and de-admin take effect immediately with no token
revocation machinery; every auth failure collapses to one generic 401.
`app/api/auth.py` — `/api/auth/login|me|password` plus `LoginThrottle`,
thread-safe per-(email, client IP) exponential backoff with forwarded
headers deliberately ignored and a soft size cap that exempts actively-
blocked entries so an attacker can't spray throwaway emails to reset a
victim's backoff. `app/api/admin.py` — `/api/admin/users` list/create/patch
with `require_admin` attached at router level (so future admin endpoints
inherit the check by construction), one audit row per changed field, and
the config-only `auth.allow_additional_admins` switch never reachable
through the API. `app/services/seed_admin.py` plus `create_app` wiring
bootstrap the first admin from `FW_ADMIN_EMAIL`/`FW_ADMIN_PASSWORD` only
while `users` is empty; startup fails closed on a missing/short secret,
missing/short bootstrap credentials, or a non-local `auth.mode` — only the
last of which is checked before the auth-owned tables (`users`,
`admin_audit`) are created; the terminology, document, folder and profile
stores create their own tables earlier still. `app/manage.py` — the
operator CLI (`python -m
app.manage`) for password and access recovery without a working web
session; passwords are never accepted as argv arguments; every CLI mutation
is audited with `actor_id=None`.

One deviation worth recording: `app/main.py`'s module-level `app` is now
built lazily via a PEP 562 `__getattr__` rather than eagerly, because the
eager form ran fail-closed startup checks as a side effect of merely
importing the module (including in test files, before fixtures set a test
secret). `uvicorn app.main:app` is unaffected.

**Gates**: backend `uv run pytest -q` → 817 passed (up from 711 at the
branch point), zero warnings. Frontend regression check (`npx vitest run &&
npx tsc --noEmit && npm run lint && npm run build`) → 238 passed, no type
errors, no lint findings, build succeeded — this milestone did not touch
the frontend, so this was confirmation of no regression, not new coverage.

Documentation for this milestone (this entry, `docs/backend-architecture.md`,
and the root `README.md`) closes the loop `app/core/auth.py`'s
`resolve_auth_secret` docstring already promised: the `openssl rand -base64
32` guidance now lives in both `config.example.yaml` (Task 7) and the
README (this task).

## 2026-07-25 — M1: final whole-branch review fixes
Commits: this commit (on top of `8ac966b`)

A cross-cutting review of the whole `multi-user-auth-core` branch (817
tests, zero warnings) found two Important issues and six cheap Minors,
fixed here in one pass. **Important**: the README's Quick start no longer
produced a working backend — `create_app` now fails closed without
`FW_AUTH_SECRET`/`FW_ADMIN_EMAIL`/`FW_ADMIN_PASSWORD`, but the documented
`uv run uvicorn ...` command and the "fully working installation" /"works
exactly as before" claims predated that gate. The three variables are now
part of the Quick start block itself (verified by actually constructing
`create_app` against a `tmp_path` database with only those variables set,
and confirming it still fails closed without them); the Authentication
section's duplicate command block was folded into a cross-reference instead
of repeating it. **Important**: `LoginRequest.email` (and `UserCreate.email`
for symmetry) had no length bound, so an unauthenticated caller could park
an arbitrarily large key in `LoginThrottle` for up to `entry_ttl`; both now
cap at 320 (RFC 5321), and `_throttle_key` truncates defensively as a second
layer independent of request validation.

**Minors**: `docs/backend-architecture.md`'s module map still said "four"
SQLite stores after `users.py` became the fifth (`_sqlite.py`'s own
docstring was already fixed in `f6a65e1`); `seed_admin`'s short-password
path raised a bare `ValueError` instead of `AuthConfigError` like every
other startup gate, which would slip past an operator wrapper that only
catches the latter (`test_seed_admin.py` updated to match — it asserted
`ValueError`, which would otherwise have started failing since
`AuthConfigError` subclasses `RuntimeError`, not `ValueError`); both
`app/api/auth.py`'s `LoginThrottle` docstring and the architecture doc
credited an explicit `blocked_until` check for exempting an actively-
blocked entry from the TTL sweep, but `_prune_locked` has no such check —
the exemption is a consequence of `__post_init__`'s `max_delay <=
entry_ttl` invariant, so both places were reworded to say that instead of
adding a redundant (and untestable-without-violating-the-invariant) branch;
`check_password` now catches the `ValueError` `bcrypt.checkpw` raises on a
malformed (non-empty) stored hash, matching its own "never raises"
docstring — unreachable via `hash_password` today, but not via a future
Supabase-era migration or hand-edited row; `app/main.py`'s lazy PEP 562
`__getattr__` for the module-level `app` (the line deciding whether
`uvicorn app.main:app` works at all) had no test, added one against a
sentinel factory so it never constructs a real app; and this entry plus the
one above account for the docs commit (`8ac966b`) and this fix commit that
the milestone's original commit-range note omitted.

**Gates**: backend `uv run pytest -q` → 822 passed, zero warnings.
Documentation-only changes, so the frontend gate was not re-run.

Full detail: `.superpowers/sdd/m1-final-review-fixes-report.md`.

## 2026-07-26 — M2: authentication enforced on every feature router
PR: [#23](https://github.com/saigyo/fabulous-writing/pull/23) — rebase merge,
35 commits, branch `multi-user-m2-implementation`.

*Referenced by PR rather than by commit range from here on.* Both rebase and
squash merges rewrite a branch's SHAs, so any range recorded before the merge
is stale the moment it lands — this entry originally read
`d111691..45bc400`, and neither SHA exists on `main`. The PR number is stable
and carries the full commit list and the review history besides.

M1 built accounts, local login, and a `TokenVerifier` seam without wiring
either into a single existing endpoint. M2 closes that gap: `documents`,
`folders`, `checks`, `profiles`, `terminology`, `rules`, `providers`,
`routing`, `suggestions`, and `languages` now all require a caller, and the
frontend ships with the login gate, the bearer transport, and the account
menu needed to satisfy it — the one PR where backend enforcement and its
frontend could not be split without leaving `main` broken in between.

**Backend.** `app/main.py#create_app` attaches `Depends(get_current_user)`
at router-level inclusion for every feature router, rather than editing each
router file, so a router added to the list later inherits enforcement by
construction; `test_auth_enforcement.py` walks the app's actual route tree
(not just the OpenAPI schema, which silently omits `include_in_schema=False`
routes) to keep that true, with an explicit allowlist of exactly `GET
/api/health` and `POST /api/auth/login`. `TokenVerifier.verify` changed
return type from a bare `int` to a `VerifiedToken` dataclass (`user_id`,
`issued_at`), which is what makes the second revocation lever possible:
`users.password_changed_at` (new column, additive migration) is compared
against a token's `iat` in `get_current_user`, so a password change
invalidates every outstanding session for that user with no token-identifier
tracking at all. `cors.origins` moved from implicit to config-driven
(`CorsSettings`, default still `["http://localhost:5173"]`), since a
frontend served from anywhere else now needs its origin allowed explicitly.

**Frontend.** A new `auth/` module: `session.ts` (login/logout/
expireSession/restoreSession, a generation counter that supersedes stale
async completions), `LoginGate.tsx` (renders the login form until
`authStatus` is `'authenticated'`), and `AccountMenu.tsx` (signed-in email,
password change, log out). `api/client.ts` attaches `Authorization: Bearer
<token>` in one place (`authHeader()`) and routes every 401 through one
handler, scoped to the token that produced it so a stale rejection can't
tear down a session that already replaced it. The SSE check-events reader
was rewritten from `EventSource` to `fetch()` + `ReadableStream` +
`AbortController` (`eventsource-parser` handles wire framing only) —
`EventSource` cannot carry an Authorization header at all, and a full SSE
client would have reconnected automatically or missed a 401 mid-stream,
both wrong for a one-shot check. Logging out or a user change purges the
persisted store and the document buffer; re-authenticating as the *same*
user (Task 8's silent re-auth after a password change) deliberately does
not, so locale/current-document/collapse state survive it.

**Component tests adopted, reversing the 2026-07-12 "keep no-component-test
convention" triage.** The reversal is deliberate, not drift: M2 added the
first components whose *behaviour* is security-relevant — `LoginGate`
deciding not to render the app at all, and `AccountMenu` not signing the
user out over a mistyped current password — and neither property is
expressible as a pure function without contorting the design. Task 7 added
`@testing-library/react` and `@testing-library/user-event` for it.

**XSS audit** (spec §8's two client-side rules, now binding since M2 puts a
bearer token in `localStorage`): grepped the whole frontend for
`dangerouslySetInnerHTML`, `innerHTML`, `<a `, and dynamic `href`/`src`/
`window.location` assignment. **Clean** — none of the four patterns occur
anywhere in `frontend/src`; every user- or LLM-sourced string (findings,
suggestions, messages, document names, terminology) renders as React text
content, never as markup or a navigable URL.

**Verified by running it** against a scratch stack (backend on 8001 against
a scratch db + scratch `config.yaml` for CORS; frontend built with
`VITE_API_URL=http://127.0.0.1:8001` and served via `vite preview --port
4199`; the owner's own 8000/5173 servers were never touched). All seven
behaviors from the plan held, including the two no unit test reaches: a
local-tier check (Ollama, `mistral-nemo:12b-instruct-2407-q6_K`) ran to
completion end-to-end over the new SSE reader, and a password change via the
account menu left the session signed in (silent re-auth) while the old
password was rejected on a fresh sign-in immediately after. A stale token
produces exactly one `/api/auth/me` call before falling back to the gate; no
stored token produces zero `/api/*` calls. There is no dedicated "cancel
check" **button** in this build; cancellation is wired to two paths, both
reaching `cancelCheck()` — a document switch (`documents/hydration.ts` calls
it before loading the next document) and session end
(`cancelInFlightCheck()` from logout/expiry). "Cancel mid-run" was verified
through the session-end path: logging out while a check was streaming
stopped it cleanly and the UI returned to the login gate with the persisted
blob cleared, no error. The document-switch path was not exercised in the
browser, though it invokes the same function.

**Fixed `frontend/scripts/capture-screenshots.mjs`**, a real entry point
(`npm run screenshots`; the README images come from it) that this milestone
broke twice over: its `api()` helper sent no Authorization header, and it
drove the UI via `page.goto`, which now lands on the login gate instead of
the editor. Logs in once via `POST /api/auth/login` with `FW_ADMIN_EMAIL`/
`FW_ADMIN_PASSWORD`, then routes *every* request — including `makeFolder()`
and the profile switch/restore calls, which had their own bare `fetch()`
calls bypassing `api()` entirely — through the same authenticated helper,
and drives the login form in the browser before the first shot. Verified by
running it end-to-end against the scratch stack: all seven screenshots
captured, scratch content cleaned up, and the Standard profile's LLM
settings restored.

**One accepted residual**, recorded in the architecture docs: token
revocation compares second-granularity timestamps with a strict `<`, so a
token issued in the same wall-clock second as a password change survives
for its remaining lifetime — the same granularity that lets the silent
re-auth's replacement token stay valid; closing it needs a per-user token
epoch, scoped to M3.

`/docs`, `/redoc` and `/openapi.json` are FastAPI-internal routes outside the
enforcement loop, so they were initially left anonymously reachable. That was
**closed before merge** at the owner's request: a new `environment` setting
(`dev` / `staging` / `production`, defaulting to `production`) means
`create_app()` registers all three only in `dev`; staging and production
return 404. They are not gated behind auth — they are not registered at all,
so there is nothing to probe.

**Ownership scoping is still M3.** Every document, folder, profile, and
terminology domain remains shared across every account; M2 answers who can
call the API, not whose rows they see.

**Gates**: backend `rtk proxy uv run pytest -q` → 848 passed (up from 822 at
the branch point), zero warnings. Frontend `npx vitest run && npx tsc -b &&
npm run lint && npm run build` → 356 passed (up from 238), no type errors
(root `tsconfig.json` is solution-style, so this milestone's plan updated
the gate to `tsc -b`; `tsc --noEmit` checks zero files against it and always
passes), no lint findings, build succeeded.

Full detail: `.superpowers/sdd/2026-07-25-multi-user-m2-enforcement/task-11-report.md`.

**Next**: M3 — ownership scoping (`owner_id` on documents/folders,
nullable `owner_id` + global built-ins for profiles/domains, 404-not-403
semantics) and the per-user token epoch that closes this milestone's
same-second revocation residual.

## 2026-07-26 — M3: ownership scoping, global built-ins, per-user token epoch

PR: [#26](https://github.com/saigyo/fabulous-writing/pull/26), branch
`multi-user-m3-implementation` (plan: [#25](https://github.com/saigyo/fabulous-writing/pull/25)).

**Why.** M2 authenticated every endpoint but scoped nothing: any logged-in
account saw every document, folder, profile, and terminology domain. M3
closes that — a caller now sees exactly what they created, plus whatever a
seeder made global.

**What.** A per-user `token_epoch` counter closes M2's documented same-second
revocation residual exactly (equality check against a JWT `epoch` claim,
rather than a wall-clock comparison) — `issue_token`/`VerifiedToken` both
gained the field, and the roadmap's Cross-milestone interfaces section was
updated to match. `documents` and `folders` gained enforced, required
`owner_id` scoping on every store method, with a foreign id 404ing exactly
like a missing one — never 403, which would leak that the id exists.
`folders` needed a guarded table rebuild to drop its legacy global
`UNIQUE(name)` and the inert `owner_id DEFAULT 1`, replaced by a per-owner
case-insensitive index. `profiles` and `domains` gained a *nullable*
`owner_id` instead: `NULL` is global — written only by the startup seeders,
never by an API create (which always assigns `owner_id=user.id`) — visible
to every caller but mutable only by an admin (`GlobalReadOnlyError` → 403,
one shared exception across both stores). `profiles` got the same guarded-rebuild treatment for its legacy
`UNIQUE(language, name)`, replaced by two partial unique indexes (SQLite
treats every `NULL` as distinct, so one composite index can't enforce global
uniqueness); `domains` never had a `UNIQUE` to drop but gained the matching
index pair. Both index creations are preceded by a duplicate pre-scan that
skips-with-a-warning instead of crashing startup on a pre-existing
case-insensitive collision. Seeders (`seed_terminology`, `seed_profiles`)
write with `owner_id=None` from a fresh install onward, so example content
is global from day one, never accidentally owned by whichever account
happens to trigger the first `create_app()` run. An owner decision made
after M2 shipped brought the in-memory check-jobs registry into scope too:
check ids are UUIDs (obscurity, not authorization) and findings carry quoted
document spans, so `JobManager` now tracks `owner_id` and a foreign job id
404s the same way a foreign document does. `is_global` (a `computed_field`,
never the raw `owner_id`) reaches every profile/domain response and drives
the frontend affordances: badges plus disabled/hidden controls for
non-admins on global rows in both management views, and a generation guard
on the two per-user domains fetches whose M2-era "no guard needed" comments
expired the moment domains gained an owner.

**Two facts worth recording precisely**, since an earlier plan draft got
both wrong: (1) the Standard profile's rename/delete guard is **403 for a
non-admin, 409 for an admin** — not a flat 409 for everyone — adjudicated
against spec §7.2, with the router checking the general global-row guard
before the Standard-specific business rule so a non-admin's rejection never
leaks that the row happens to be Standard. (2) `POST /api/checks` does not
filter `domain_ids` request-side; the terminology checker's store read is
itself owner-scoped, so a foreign domain id simply yields no findings.

**Deploy note**: pre-M3 tokens carry no `epoch` claim, and the verifier's
required-claims list now includes it, so every outstanding session is
signed out exactly once on upgrade — affected users just log in again.

**Verification.** Rehearsed the migration on a `cp`-only copy of the live
`backend/data/fabulous.db` (never opened, written, or pointed at from an
app instance; SHA-256 confirmed unchanged afterward): two `create_app()`
runs against the same copy showed identical row counts before and after
every table (`users` 1, `profiles` 26, `domains` 2, `terms` 23, `folders` 2,
`documents` 4, `profile_seed_markers` 7, `admin_audit` 0) — no row lost, no
unexplained addition, both partial indexes created cleanly with no
duplicate-skips needed on this data, `PRAGMA integrity_check` = `ok`, and
the second run changed nothing (idempotent). Logging in as the admin
against the migrated copy via the real API confirmed documents, folders,
domains, terms, and profiles matched the pre-migration data exactly (the
M2-deliverable check, inverted). Cross-user ownership sweep: a table-driven
test module over every id-addressable endpoint, plus a store-method audit
table — the structural answer to M2's recurring "guard applied to one
directory, not its neighbour" defect shape.

**Gates**: backend `uv run pytest -q` → 913 passed, zero warnings. Frontend
`npx vitest run && npm run lint && npm run build` → 379 passed, `oxlint`
clean, build succeeded.

**Review hardening (post-PR addendum, same PR).** A whole-branch final
review plus ten Copilot rounds on PR #26 (7 → 4 → 2 → 1 → 1 → 1 → 1 → 3 →
3 → clean) hardened the milestone beyond the plan: the global-read-only
rule was extended to the two `updateProfile` call sites the plan had not
named (`RulesView`, `ProfileSelector` — the fifth instance of the
guard-sweep failure shape, this time frontend); check-job retention became
per-owner and running-work-safe (finished-only eviction, 429 at running
capacity, failed request setup discards its job); the terminology domain
switch gained clear-on-switch plus a domain-identity guard against stale
starts and completions; same-user re-login (password change) now re-runs
the guarded domain fetches via a reactive `authGeneration` counter;
selection dropdowns disambiguate global from private name shadows in every
audited surface; the Japanese badge string was corrected from 標準
(standard) to 組み込み (built-in); and the reset route now answers 403
before the Standard-only 409, matching update/delete. Final state: backend
920 passed (zero warnings), frontend 397 passed, lint and build clean. The
git-ignored SDD scratch workspace was removed after the clean round; the
PR discussion and this entry are the durable record.

## 2026-07-27 — M4: tiered LLM access

PR: [#28](https://github.com/saigyo/fabulous-writing/pull/28), branch
`multi-user-m4-implementation` (plan: [#27](https://github.com/saigyo/fabulous-writing/pull/27)).

**Why.** M3 isolated *data* per user; M4 isolates *capability*. Until now
every authenticated account could run any provider and model and create
profiles and domains freely — untenable the moment accounts have different
plans. M4 makes what a user may run a config decision (`tiers:` in
`config.yaml`), enforced server-side, with the rule that a disallowed
selection never errors: it degrades, visibly.

**What.** `app/core/permissions.py` resolves every LLM request against the
caller's tier policy per spec §6.2 — walk down the quality ladder, walk up
if nothing below, fall back to a direct-only policy's first provider, or
skip at the no-LLM floor — as a pure function under exhaustive table tests.
One gate (`app/api/llm_gate.py::get_effective_provider`) fronts checks,
suggestions, and document naming; nothing else touches the provider
factory. Check responses and the SSE stream carry an `effective_llm` block
(requested vs. effective, `degraded`, `skipped`); suggestions degrade to
200-with-`skipped`; naming falls back silently. `/api/auth/me` gained the
policy payload (null = unrestricted) and feature list; `/api/routing` and
`/api/providers` per-entry `allowed` flags. Feature gates (`custom_profiles`,
`custom_domains`) bind creation only — existing private items stay editable
after a downgrade. Admin tier names now validate against the configured
tier keys instead of a code Literal. Config validation fails closed
throughout: `extra="forbid"` on every tier model *and* `Settings` itself
(release note: unknown top-level `config.yaml` keys now abort startup),
all-or-nothing per-tier `limits:` blocks, and unknown user tiers resolve
to the floor with a warn-once diagnostic. The frontend gates every
selection surface (header selector, profile editor, folder defaults) and
every create affordance through `auth/policy.ts` over the `/me` payload,
sends `llm_tier` so the server owns degradation — off-plan tiers
deliberately bypass the client-side availability skip — and shows
plan-aware notes (floor copy vs. server-unavailable copy split on
`llmDisabled`). With no `tiers:` configured, behavior is unchanged.

**Process.** Ten tasks, fresh implementer subagent each, review-gated; one
task fix round (a missing regression test for the unconstructible-provider
skip). The plan itself had been hardened through five Copilot rounds on
PR #27 (24 findings), which showed downstream: eight of ten task reviews
came back clean on the first pass. Final whole-branch review (Opus):
MERGE-READY, all findings Minor — one fixed (an unused unpack), four
parked with rulings recorded in the PR discussion (notably: the default
header tier renders as off-plan for restricted users until a clamp-to-best-
allowed lands, deferred to backlog). Guard tests mutation-verified;
reviewers independently re-ran mutations at every stage. Final state:
backend 995 passed (zero warnings), frontend 436 passed, lint and build
clean. The SDD scratch workspace was removed after the clean final review;
the PR discussion and this entry are the durable record.

## 2026-07-27 — M5: LLM usage metering

PR: [#30](https://github.com/saigyo/fabulous-writing/pull/30), branch
`multi-user-m5-implementation` (plan: [#29](https://github.com/saigyo/fabulous-writing/pull/29)).

**Why.** M4 decided *what* a caller may run; nothing yet decided *how
much*. Every account, tiered or not, could run the LLM checker without
limit — fine for a single admin, untenable once real per-tier accounts
share a server's provider budget and its wall-clock concurrency. M5 adds
the missing dimension: a per-run ledger, a daily quota, two concurrency
caps, and a size cap, all enforced through the same M4 gate rather than a
parallel check.

**What.** `app/services/usage.py` adds the `llm_usage` ledger (one row per
LLM-invoking run) and `UsageStore.reserve_llm_run` — one SQLite
transaction that sweeps stale `'started'` rows, inserts the new row
*before* counting (TOCTOU-safe serialization on the write lock), then
checks daily quota, per-user concurrency, and server-wide concurrency in
that order, committing only if all three hold. `app/api/llm_gate.py`'s
`get_effective_provider` grew from M4's pair into a 3-tuple, gated in a
fixed order: 422 → size cap (`document_too_large`) → `resolve_llm_selection`
→ provider construction → reservation — construction still precedes
reservation, so a run that can't even start never spends quota. A
concurrency rejection is the one path that still 429s (with `Retry-After`),
non-blocking backpressure only on the per-user flavor, never on the
server-wide one. A global `RequestSizeLimitMiddleware`
(`app/api/request_size.py`) enforces a byte budget derived from
`max_document_chars` ahead of parsing — registered before `CORSMiddleware`
so a 413 it raises still carries CORS headers — alongside the existing
per-endpoint character cap at `POST /api/checks` and document create/save
(oversized documents already on disk stay loadable; only new saves are
capped). `/api/auth/me` now reports `usage` (`used_today`/`limit`) and
`limits` (`max_document_chars`/`max_llm_document_chars`/
`concurrent_llm_runs`) alongside M4's policy payload — the frontend's only
source for quota/limit *numbers*; the `effective_llm` report itself still
carries only the skip *code*, a deliberate deviation from spec §6.4/§6.5
recorded in the roadmap. The frontend surfaces all of it: a header
quota-indicator (`used_today`/`limit`, hidden at the policy floor), a
sidebar character count with independent over-document and over-LLM-cap
notes, a shared `skipNoticeText` helper so the sidebar's skip note and a
suggestion's error text render identical copy for `quota_exhausted`/
`document_too_large`/`llm_unavailable`, a `refreshUser()` re-fetch after a
check or suggestion actually ran the LLM phase (via the same
registration-slot pattern `cancelSlot.ts` already used, to avoid closing
the `controller -> session -> documents -> hydration -> controller`
cycle), and a transient "server busy" notice on 429 that never touches
auth state.

**Release notes.**
1. A configured `tiers:` block now **requires** a complete `limits:` block
   per tier — startup aborts otherwise. (`TierSettings.limits` carries no
   default as of this milestone; a tier missing the block, or missing any
   of its three fields, fails config validation rather than silently
   inheriting an unlimited policy.)
2. LLM runs are metered: an `llm_usage` table records every run, with a
   daily quota, per-user and server-wide concurrency caps (429), and a
   character/byte size cap (413). Shipped defaults are inert for existing
   single-admin usage: 500 checks/day, 200k characters, 5 concurrent runs
   per user, 20 concurrent runs server-wide.

**Process.** Ten tasks (schema/reservation, gate integration, size caps,
`/me` payload, frontend display, this documentation task), each verified
against the milestone's spec sections and the M4 house style before the
next began. Invariant re-checks at this task's start confirmed the M4
gate discipline held under the new code: no route reaches
`app.state.provider_factory` outside `main.py`/`llm_gate.py`, every
`get_effective_provider` call site finishes its reservation in a `finally`
block (checks' `_run_llm`, suggestions, document naming), no route
constructs its own `UsageStore` counting outside `main.py` (construction +
sweep), `llm_gate.py` (reserve), and `auth.py` (`used_today`), and the
frontend still gates nothing on the API-level `allowed` flags (M4's
invariant, unchanged). **Gates** (final, after nine Copilot review
rounds): backend `uv run pytest -q` → 1080 passed, zero warnings.
Frontend `npx vitest run && npm run build` → 480 passed, oxlint clean,
build succeeded.

**Next**: M6 — admin UI (a fifth `activeView` gated on `is_admin`; user
table with create/edit/deactivate/reset over the existing M1 admin API).

## 2026-07-28 — Backend test-suite speedup (B8 emergency intervention)

**PR #31** (spec `docs/superpowers/specs/2026-07-28-backend-test-speedup-design.md`,
plan `docs/superpowers/plans/2026-07-28-backend-test-speedup.md`). Owner-ordered
"emergency intervention" between M5 and M6: the suite had reached 1,080 tests /
245.28 s locally (~10 min CI), and agent-driven workflows run it many times per
task.

**Three levers, no fixture-architecture changes.**
1. *bcrypt cost 4 in the test process* (245 s → 109 s). Measured 173 ms per hash
   at production cost 12 vs 0.7 ms at cost 4; every test app pays one hash in
   `seed_admin`, every login one verify (checkpw derives cost from the stored
   hash). New `_BCRYPT_ROUNDS = 12` constant in `app/core/auth.py` — bit-for-bit
   the previous `gensalt()` default — lowered to 4 by a session-autouse conftest
   fixture. Deliberately no Settings/env knob: production hashing strength has
   no config surface. Guard tests pin all three invariants (constant honored,
   test session at cost 4, production at 12), each mutation-verified.
2. *Deterministic `document_clock` fixture* (→ 99.3 s serial). The eight real
   `time.sleep(1.1)` calls (second-precision `_utcnow`) removed; assertions
   byte-identical; mutation-verified (`advance(0)` fails).
3. *pytest-xdist by default* (→ 28.2–29.0 s over three runs). `addopts =
   "-n auto --dist load"`; `-n0` is the serial escape hatch. `--dist loadfile`
   was measured first and rejected (47 s with a hard 40 s single-file floor in
   `test_check_api.py`); per-test `tmp_path` isolation makes the finer mode
   structurally safe (final review AST-scanned for cross-worker hazards: none).
   The exact CI coverage command was verified locally under xdist including its
   artifacts (badge job, `scripts/ci-summary.py`).

**Gates:** backend `uv run pytest -q` → 1,082 passed (1,080 + 2 guard tests),
zero warnings, 28.16 s. Frontend untouched. Watch item: the six wall-clock
assertions (`test_check_api.py` `< 0.3 s` etc.) under 4-core CI contention —
if one flakes, de-clock or pin serial, never widen the bound. Remaining B8
levers (schema/app scoping, CI caching, ResourceWarning cleanups) stay in the
roadmap Backlog, re-measured against CI after this lands.

**Next**: M6 — admin UI (unchanged from the M5 pointer).

## 2026-07-28 — M6: admin UI

PR: [#33](https://github.com/saigyo/fabulous-writing/pull/33), branch
`multi-user-m6-admin-ui` (plan: [#32](https://github.com/saigyo/fabulous-writing/pull/32)).

**Why.** M1 shipped the admin API, M2–M5 the enforcement, ownership,
tiers, and metering around it — but managing accounts still meant curl or
the operator CLI. M6 puts the M1 surface into the product: an admin view
as the fifth `activeView`, so user create/edit/deactivate/reset happens
where the admin already is.

**What.** One backend addition (the recorded deviation from the roadmap's
"frontend-only" line): `GET /api/admin/tiers` exposes the config-defined
assignable tier names — extracted into `_known_tiers()`, shared with
`_validate_tier_name`, inheriting the router-level `require_admin` by
construction and returning names only. Frontend: `ActiveView` gains
`'admin'`; the nav button renders only for `is_admin` users and the view
is conditionally mounted (`activeView === 'admin' && isAdmin`), so a
non-admin session issues zero `/api/admin/*` requests — structural, and
pinned by `App.admin-gate.test.tsx` including a forced-`activeView` test.
`AdminView` lists users and creates them; tiers are *required load data*
(`string[] | null`, creation disabled until `GET /api/admin/tiers`
succeeds — no hardcoded fallback that a custom-tier config would 422).
Row editing mirrors the server guards it cannot replace: self-row
admin/active controls disabled (server 409), promotion disabled with a
hint while `allow_additional_admins` is off (server 403), demotion of
others stays enabled; `ADMIN_MIN_PASSWORD_LENGTH = 12` pre-validates
resets client-side via the existing `passwordTooShort(min)` key. Rows keep
stable `user.id` keys with a draft-or-prop name input (no remount — a
typed reset password survives a name save); `save()` returns
`Promise<boolean>` so the reset field clears only on committed success;
`sessionGeneration()` guards every state write, pinned by two dedicated
turnover tests after the final review found the guard family unpinned.
14 new i18n keys ×7 catalogs. Architecture docs updated on both sides.

**Gates.** Backend `uv run pytest -q` → 1,085 passed (1,082 + 3), zero
warnings. Frontend 504 passed (480 + 24), oxlint clean, build green.
Guard tests mutation-verified (union pin, in-handler guards via a
commented fiber-props bypass — plain `fireEvent.click` on a disabled
button never reaches the handler in React 19 — and the
`sessionGeneration` family). E2E against a scratch backend (tmp DB, port
8123): admin login → tiers 200 → create 201 → tier PATCH committed →
non-admin 403.

**Next**: backlog pickup per the owner — B5+B7 (failure classification +
provider usage protocol) is the natural pair; B6 credit budgeting expects
its own spec section.

## 2026-07-28 — Backlog migrated to GitHub issues

With M6 rebase-merged (PR #33) closing the multi-user milestone series, the
roadmap's backlog table (B1–B9) moved to GitHub issues
[#34](https://github.com/saigyo/fabulous-writing/issues/34)–[#42](https://github.com/saigyo/fabulous-writing/issues/42),
label `backlog` — row text verbatim (dated owner decisions and binding
constraints included), B-numbers kept in the titles, B6 marked as depending
on B7 (#39). The roadmap rows are condensed to pointers. Standing mode from
here: new ideas get filed as issues informally; picking one up re-enters the
usual workflow (spec under version control → plan → review → PR), where its
constraints are restated. No parallel backlog doc.

**Next**: owner picks from the issue backlog — B5+B7 (#38 + #39) remain the
natural first pair; B6 (#40) follows and expects a full spec section.

## 2026-07-29 — B5+B7: ledger failure classification + real token usage (PR #45)

Implemented the combined B5 (#38) + B7 (#39) backend follow-up per the
spec/plan merged in PR #44, executed as six task-reviewed commits plus a
final-review fix wave on `b5-b7-ledger-telemetry-impl`.

**B5.** `llm_usage` gained `fail_stage` (`'request'|'provider'|'response'`)
and `fail_detail`, written only on the failed path — the store nulls both
for any other status by construction and enforces the enum in code (the
fresh-schema CHECK is interpolated from the same `_FAIL_STAGES` tuple;
migrated DBs get the columns via `migrate_columns`). A central
`classify_failure` in `llm_gate.py` maps exceptions to stages (httpx
transport / missing-key / 401-403 / botocore credential-class names →
`'request'`; JSON decode + the new `UnparseableResponseError` →
`'response'`; everything else `'provider'` with the class preserved) and
never raises. The checks-path hole closed: garbage LLM output now settles
`failed`/`'response'` instead of `'completed'` with zero findings, while a
valid empty envelope stays a success. `fail_detail` carries metadata only
(class, status, 200 whitespace-collapsed chars) — never document text;
guardrail mutation-verified.

**B7.** `LLMProvider.generate` returns `GenerationResult(text, usage:
TokenUsage)` across all five implementations; `None` means "not reported",
never 0, and absent telemetry is never an error. Real extraction: Ollama
(`prompt_eval_count`/`eval_count`, final done-object), OpenAI-compat
(`usage.*`; `stream_options: include_usage` only for built-in
openai/mistral), Claude (`response.usage`, `message_start`/`message_delta`),
Bedrock (Converse `usage`, streaming `metadata`, last-wins). All three call
sites settle real counts; checks keep the progress approximation as output
fallback only when the provider reported nothing, and an unparseable
response still settles the usage its `generate()` burned (carried on the
exception).

**Gates.** Backend `uv run pytest -q` → 1,125 passed (1,091 → 1,125),
zero warnings; 34 new tests incl. migration round-trip, per-provider
streaming/non-streaming extraction, the classifier unit table, and
endpoint settling with precedence pinning. Four guard families
mutation-verified. Frontend untouched. Final whole-branch review (Opus):
0 Critical, 1 Important (fail-stage enum single-sourcing) — fixed with
five bundled minors in the fix-wave commit, scoped re-review clean.

**Next**: PR #45 through Copilot review and owner merge; then #38/#39 →
Done and B6 (#40, credit budgeting) becomes unblocked on the B7 protocol.

## 2026-07-30 — B6: credit-based LLM budgeting (PR #47)

Implements #40 per the design merged in PR #46 (spec
`2026-07-29-credit-budgeting-design.md`, plan
`2026-07-30-credit-budgeting.md`), executed as seven task-reviewed
commit groups plus a final-review fix wave on `b6-credit-budgeting-impl`.

**Costing.** New pure `services/credits.py`: integer credits =
`ceil(round(source_weight × factor × (input + output_weight × output), 9))`
— the `round(…, 9)` kills binary-float phantom ceils, negative counts are
clamped per side, and `name` runs are free (`source_weight 0`). Pricing
lives in a new server-wide `credit_cost` block (factor chain model →
provider `default_factor` → global; per-provider `output_weight`), guarded
by `extra="forbid"`, `math.isfinite` on every coefficient, source keys
restricted to check/suggestion/name, provider keys validated against
configured providers.

**Ledger + enforcement.** `llm_usage.credits INTEGER` (nullable;
`migrate_columns`): the admission estimate (`ceil(chars/4)` input, `//4`
output) is written in the reservation INSERT and settled at `finish_run`
from the row's own provider/model/source — completed→actual (both-None →
estimate stands), failed→actual else 0, cancelled/abandoned→estimate.
Four calendar-UTC windows (`credits_per_{hour,day,week,month}`, ≥1
required per tier — fail-closed) are summed status-blind
(`SUM(COALESCE(credits,0))`) inside the insert-first transaction, hour→
day→week→month before the concurrency caps; exhaustion degrades
(`skipped="quota_exhausted"`), never 429s. `llm_checks_per_day` is gone —
a config still carrying it fails at startup (guard-tested), and the
counter-era TOCTOU/ordering/admin-warning/swept-rows/day-rollover guards
were restaged onto credit budgets, each mutation-verified.

**Surface.** `/me` usage is `{label, windows: [{window, used_percent}]}`
— tier label (`TierSettings.label`, "Admin" for admins) plus whole-percent
ceil capped at 100; no absolute numbers for anyone. Frontend header shows
`Label · N%` for the tightest window; tooltip and aria-label list every
window; `llmQuotaExhausted` became a plain string across all 7 locales;
~26 fixture files migrated.

**Gates.** Backend 1,181 passed (1,150 → 1,181), zero warnings; frontend
506 passed + clean build. Final whole-branch review (Opus): 0 Critical,
5 Important — all doc-accuracy or dead-guard-test issues, fixed in one
wave, scoped re-review clean. Breaking config change: `limits:` blocks
must swap the counter for credit windows (local `config.yaml` converted;
`config.example.yaml` documents it).

**Next**: PR #47 through Copilot review and owner merge; then #40 → Done.

## 2026-07-30 — B10: usage indicator hung below the header buttons (PR #49)

Frontend-only follow-up to B6 (#48): the `Label · N%` quota indicator
moves out of the header control row into a compact second-line caption
below the Check and account-menu buttons, right-aligned — absolutely
positioned off `.header-controls` at `0.72rem`, the same recipe as the
resolved-model caption below the LLM selector, so header height and the
control row's horizontal budget are untouched. Content, tooltip,
aria-label, and hide conditions unchanged; the account-menu popover
(z-index 20, opaque) overlays the caption when open. 507 frontend tests
green + clean build; `docs/frontend-architecture.md` updated.

## 2026-07-30 — B3: reusable accessible dialog pattern (PR #51)

**What.** One modal primitive (`ui/Dialog.tsx`) on the native `<dialog>`
element replaces the ad-hoc `.dialog-overlay` scrim: `showModal()` makes
the page inert (platform focus trap), Escape arrives as the `cancel`
event (`preventDefault` + `onClose` — React owns unmounting), backdrop
mousedown outside the panel's bounding rect dismisses (padding clicks
don't), body scroll locks with prior-value restore, and focus returns to
`returnFocusTo` (openers that unmount — menu items) else the mount-time
active element. `ui/ConfirmDialog.tsx` layers the confirm face on top:
Cancel autofocused, danger confirm, `dialogCancel`/`dialogConfirm` keys
in all 7 locales.

**Adoption.** FolderDefaultsDialog migrated (shell swap, fields
byte-identical); both `window.confirm()` deletes became ConfirmDialogs
with menu-toggle focus restore (plus the first component-test harness
for DocumentSidebar); the change-password form moved from the account
popover drill-in into a modal dialog with `PasswordForm` verbatim (M2
session guards byte-verified) and a `passwordOpen` session-turnover
reset; the admin own-row reset is now visible hint text
(`adminSelfResetHint`, 7 locales) instead of controls — the M6 abrupt
self-logout is unreachable from the table.

**Process.** 7 tasks via SDD (haiku/sonnet implementers, sonnet
reviewers), 3 fix rounds total (incl. one prettier-style-drift lesson:
repo has no prettier config — hand-dedent only), final Opus review found
2 Important cross-task gaps the per-task scopes couldn't see
(FolderDefaults lacked `returnFocusTo`; popover Escape guard shipped
uncovered) — one fix wave, scoped re-review clean. 507 → 523 frontend
tests, every guard mutation-verified; build + oxlint clean.

## 2026-07-31 — B1: per-user UI preference survival (PRs #59, #60)

**What.** Persisted preferences (`uiLocale`, `lastProfileByLanguage`,
`rulesCollapsed`, `currentDocId`, `docSidebarCollapsed`,
`docFoldersCollapsed`) moved from purge-on-user-change to per-user
localStorage namespaces (`fabulous-writing-settings:<user.id>`) that
survive logout, expiry, and user switches. The zustand `persist`
middleware came off the store — it writes storage on *every* `setState`,
which made four distinct cross-user clobber traps ordering-dependent —
replaced by an explicit layer: `prefsStorage.ts` (pure I/O, envelope
`{"state":…,"version":2}` kept zustand-compatible, per-field runtime
validation so a hand-edited blob can't crash `.includes` consumers,
token accessors) and `prefsPersistence.ts` (atomic defaults+blob
`loadUserPrefs` — the #34 leak impossible by construction — plus a write
subscriber gated on pref-field identity change AND signed-in user). The
token lives in its own key (`fabulous-writing-token`, readable at boot
before the user is known); the legacy mixed blob is deleted once at boot
(clean break, decided with the owner: nobody migrates, everyone signs in
once).

**The invariant.** One rule governs session transitions: pref fields are
bulk-reset/loaded only while `user` is null — `setAuth(null, null)`
*before* `resetSessionState()` on the way out (the old order would write
reset defaults into the departing user's namespace), `loadUserPrefs`
*before* `setAuth(token, user)` on the way in. The in-direction is
unobservable end-state-wise, so it's pinned by a subscriber capturing
`uiLocale` at the user null→non-null transition — both Opus plan review
and Copilot independently flagged that end-state assertions can't catch
it.

**Process.** Spec/plan PR #59 (Opus plan review *executed* the plan
end-to-end pre-merge, 8 findings; two Copilot rounds, 5 comments + 3
suppressed findings all fixed). Implementation PR #60 via SDD (5 tasks,
haiku/sonnet implementers, per-task reviews all clean on first pass),
final Opus whole-branch review: no Critical/Important, 4 minors (incl. a
leaking `vi.stubGlobal` throwing-localStorage that `restoreAllMocks`
doesn't undo — canary-verified) fixed in one wave, scoped re-review
PASS. 535 → 551 frontend tests, every guard mutation-verified; no
backend changes.

## 2026-07-31 — B11+B4: button font consolidation + split login gate (PRs #61, #62)

**The corrected premise.** #52 claimed the app lacks a global button
reset; design-phase exploration found `input, select, button { font:
inherit }` live since the first frontend commit (2026-07-03). The real
B3-era bug class was *font-size* — unsized buttons inherit the root 1rem
inside smaller-text surfaces — and `b9afdfe` had baked the false premise
into two comments. B11 became consolidation: the reset moved to
`index.css` (cascade-neutrality proven — App.css holds no other
element-level font rule), three dead duplicates and both false comments
removed, and an inheritance-model audit of every unsized-button candidate
found exactly one true violation: ConfirmDialog's buttons at 1rem beside
0.85rem body text, fixed color-free to preserve
`.confirm-dialog-danger`. Issue #52 rewritten with the diagnosis.

**The gate.** B4 rebuilt the login gate as a split shell (`GateShell`
wrapping all visible pre-auth states): accent-washed brand pane with the
relocated wordmark and a new `loginTagline` (7 locales, owner-final;
de/es deliberately adopt B2's informal register early — recorded so the
B2 sweep treats them as converted), form pane hosting the unchanged
card. Stacks under 720px with the wash kept; `min-height: 100vh` so
short viewports scroll — review measured the old fixed height clipping
content off-screen at 420×360. Roles/names untouched; 551 → 553 tests.

**Verification.** Scripted before/after Playwright sweep, 13 surfaces on
a scratch stack (:8001 tempfile DB + :4199 preview; CORS override and
hover-before-click traps caught by plan review before they cost an
implementer): 8 unchanged surfaces byte-identical via `cmp -s`, exactly
the 5 intended diffs. Final Opus review ran gates itself, compared all
seven tagline strings codepoint-for-codepoint, measured the 720–800px
wordmark band, and shipped with one Minor (stale doc line citation).
Zero per-task fix rounds across all five tasks.

## 2026-07-31 — B18: dark-mode audit (PRs #64, #67)

**What.** Dark mode now reaches every audited app-chrome surface via three mechanisms:
`color-scheme` declared per theme in `index.css` (UA form-control chrome,
scrollbars, and the default canvas follow the app theme; system colors
like ButtonText resolve per scheme — menus and dialog buttons became
readable with NO author button-color reset), `--bg-raised` defined in
both themes (was referenced-but-undefined; light fallbacks won
everywhere), and a fully classified hex sweep: all 63 hex-bearing
`App.css` lines got per-line verdicts, exactly five tokenized, semantic
palettes deliberately literal.

**The dropped fix.** The plan originally included `button { color:
inherit }`; plan review proved it harmful (light-mode `#000`→`#1c1c1f`
on ~8 surfaces, UA disabled-greying destroyed by cascade origin,
terminology Add button going dim) and unnecessary (ButtonText follows
color-scheme). Owner dropped it; a falsification clause named the
`:where(:enabled)` fallback — never needed, the dark matrix confirmed
readable menus empirically.

**Verification.** 24-surface both-themes before/after matrix: 9/12 light
pairs byte-identical, 3 exactly their enumerated token micro-diffs, all
12 dark pairs fixed. The final Opus review decoded the PNGs and
overturned two artifact claims: a "harness noise" diff was actually the
ConfirmDialog's UA outset bevel lightening under explicit
`color-scheme: light` (contract-permitted, reclassified), and the
editor's pre-existing light CodeMirror gutter in dark mode had gone
un-ticketed (now #66; amber-contrast follow-up is #65). The white
account-menu compositing artifact from the original report reproduced in
neither run — hypothesis recorded as unfalsified, not confirmed.

## 2026-07-31 — B18 follow-ups: held-back amber + CodeMirror dark theme (PRs #68, #69)

**What.** The two defects B18 parked as tickets are fixed. #65: the
held-back-suggestion amber (`#b45309`, 3.30:1 on dark `--panel`) became
the theme-aware `--held-back` token — light byte-unchanged, dark
`#f59e0b` at 7.7:1 (6.3:1 on the hover wash). #66: the editor follows
dark mode via `src/editor/theme.ts` — a compartment empty in light and
holding, in dark, a `dark: true` theme (CM's built-in dark chrome plus
token-aligned gutter) and a `themeType: 'dark'` highlight style built
from `defaultHighlightStyle.specs` with exactly two color substitutions;
`watchTheme` follows live OS flips via `matchMedia`.

**The trap the review caught.** The spec'd two-rule dark highlight style
would have silently stripped bold/italic/heading/link decorations in
dark mode: `basicSetup` registers the default style as a *fallback*, and
any main highlighter replaces it wholesale rather than layering.
Plan review proved it empirically (probed `highlightingFor` → null for
`strong`/`heading1`); the shipped style spreads the default's specs so
every non-color decoration survives, and a regression-guard test pins
both substitutions against future `@codemirror/language` reshuffles.
Two more review saves: the repo's vitest default env is node (tests
opt into happy-dom per file), and login auto-creates a document — the
driver's doc-count barrier had to capture-then-grow, not hardcode.

**Verification.** 28-shot both-themes matrix: all 14 light-rendering
pairs byte-identical (`cmp -s`, no declared exceptions — stricter than
B18); dark editor shots show dark gutter, visible caret/selection,
readable marks, accent link URL, decorations intact; the live-flip shot
is byte-identical to a fresh dark load. #65 verified by computed-style
probe (held-back states are LLM-gated, unreachable on the keyless
scratch stack). Final Opus review reproduced every contrast figure and
CM claim independently: APPROVED, 6 Minors — 5 fixed in a hardening
wave, 1 parked (doc-section nesting inherited from B18).

## 2026-08-01 — B2: informal UI register (PRs #72, #73)

de/fr/es/it moved to informal address (Du/tu/tú) for the 22 strings that
speak to the user (8 de, 10 fr, 3 es, 1 it — incl. the fr tagline
"Écris clair. Relu, pas jugé."); buttons, control descriptions, and
neutral statements untouched (adminSelfResetHint stays impersonal by
explicit ruling); en/ja/zh byte-identical. `i18n/register.test.ts` pins
the register in both directions (formal markers absent + informal
strings present; both sides mutation-verified). The task review caught a
live curly-apostrophe→period corruption in fr `scoreOutdated` that
tsc/vitest could not see — fixed and pinned full-string. Final review
APPROVED-WITH-MINORS (0C/0I/4M, all parked with rulings).
Spec: docs/superpowers/specs/2026-08-01-informal-register-design.md.

## 2026-08-02 — B17: single-container setup (PRs #75, #76)

The app became installable with nothing but Docker: one GHCR image
(multi-stage, Node 26 SPA build → `python:3.13-slim` runtime, ~1.77 GB,
layers ordered by change frequency), a re-runnable setup wizard
(`python -m app.setup_wizard`) that owns the `/config` volume and
regenerates `fabulous.env` + `config.yaml` whole on every run — provider
switching cannot leave a stale key behind — plus `fabulous.sh` for the
pull → setup → serve one-liner. Two dev-neutral backend hooks:
`FW_CONFIG_FILE` in `load_settings()` and `frontend.dist_dir` for
single-origin SPA serving (startup-enumerated file map; `/api/*` stays a
JSON 404). `/api/health` reports the version; the git tag is the single
source of truth (main declines direct pushes, so nothing can commit
version bumps back). Releases are deliberate: `release.yml` on `vX.Y.Z`
tags builds amd64+arm64, pushes to GHCR with a registry build cache, and
creates the GitHub Release only after a successful push.

The license work grew teeth once the image existed: bundling the
Hunspell dictionaries is exactly the distribution the repo had
deliberately avoided (de is igerman98, GPL-2.0/3.0), so
`THIRD-PARTY-NOTICES.md` now carries full texts for all 118 shipped
components — locked Python set via a new `models` dependency group
(image install and inventory derive from the same lockfile), npm
production deps, hand-curated dictionary entries pinned to an exact
upstream commit — with a CI drift gate and a hard failure on any future
textless dependency.

Review rounds earned their keep. Final Opus review caught the notices
file having been generated on macOS: numpy ships per-platform wheel
license texts, so the file described `.dylibs` binaries the linux image
does not contain — regenerated in a linux container, and the collector
now refuses to run off-linux. A task review caught the licenses CI job
syncing without the models group (collector reads installed dist-info;
reproduced, fixed, proven in an isolated venv). CodeQL flagged the SPA
catch-all's `resolve()`+`is_relative_to` guard; rather than dismissing,
the route now serves only from a startup-built file map, removing the
taint structurally. Copilot rounds (8 posted + 6 suppressed findings,
all accepted) removed the uninventoried uv binary from the runtime image
via BuildKit bind-mounts, completed the de/fr/es dictionary files with
canonical GPL/LGPL/MPL texts (upstream ships grants that only reference
them), corrected the en identifier (WordNet, Ispell's
modification-marking grant, and a UKACD component nobody had listed),
and covered `frontend/public/` in the docker CI paths.

Verification: full e2e on a colima scratch stack (host port 8001) —
wizard smoke, health/version, single-origin SPA, login, a rules check
asserting `skipped_rules == []` (the 1.5 GB model layer genuinely
loads), SQLite persisting across container replacement, notices and
`/usr/share/doc` present in-image, clean teardown. Backend suite 1213
passed, zero warnings; guard tests mutation-verified. The PR itself
live-tested `docker.yml` (build + drift gate) and CodeQL, all green.
Post-merge: tag `v0.1.0` (first release; arm64 leg runs under QEMU),
one-time GHCR package-visibility toggle, follow-up issue for four
deferred minors (exact-pin license-checker, `latest` back-port guard,
env-file path under custom `FW_CONFIG_FILE`, `--proxy-headers`).

## 2026-08-02 — B24: provider-aligned LLM routing from the wizard (PRs #82, #83)

Direct fallout of the v0.1.0 acceptance test: a wizard-configured
Anthropic-only instance had working LLM checks only in English, because
the multi-provider default routing table pointed most language×tier
combinations at providers the instance did not have. The audit reframed
the issue — the seeded profiles were innocent (they resolve through
tiers); the broken layer was `routing.languages`, and worse,
`RoutingSettings` overlays built-in defaults for any language a config
does not mention, so a partial fix would silently resurrect stale
entries. The wizard therefore now emits the complete 7-language ×
4-tier table into the config it already regenerates whole per run.

Commercial providers get a live-verified tier column (all nine IDs
checked against real provider endpoints before implementation —
including the deliberate Mistral inversion: Medium 3.5 currently
outranks the confusingly-named Large 3, so quality=medium, carried as a
comment in the generated file). The local tier stays honestly on
Ollama. Choosing Ollama upgrades free-text model entry to a picker over
the live `/api/tags` list with a strong/fast split; the free-text
prompt survives as the unreachable-Ollama fallback, and pre-B24
basename model values resolve to their canonical installed tag on
re-run — the upgrade path Copilot's planning-round comment caught.

Review yield stayed high: plan rounds killed an inescapable Enter-loop
(a provider switch offering `claude-opus-5` as the Ollama default), a
vacuous validation test (the defaults overlay made "all 7 languages
present" always true — the fix asserts zh's entries, whose stale
default is DeepSeek), and ambiguous-basename mis-resolution in the
picker. The final Opus review added a language-linkage drift guard and
restored a dropped `ollama_base_url` assertion; the Copilot round on
the implementation added transport-level tests for the real
`/api/tags` adapter (previously only ever injected in tests), a
docstring accuracy fix, and a doc-header bump.

Verification: 47 wizard tests (injected IO, tmp_path, no network; 6
mutations), full suite 1242 passed zero warnings, and an e2e against a
locally built image asserting `GET /api/routing` reports every
non-local tier available with the expected models and local unavailable
with "Ollama not running". Follow-up filed separately: commercial
configs omit `ollama_base_url`, so the local tier cannot come alive
in-container even when host Ollama runs.

## 2026-08-02 — B25: local tier auto-discovers host Ollama (PR #85)

The small rider rounding out v0.2.0 with B24, done as a single PR
(spec + plan + code) proportionate to its one-line production change:
commercial-provider configs now also carry `providers.ollama_base_url`
— preserved from the existing config when present, defaulting to
`host.docker.internal` — so `GET /api/routing`'s Ollama ping probes the
host instead of the container's own localhost, and the local tier can
genuinely report available. Rider hardening: a hand-edited bare
`providers:` (YAML null) no longer crashes a re-run, and an explicit
null URL cannot produce an invalid config.

The instructive part was the reachability truth, which took three
corrections to get right. The plan review discovered host Ollama binds
127.0.0.1 by default and inferred container-unreachability; Copilot
then rightly flagged the resulting OLLAMA_HOST=0.0.0.0 advice as a
security hazard (unauthenticated API, whole-LAN exposure); and Markus
finally disproved the premise empirically — `curl
http://host.docker.internal:11434` from a container reaches his
loopback-bound Ollama, because VM-based Docker (Docker Desktop,
colima/lima) proxies from the host side of the loopback. Only native
Linux Docker's bridge routing cannot reach loopback-only binds. The
shipped docs now say exactly that, platform-differentiated, with the
wildcard bind explicitly discouraged. Lesson relearned twice this
week: verified facts plus plausible inference still lose to one real
container-level test.

Verification: 5 new tests + 1 updated (the B24 switch test now pins
keep-URL/drop-model), all mutation-verified incl. the two-arg-.get
regression and an expected-AttributeError null-guard signature; wizard
file 52 passed; full suite 1247, zero warnings. Also caught in the
wash: two implementer "pushed" claims that hadn't pushed, and a
vacuous-success hole in the controller's CI waiters (zero check-runs
for an unknown commit read as all-green) — the waiters now require a
minimum completed-check count.

## 2026-08-11 — B21+B26: runtime hardening + quickstart update story (PR #93)

Five deferred B17 runtime gaps and the stale-`latest` problem, shipped
as companions. The entrypoint's env-file path now derives from
`dirname(FW_CONFIG_FILE)` (override: `FW_ENV_FILE`) instead of a
hardcoded `/config/fabulous.env`; its parser tolerates CRLF edits and
fails fast on malformed lines — exit 78, naming file and line number
only, since the content may hold a mis-pasted secret (the old behavior
died inside `export` and echoed the line). `FW_TRUSTED_PROXIES` opts a
deployment into uvicorn's `--proxy-headers`/`--forwarded-allow-ips`,
so the login throttle keys on real client IPs behind a reverse proxy.
The wizard's re-run detection now keys on either surviving file, so a
deleted `fabulous.env` no longer discards the config's provider
prefills. `fabulous.sh serve` pre-checks the host port (the colima
trap: publishing a squatted port succeeds and the squatter answers),
auto-pulls before running — stale `latest` becomes an automatic
update, offline hosts warn and serve the cache — and prints the OCI
version label. README gained "Updating" and reverse-proxy notes.

New testing shape for this repo: the shell scripts are exercised by
the normal pytest gate, running the real scripts under /bin/sh with
stub `uvicorn`/`docker`/`nc` executables on a controlled PATH — no
Docker, no network, xdist-safe. Two traps found on the way: the
plan's `-p no:xdist` verification commands abort under the repo's
`-n auto` addopts (use `-n0`), and a mutation chosen for the
missing-env-file guard was red under dash but green under macOS
bash-as-sh (redirection failures on compound commands are not fatal
there) — shell-portable mutations only.

The final Opus review earned its keep: the CRLF guard test was
vacuous — `read_text()`'s universal-newline translation ate the very
`\r` under test; it now reads raw bytes and fails when the strip is
deleted. Copilot round 1 added the second loopback family to the port
probe (a `::1`-only squatter wins the browser's `localhost` lookup);
round 2's suppressed comments caught our docs claiming forwarded
headers are "ignored entirely" when unset — uvicorn 0.51+ processes
them by default with a loopback-only trust list, verified in the
pinned package, and `--forwarded-allow-ips` replaces rather than
extends that list. Posture unchanged, wording corrected everywhere.

Verification: 21 new tests (12 entrypoint, 8 fabulous.sh, 1 wizard),
every guard mutation-verified; full suite 1268, zero warnings; three
Copilot rounds to a clean 12/12-file read set; CI green throughout.
Deferred with rulings: parse-loop shell internals clobberable by
exotic env-file keys; `setup` stays pull-free by design.

## 2026-08-13 — B14: Supabase Auth as a selectable backend (PR #95)

Hosted Supabase Auth behind `auth.mode: "supabase"`; local stack stays
the default, byte-for-byte. Server-proxied: the frontend only ever talks
to our FastAPI; the backend speaks GoTrue via the official
`supabase-auth` package and verifies JWTs locally against the project
JWKS (ES256/RS256 only). Identity/authorization split: Supabase
authenticates, the local users table stays the sole authority
(`external_id` shadow rows, JIT-provisioned inside the verifier — the
`TokenVerifier` contract and deps.py untouched). Invitation-only entry,
password-reset emails, session-refresh engine, 7-locale reset/invite UI,
and the supabase.com setup walkthrough (`docs/supabase-auth-setup.md`).

M2 eviction in supabase mode: rotate at Supabase, revoke refresh tokens
globally, and bump a backdated `password_changed_at` checked by the
epoch-less fallback — access tokens older than the 60 s skew window die
instantly; the residual (tokens from the final window live to their own
TTL) is documented, not hidden.

Process: spec → Opus plan review (28 findings incl. an unrunnable
license step, a throttle-poisoning reset design, and a wrong async-test
convention — all pre-execution) → 8 SDD tasks, one fix round (uncaught
InvalidToken → 500s) → final whole-branch Opus review: 2 Critical no
task could see (admin PATCH password bypassed Supabase entirely; logout
left the refresh pair live in the store) + 5 Important, one fix wave,
re-review clean. Seven Copilot rounds, every comment real: adoption
race → atomic conditional link; https-only URL validation (loopback
exempt for B27); mode-switch invite/create reconciliation, then
password-rotation and pending-invite-proof hardening of that same
reconciliation; owner-bound persisted tokens against cross-tab account
mixing; refresh-response user guard; 30 s refresh floor; token_hash
moved from query string to URL fragment (server logs/Referer). Parked
as backlog: offline e2e stack (B27 #94), expired-invite resend (B28
#96).

Verification: 107 new backend tests + 24 frontend (1375 / 622 passing,
zero warnings, tsc + oxlint clean), every guard mutation-verified, CI
green across all eight rounds, all 13 review threads replied and
resolved.

Acceptance-test addendum (same evening): live run against a hosted
project + AWS SES surfaced two ops findings now in the setup guide —
SES Mail Manager SMTP accepts mail at the ingress (GoTrue reports
"sent") before its rule set runs, so a sandbox-blocked recipient is
dropped asynchronously with no visible error; and SES sandbox mode
requires per-recipient verification until production access lands.
Diagnosed via Supabase auth logs + ingress CloudWatch logs + SES
Send/Delivery metrics; guide §8 now carries both flavors and the
silent-failure checklist. A later live run against `uv run uvicorn
app.main:app --reload` found `seed_admin`'s supabase-mode bootstrap
crashing every real deployment at startup (`asyncio.run()` inside
uvicorn's already-running loop, since `import_from_string` imports the
app from *inside* `Server.serve()`, not before it as the removed
comment claimed); fixed by running the bootstrap coroutine on a private
worker-thread loop when a loop is already running.

## 2026-08-15 — B27: offline supabase e2e suite (PR #103)

The safety net before the invite/reset resilience bundle (B28/B29/B30):
an opt-in e2e suite that runs the B14 surface fully offline. Three
layers: a committed `supabase/` CLI stack definition (postgres, GoTrue,
Kong, Mailpit; ES256 signing keys; email templates carrying the
production fragment contract; signups off / invites exempt),
`scripts/e2e-supabase.sh` (start-if-down, stack reused between runs,
`--down` to stop, env plumbing, `pytest tests_e2e -q -n0`), and
`backend/tests_e2e/` — 12 tests over 5 flow files driving a **real
uvicorn subprocess** on 8001 through login (ES256/kid pinned against
the live JWKS), refresh, logout, password change with M2 eviction,
invite acceptance and password reset, with the email clicks done via
Mailpit's REST API. Run-unique identities (`<role>-<runid>@e2e.local`)
are the isolation mechanism on a reused stack; the default pytest gate
stays structurally Docker-free (`testpaths` pinned by a
mutation-verified guard). Plus a `workflow_dispatch`-only CI job.

The plan phase probed a live stack and pre-pinned what would have been
execution-time surprises: local GoTrue rejects `sb_secret_…` as an
admin Bearer (wrapper maps `FW_SUPABASE_SECRET_KEY` to the legacy
service-role JWT); `config.toml` path bases differ per key
(`signing_keys_path` supabase/-relative, `content_path` root-relative);
GoTrue's human-sized IP rate limits would 429 back-to-back runs as fake
401 regressions (`[auth.rate_limit]` widened); colima only shares
`$HOME` (bind mounts from outside silently become empty root-owned
dirs). Execution added two more: with `signing_keys_path` declared,
`gen signing-key` reads-before-writes and must not be shell-redirected
(pre-seed `[]` + `--yes`); and GoTrue honors the immediate parent
refresh token as retry tolerance regardless of
`refresh_token_reuse_interval` — reuse cannot fork a second session
family (identical child token returned), so the suite pins that
no-forking property instead of an unachievable 401 (Markus-approved
spec amendment; deliberately-not-asserted list also carries the 60 s
iat-leeway window and the silent-by-design reset throttle).

Process: spec → plan with live probe → Opus plan review (13 findings,
notably the rate-limit trap and the unpinned `testpaths` invariant;
executable re-review APPROVE) → 9 SDD tasks, one fix round (the reuse
semantics) → final whole-branch Opus review APPROVE (1 Important: a
reused stack keeps boot-time config — a false-green window no
task-scoped review could see; now documented in wrapper/README/arch
doc) + 6 minors, one fix wave, re-review clean.

Verification: 12/12 e2e across three runs (two reused-stack, one cold
start), GoTrue cleanup verified out-of-band via the admin API, default
gate 1410 passed zero warnings, 10 structural guards each
mutation-verified. CI workflow validated by dispatch after push.

## 2026-08-16 — B28–B31: invite/reset resilience bundle (PR #105)

The follow-up cluster B14 parked, shipped as one PR against the B27
safety net: admin invite resend (B28 #96), verify-once-retry-many
password confirm (B29 #97), per-session amr validation (B30 #100), and
per-email create serialization (B31 #101). Together they make enabling
Supabase's leaked-password protection safe — a GoTrue strength or
breach rejection no longer burns the one-time link.

Design was probe-first: the B27 stack disproved #96's central premise
before a line was planned (GoTrue happily re-invites pending
identities — same UUID, fresh mail, old link invalidated; the real
resend blocker was our own duplicate pre-check), pinned the amr shapes
(password grant → password, both confirm types → otp, refresh
inherits), and captured the weak_password error anatomy
(error_code + reasons: length/characters/pwned). Resend therefore
collapsed to one endpoint that lets GoTrue stay the pending-state
authority: only its email_exists maps to "already active"; rate limits
and misconfig report as 503, never a phantom resend.

The retry flow's two review rounds earned their keep. Round one found
a privilege escalation in the plan as written: the retry leg accepted
ANY verified session token as a rotation credential, bypassing the
account-menu's current-password proof — closed with an otp-only
session requirement (VerifiedToken now carries the session's amr
method set; confirm sessions are otp-minted, login sessions are not).
It also caught a dropped eviction branch (invite acceptances would
have left the confirm session's tokens alive) and rewrote the fake's
disproven-premise invite semantics before they could sink two tasks.
Round two corrected the design's own comfortable overclaim: the retry
token does NOT die at rotation — minted seconds before it, it sits
inside the 60 s iat-leeway window and lives to its natural TTL, the
documented B14 residual; rotation kills the refresh token. Code,
tests (a three-part lifecycle pin), spec, and architecture docs all
now state that honestly, including the replay-after-success window.

Execution: 9 SDD tasks, 3 fix rounds (route docstring honesty +
unpinned no-eviction-on-failure property the task reviewer found by
running its own mutation; a German quote-pair typo transcribed
faithfully from the plan's own text; final-wave rig-precision fix —
the B14 provider-guard test had silently lost its specificity because
the new amr guard fires first). Two implementer agents were killed
mid-task by API errors and resumed cleanly from working-tree state;
one implementer discovered the planned lock-serialization test was
mutation-insensitive (passed without the lock by scheduling luck) and
rebuilt it around an explicit event. EmailLocks ships with honest
bounds documentation (cap-pressure eviction window above 1024 live
entries) instead of an absolute "never evicted" claim.

Verification: backend gate 1455 zero warnings (55 new tests, every
guard mutation-verified — several re-verified independently by
reviewers), frontend 642 + tsc + oxlint, live e2e 14/14 twice
including a real GoTrue weak_password → retry recovery (the local
stack now sets password_requirements deliberately to make that
rejection reachable) and the full resend mail chain via Mailpit.
Parked with rulings: weak-422 four-site duplication, a
_finish_confirmed_rotation twin in the account-menu path, an inert
useCrudError formatter arg, and the stale-retryToken dead-end polish.
Post-merge operator step: enable leaked password protection in the
dashboard (new setup-guide subsection).

## 2026-08-16 — B32: deactivated-user guards for reset and resend (PR #107)
Commits: `491f3b4`…`caa1564` · Closes #106

Owner testing after PR #105 found that deactivating a user left the
password-reset flow fully engaged: mail sent, form usable, remote
credential rotated, and only then a misleading "link invalid or
expired". Three server-side guards close it. `reset-request` consults
the local store and answers inactive accounts with the identical
silent 204 — no gateway call, no mail, throttle slot still spent
(pinned by a mutation-sensitive test that moves the guard above
`record_failure` and watches a fourth request leak mail).
`reset-confirm` resolves the local row before any remote rotation on
the link leg — the one-time link still burns, but an inactive
account's Supabase credential is never rotated by this app — and both
legs answer known-but-inactive accounts with an honest 422
`account_inactive`: post-mailbox-proof, account state is no longer
enumerable information. The email fallback covers only adoptable rows
(`external_id IS NULL`), so a row linked to a different subject is
never consulted. `resend-invite` rejects inactive targets with 422
`user_inactive` before the not_linked check, email lock, and gateway
call. Frontend maps both codes to honest informal-register copy
(`resetAccountInactive`, `adminUserInactive`, ×7 locales); the
button-disable half had already shipped with B28 in PR #105.

Copilot earned its keep twice. Round one caught a genuine timing
side-channel in the shipped guard: the inactive branch answered
without the GoTrue round-trip, so response latency distinguished
inactive accounts despite the identical 204. Fixed by decoupling
delivery into a post-response Starlette BackgroundTask — every branch
now answers after local work only — with a raw-ASGI ordering test
pinning response-start before gateway-send. Round two produced zero
inline comments but three suppressed ones, all real (the read-set
lesson from PR #105 held): the Mailpit helpers' page-capped counts
(now `messages_count`, the query-scoped total, verified empirically
against the stack) and the sharp observation that the round-one fix
itself had weakened the e2e test's control-mail barrier — the
absence assertion could pass vacuously with the guard removed — now
covered by a bounded settle window.

Documented residual, deliberate: the guard fires pre-rotation, so a
burned link's verify_otp session is not globally signed out and its
GoTrue refresh token lives to natural expiry — fail-closed at our
layer, every local surface rejects inactive rows.

Process: spec → twice-reviewed plan (9 findings round one, APPROVE on
re-review) → 6 SDD tasks, all task reviews clean on the first pass —
a first for this repo, credited to the plan review absorbing the
defects earlier — final Opus whole-branch review APPROVE (enumeration,
rotation-site, and collision probes all held) with one 5-minor fix
wave. Verification: backend 1463 zero warnings, frontend 645 + tsc +
oxlint, e2e 15/15 locally and green via workflow_dispatch on the
branch. Parked with ruling: the `inactive_row` naming nit (cosmetic,
security-critical block already mutation-verified).

## 2026-08-16 — B15 PR1: database seam prep, all stores on the dialect-neutral contract (PR #108)

First of three PRs for B15 (#56): Postgres as a
configuration-selectable database backend, sequenced ahead of the
fly.io deployment (B16) so the hosted profile can stay stateless.
This PR is the behavior-neutral half: `app/services/_sqlite.py` grew
into the `app/services/db/` seam package — a documented connection
contract in `__init__.py` (qmark placeholders with the no-literal-`?`
invariant, mapping+positional `Row` access, `UniqueViolationError`
for UNIQUE violations only, the RETURNING-drain rule, transaction-
wrapping `connect()` vs caller-managed `raw_connect()`) with the
SQLite implementation in `sqlite.py`. All six stores now take a
shared `Database` instead of a path, and the SQL was unified onto the
common dialect PR2's Postgres backend will run verbatim: seven
`lastrowid` sites became `INSERT … RETURNING id`, the seed-marker
`INSERT OR IGNORE` became `ON CONFLICT DO NOTHING`, and every
`COLLATE NOCASE` (SQLite-only) became a `LOWER()` expression index or
lookup — semantics identical on SQLite (both ASCII-only), probed for
ordering and grouping, with legacy pre-B15 databases verified
compatible (their embedded NOCASE constraints and old index
definitions persist harmlessly). `reserve_llm_run`'s insert-first
TOCTOU discipline survived byte-for-byte apart from connection
acquisition and the RETURNING fetch, which the seam contract pins
before any commit/rollback.

Process: brainstorm settled four owner decisions (plain Postgres
orthogonal to auth mode, always-on CI lane, import tool in scope,
three-PR phasing); the plan absorbed nine Opus review findings before
execution and paid off the same way B32's did — all six SDD tasks
passed review first-try. The final Opus whole-branch review ran its
own gates and mutation probes (error mapping, email index, legacy
schemas) and returned APPROVE with a five-minor fix wave, including
de-vacuousing a pre-existing dead assertion in `test_folders.py` that
queried an index name renamed months ago — it now genuinely pins the
skip-with-warning migration guard. Two PR2 landmines went into the
spec instead of the code: plain `ORDER BY name` collates BINARY on
SQLite but by locale on Postgres, and `CREATE UNIQUE INDEX IF NOT
EXISTS` never replaces a legacy index definition. Copilot reviewed
31/31 files and returned zero comments, none suppressed — the first
fully clean round on a substantive PR. Verification: backend 1474
zero warnings (eleven new seam tests, mutation-verified error
mapping), frontend untouched and green (645 + tsc + oxlint). One
process footnote: the Task 2 implementer died mid-task on an API
connection error; resuming the same agent finished cleanly — the
ledger-and-report discipline made the recovery a non-event.

## 2026-08-17 — B15 PR2: the Postgres backend — pool, advisory-lock serialization, parametrized suites, CI lane (PR #109)

Second of three B15 PRs (#56): the Postgres implementation behind PR1's
seam. `db/postgres.py` carries the whole dialect: a psycopg 3 pool
(fixed 1–5, eager `wait()` so a bad DSN fails at boot with the variable
name and never the value, closed through a new app lifespan), qmark→`%s`
translation, a dual-access row factory, `UniqueViolation` mapping, and
canonical-DDL rendering so the six stores' `_SCHEMA` strings run
verbatim on both backends. Selection via `database.backend` (default
sqlite, untouched) with the DSN exclusively in `FW_DATABASE_URL` —
env-only, orthogonal to `auth.mode`. The correctness heart:
`reserve_llm_run`'s insert-first TOCTOU guard is not safe under READ
COMMITTED (write skew — every racing transaction sees only its own
row), so on Postgres the transaction opens with a global
`pg_advisory_xact_lock`, restoring the single-writer property SQLite
provides for free; `credits_used` gets a REPEATABLE READ snapshot for
the same per-statement-snapshot reason. Store suites are parametrized
`[sqlite, postgres]` (137 PG variants in schema-per-test isolation,
SQLite-specific tests pinned with stated reasons), topped by a PG-mode
API smoke and an always-on `test-postgres` CI lane running the full
suite against a postgres:17 service container.

The execution's one genuine discovery: the planned threading-based
race test for the advisory lock was mutation-INSENSITIVE — CPython's
GIL plus a fast loopback round-trip serialized the racers by accident,
so the test stayed green with the lock removed. The implementer caught
it, proved the real race with OS processes (7/8 budget overshoot
without the lock), and the shipped test now races 8 spawn-context
processes; the lesson (concurrency guards need process-level racers)
went into project memory. The plan review had its own first: the Opus
reviewer ran the plan's code verbatim against a live Postgres 17
before execution, catching a Critical that five duplicate pre-scans
used SQLite's bare-column GROUP BY leniency — invalid grammar on PG —
plus thirteen further findings, which is what made six of seven tasks
first-pass clean. The final whole-branch review probed secrets
discipline with a live bad-DSN boot under DEBUG logging (the password
never surfaces) and audited every read-modify-write path for PG
hazards.

Copilot went five rounds and earned its keep in every non-clean one:
two real inline findings (orphanable multiprocessing workers on test
failure; the CLI leaking the pool on in-process invocation), then two
real suppressed ones (the failed-startup pool cleanup guarded only by
an uncommitted probe — now a committed, mutation-verified close-spy
test; the committed plan still prescribing the abandoned threading
test — amended post-execution), then one suppressed (lifespan close
skipped on abnormal exit — now try/finally with a direct-lifespan
guard test), and in round four it independently rediscovered our
documented residual — the untested REPEATABLE READ statement — which
was then closed with the final reviewer's deterministic recipe: a
mid-loop commit through a second connection makes the window sums
diverge under READ COMMITTED ({'hour': 49, 'week': 1049}) and agree
under one snapshot. Round five: clean, nothing suppressed. Along the
way the licenses CI job caught the manifest drift for the three new
LGPL-3.0 packages, regenerated via the B17 container recipe.

Verification: default gate unchanged and Docker-free (1485 passed,
zero warnings, PG tests skipping without `FW_TEST_DATABASE_URL`); full
suite against live Postgres 1636+ passed with zero skips; frontend
untouched and green. Deliberate residuals, documented in the
architecture doc: sync stores block the event loop ~1–2 ms per query
in async handlers (threadpooled CRUD unaffected), and plain
`ORDER BY name` clauses follow the database collation on Postgres —
parametrized tests must not assert cross-case order through them.

## 2026-08-17 — B15 PR3: import-to-postgres and the operator docs — B15 complete (PR #111)

The closing B15 PR (#56): the migration path and the documentation that
makes the Postgres backend operable. `manage.py import-to-postgres`
(logic in `app/manage_import.py`) copies a SQLite deployment into
`FW_DATABASE_URL` — both sides get store-initialized schemas, three
up-front refusals (source-only columns from pre-B15 files, emails that
collide only under the target's own `LOWER()` folding, non-empty
target), an FK-ordered explicit-id copy streamed in bounded chunks,
transactional identity restarts, and per-table count verification
inside one all-or-nothing transaction. `docs/postgres-setup.md` covers
mode selection, the DSN and every password mechanism (percent-encoded
userinfo plus the libpq alternatives the verbatim-DSN design inherits),
the import walkthrough, and the honest pooling guidance.

Review pressure earned its keep at every layer. The pre-execution plan
review ran the importer verbatim against live Postgres and found a
Critical hiding in the plan file itself: the KELVIN SIGN test glyph had
silently lost two characters in an edit, making the collision test
vacuous — the fix mandates writing it as an escape, never a raw glyph.
The same review disproved the spec's own Supavisor rationale (the real
transaction-pooling breaker is psycopg's server-side prepared
statements, not the advisory locks, which are transaction-scoped and
pooling-compatible) and surfaced that psycopg_pool echoes a MALFORMED
DSN's value into its own error log — pre-existing since PR2, filed as
#110 rather than scope-crept. The final whole-branch review drove the
real CLI end-to-end on live Postgres and proved my own triage wrong:
what the ledger had parked as a cosmetic assertion nit was a fully
vacuous guard test — the non-empty-target refusal, the one check
standing between an operator and a populated production database,
could be deleted with the suite staying green. Fixed with
refusal-wording pins.

Copilot went three rounds, 7 inline + 10 suppressed findings, every
single one legitimate — the standout being round one's catch that
`setval` is non-transactional in PostgreSQL, so sequence changes
survived our rollback and quietly broke the all-or-nothing promise;
the importer now uses `ALTER TABLE … RESTART WITH` (catalog DDL,
probe-verified to roll back), pinned by a commit-fault test that fails
if anyone regresses to `setval`. Rounds two and three were
suppressed-only and still all real: source-of-truth drift syncs, a
target-init error-handling gap, and an unpinned bounded-memory
behavior (a fake-cursor test now rejects `fetchall` outright). Along
the way the owner spotted 12 unclosed-sqlite-connection
ResourceWarnings in the CI logs — investigation showed them pre-dating
B15 entirely (test files using `with sqlite3.connect(...)`, whose
context manager never closes); PR3's own new instance was fixed here
and the repo-wide sweep filed as B34 (#112).

Operational footnote: GitHub's API spent hours flapping 503s through
the review rounds. Replies and comments rerouted through REST, thread
resolution waited (the owner eventually clicked them through), and one
real casualty taught a lesson — `gh pr view` returned empty mid-outage
and a piped `gh pr edit` wiped the PR body, `Closes #56.` included;
rebuilt from the creation file and PATCHed back with verification.
Never pipe a fetched-then-edited artifact back without checking the
fetch succeeded.

Verification: default gate 1490 passed zero warnings (three importer
tests run PG-free); full live-PG suite green with 13 importer tests;
six mutation-verified guards in the import module alone. B15 is
complete across its three PRs — the app now runs on SQLite or managed
Postgres behind one seam, with a verified migration path between them.
B16 (fly.io) is unblocked with the stateless profile in hand.

Post-entry addendum, same PR: the owner live-tested the walkthrough and
hit a `ModuleNotFoundError` — the guide's commands lacked `uv run` (and
the `cd backend` context), which no test can catch because tests never
execute documentation. Fixed in the closing commit; the operator guide
now runs verbatim. A dress rehearsal with both real database files
(the current supabase-linked one and the pre-B14 local-users backup,
snapshotted read-only) had already imported cleanly into throwaway
schemas — counts, flags, FKs, and sequence continuation all verified,
no refusal or skip-index warnings on real data.

## 2026-08-18 — B36: least-privilege Postgres app role (PR #115)
Commits: `0234367`…`9739e4c` (+ this entry). Closes #114.

Production never connects as the Supabase admin role again: `fabwriting_app`
is a DML-only role — no DDL, no schema beyond `public`, `auth` unreachable at
the database level. The design pivoted on one probe made before the spec was
written: `CREATE TABLE IF NOT EXISTS` fails on the schema `CREATE` privilege
check *even when the table exists*, so the stores' idempotent startup DDL
cannot run under such a role at all. Hence `database.manage_schema: false`
(stores *verify* tables + migrated columns via the new `verify_schema` seam
helper and fail fast naming the remedy), the psycopg-free `app/schema.py`
home for `init_stores`, and the `init-db` manage subcommand as the explicit
admin-DSN migration step — deploy story: `init-db` first, then deploy.

The role and grants ship as the repo's first Supabase CLI migrations. What
began as CREATE-plus-GRANTs hardened, over one live-probing Opus plan review
(two rounds), an Opus whole-branch review, and five Copilot rounds, into a
convergent, self-asserting script: attribute re-assertion without touching
LOGIN/PASSWORD, loud rejection of memberships/ownership/database-level
privileges, revoke-then-grant at every ACL layer (objects, schema incl.
grant options, default ACLs), and a dynamic sweep rejecting direct grants on
any foreign schema. Every one of the 15 review-round findings was legitimate,
five of them suppressed-but-real (the rule holds); two of Copilot's literal
suggestions were deliberately adapted after probes — effective-privilege
assertions would false-fire forever on Supabase's PUBLIC-granted `net`
schema, and `db push` never re-executes a recorded migration, so drift
remediation means running the SQL manually. PG privilege tests build their
throwaway role in production order (default ACLs before tables) and are
leak-checked to zero cluster residue on every path, including partial
fixture setup — cluster-wide roles were this branch's recurring hazard (a
`DROP OWNED BY` teardown would have leaked one per run; caught in plan
review by a live probe).

Verification: default gate 1506 passed / 166 skipped, live-PG gate 1672
passed, both zero warnings; migrations verified rollback-guarded on PG 17
repeatedly, including re-apply against an activated role and flip-proofs for
each convergence claim. Not yet applied anywhere real (R8 follows
post-merge): the local stack's `public` schema turned out to hold no app
tables — the earlier B15 import is gone, so the local application starts
with `init-db`/re-import before the DSN flip; hosted follows the runbook.

## 2026-08-18 — B33+B34: backend hygiene — DSN log leak and ResourceWarning gate (PR #119)

Two small accumulated items bundled into one branch before B16, chosen over
three separate pipeline runs. B33 (#110): a syntactically malformed
`FW_DATABASE_URL` used to be echoed verbatim — password included, if a real
DSN was mangled — by psycopg_pool's own logger. `PostgresDatabase.__init__`
now parses the DSN with `conninfo_to_dict` before the pool exists; on
failure it raises a variable-name-only RuntimeError with `from None`, since
psycopg's parse message itself embeds the raw string. Both libpq DSN forms
are pinned against over-strict validation, and the malformed-DSN test stubs
`ConnectionPool` with a class that explodes on construction — asserting the
actual invariant (the value never reaches the pool) rather than the absence
of a log line. B34 (#112): the suite's 12-per-CI-run unclosed-sqlite
ResourceWarnings traced to just two sites (the issue's candidate list was
mostly stale — the audit was the enforcement run, not the grep); both now
use `contextlib.closing`, and a `filterwarnings` pin makes any future leak
fail the suite.

The pin needed three mechanism discoveries, all from the plan review's live
probes rather than the implementation: a ResourceWarning raised inside
`__del__` cannot propagate and reaches pytest only as
`PytestUnraisableExceptionWarning` via the unraisable hook, so that wrapper
must be promoted too; the GC-time error can surface AFTER the `N passed`
summary line, so mutation-verification is judged by exit code alone; and on
small selections xdist swallows the unraisable error entirely — a real leak
ran green three times under `-n auto` — so single-file verification is
`-n0`-only. One upstream leak (spylls never closes its dictionary handles,
bounded by the `_hunspell` cache) gets a message-scoped ignore, probed
unable to mask an unclosed sqlite connection. Copilot's single round-1
finding was real: the e2e opt-out via `addinivalue_line` mutated
session-wide filters, so a mixed `pytest tests tests_e2e` run would have
disarmed the gate for the main suite — replaced by path-scoped per-item
marks, with the session-end-GC limitation documented rather than papered
over. The final review's residual — secrets mangled into a *field* of a
valid-syntax DSN still echo via libpq's connect diagnostics — is out of the
whole-string scope and filed as B39 (#118).

Verification: default gate 1509 passed / 166 skipped, live-PG gate 1675
passed, both exit 0 with zero warnings; every guard mutation-verified (the
B33 pre-check in both directions, the B34 pin by reintroducing the leak).

## 2026-08-19 — B35: About dialog and dev instance badge (PR #120)

The 2026-08-17 incident — two pixel-identical instances, edits silently
landing in the wrong database — gets its one-glance fix. `/auth/me` now
reports `db_backend`, the exact fact that was invisible, auth-gated by
construction (`/api/health` stays byte-identical; its full-dict test guard
never moved). The frontend finally keeps the `version` it was already
fetching once per page load (`appVersion`, reset-surviving like
`authFeatures`, pinned two-pronged: deleting the exclusion-union member is
a type-level mutation only `tsc -b` can catch, while the realistic
regression — the field sneaking into `INITIAL_DATA` — fails the runtime
reset test; the Task 2 implementer tripped the plan's own vacuous-pin STOP
on discovering that split, which was the correct move against a plan that
had named the wrong mutation vector).

The visible half: an About entry in the account menu (wordmark rendered
aria-hidden so the dialog title keeps the accessible name; version with an
em-dash fallback — never a fabricated `dev`, which would invent the very
fact the incident turned on; SQLite/PostgreSQL display names with unknown
ids falling through verbatim; a hardcoded GitHub link with
`noopener noreferrer`; copyright), and a muted `dev · postgres` badge under
the wordmark — zero-click disambiguation, absent on genuine releases (the
`FW_APP_VERSION` release wiring was verified complete before planning), on
the login screen, and below the 1080px breakpoint where the wordmark
hides. Four new message keys across all seven locales; the technical
literals deliberately unlocalized. The plan review earned its keep twice:
16 pre-execution findings (this repo has no jest-dom — every sketched test
had to be rewritten to house idioms — and the required `db_backend` field
broke `tsc -b` across 27 inline fixtures that vitest, which never
typechecks, would happily have shipped red to CI) plus the min-height-68px
correction of a "fixed 50px header" claim both spec and plan had repeated.

Verification: backend 1511 passed / 166 skipped zero warnings, frontend
652 tests + oxlint + `tsc -b` build all clean; every guard
mutation-verified; final whole-branch review APPROVE with adversarial
leak/XSS probes (nothing renders pre-auth, no dynamic hrefs). Copilot
reviewed 47/47 files and generated zero comments — the project's first
fully clean round.

## 2026-08-20 — B16: fly.io deployment layer (PR #121)

The hosted demo instance now deploys from the repo with no undocumented
steps, and not one line of backend code or Dockerfile changed to get
there. `deploy/fly/` holds the machine definition (app
`fabulous-writing` in `fra`, pinned GHCR release image, config delivered
via `[[files]]` to `/fly/config.yaml` — outside the wizard-owned
`/config`, so the env-file probe resolves to a path that never exists
and fly secrets always win — scale-to-zero, `/api/health` check, 2 GB
VM) and the non-secret config (postgres + `manage_schema: false` on the
B36 app role, Supabase auth, single-origin serve, Anthropic-only routing
across all seven languages with the local tier honestly unavailable).
`backend/tests/test_fly_config.py` loads that config through the real
`Settings` model so a schema rename that orphans the deployment fails CI
— which now also fires on `deploy/fly/**` edits — plus value pins,
the `FW_CONFIG_FILE`↔`guest_path` cross-pin, raw-YAML routing-table
completeness (the B24 overlay makes settings-level assertions unable to
tell "listed" from "silently defaulted"), and a value-shaped secret scan
shared by both artifacts (names allowed, assignments banned). v0.5.0 was
cut *before* the branch existed, deliberately: it is the first release
carrying B36's `manage_schema` key, and releasing first meant `fly.toml`
could pin a tag that exists.

The review pipeline out-earned every prior story on a per-line basis.
Two probe-backed Opus plan rounds executed the plan's verbatim tests
against its verbatim artifacts pre-execution and caught the plan's own
secret-scan failing on its own comment, a YAML-anchor-breaking mutation
recipe, and — the round-2 self-correction — that round 1's suggested
`fdaa::/8` has host bits set, which uvicorn silently demotes to a
never-matching string literal: the shipped `fdaa::/16,172.16.0.0/12`
now carries a dedicated every-entry-parses guard, the only place that
failure mode is catchable offline. Six Copilot rounds then found five
genuine deployment-breakers in what looked like a done branch: plain
`fly deploy` creates TWO machines (Fly's HA default) against the auth
design's binding one-machine/one-worker precondition, so `--ha=false`
is now mandatory everywhere with a machine-count verification step; the
pinned `:v0.5.0` image tag didn't exist — release.yml strips the `v`,
registry-probed 200/404 — and the tag test now fullmatches the
v-stripped convention; and a bare `init-db` would have silently
initialized local SQLite (no config → `load_settings()` defaults →
`FW_DATABASE_URL` ignored), so the command now sets
`FW_CONFIG_FILE=../deploy/fly/config.yaml`. Suppressed comments stayed
real findings to the last round: `sb_secret_` and TOML-style `NAME =`
joined the secret scan (both mutation-verified), the secrets runbook
moved from argv to `fly secrets import` under `umask 077`/`mktemp`, and
the admin DSN is entered via `read -rs`. Round 6 read all nine files
and generated nothing, posted or suppressed.

Verification: backend 1529 passed / 166 skipped, zero warnings (18 new
fly-config tests, 11 guard mutations verified across the rounds); final
whole-branch Opus review APPROVE with a live uvicorn-0.52.1 trust-list
probe and a clean-tree mutation spot-check; CI green throughout
(CodeQL, test, test-postgres). The actual rollout is post-merge by
design (spec R5): `fly config validate`, first deploy, cold-start
measurement, and any runbook corrections land as a follow-up. #118
(B39) is flagged in the ops doc as the one known log-safety exception
and a pre-real-traffic gate.

## 2026-08-20 — B16 rollout: first deploy executed (PR #122)

The spec-R5 rollout, same evening as the merge, and the runbook held up
with zero deviations: `fly config validate` clean, `fly deploy
--ha=false` resolved GHCR `0.5.0` remotely and created exactly one
machine in `fra` (verified via `fly machine list`), `/api/health`
reported 0.5.0 with supabase auth features, and the boot itself was the
proof that `manage_schema: false` schema verification passes through
the `fabwriting_app` role against the hosted database. The machine's
own 6PN address (`fdaa:a1:…`) landed inside the trusted `fdaa::/16`,
validating the proxy-trust choice live. Browser pass (Markus): login,
About dialog showing 0.5.0 / PostgreSQL with no dev badge, a real
Claude-backed check, local tier honestly unavailable.

The database side needed almost nothing — a welcome surprise, verified
rather than trusted: the B36-era hosted application had already left
both migrations recorded, the role activated, and all nine tables
postgres-owned with correct app-role grants (DML yes, `public` CREATE
no, `auth` USAGE no — probed via read-only `supabase db query` before
touching anything), so `init-db` under the admin DSN reported the
schema up to date. Cold start measured by stopping the machine and
timing the auto-start round trip: **~32 seconds** to the first `200`,
comfortably inside the 60-second check grace — recorded in the ops doc,
no tuning needed. This PR carries the two commits the runbook itself
mandates: the real project URL in `deploy/fly/config.yaml` (fly-config
gate still 18/18) and the measured figure — and its CI run doubled as
the live proof of the round-1 Copilot fix, the backend gate firing on a
`deploy/fly/**`-only diff. Copilot: clean first round, zero posted,
zero suppressed.

## 2026-08-22 — PR #123: always-on fly machine (retro-entry)

Merged without its own entry, recorded here per convention: one day of
operation disproved scale-to-zero's idle premise — internet background
scans woke the demo machine constantly, so it paid for most of the
runtime anyway plus a ~32 s model-reload cold start per wake (502-risk
windows, a recurring proxy-unreachable dashboard banner). The config
flipped to `auto_stop_machines = "off"` + `min_machines_running = 1`
(~$11–12/month), Markus applied the equivalent `fly machine update
--autostop=off` live, and the PR made it deploy-durable with the test
pins updated and mutation-verified in both directions. Copilot's only
objection in two rounds was a false "future-dated" claim — its UTC
clock against the repo's CEST datestamps — adjudicated with a rebuttal
on the PR.

## 2026-08-22 — B40: activity/usage diagrams (PR #125)

The ledger became visible: every user gets **My activity** in the
account menu — runs by category (check/suggestion/name, failures
distinct), input/output tokens, and credits as stacked daily SVG bars
over 30/90/365 days — and admins get an all-users aggregate in the
admin section with a sortable per-user table that drills into any
individual screen. All of it reads the existing `llm_usage` rows: one
`GROUP BY day` per request through the db seam, UTC buckets
zero-filled, in-flight rows excluded everywhere, `/all` pinning both
projections to one snapshot via the `credits_used` transaction idiom
(guarded by a live-PG isolation test with a mid-method second-
connection write; sqlite's rollback-journal locking makes the same
race structurally impossible — verified empirically, documented at the
`BEGIN` branch). Authorization is layered: the client collapses
non-admins to their own subject before any fetch, and the admin-only
endpoints enforce independently.

The plan pipeline paid for itself before a line shipped: two
probe-backed Opus rounds executed the plan's verbatim tests against
its verbatim artifacts and caught, among 16 findings, two would-be CI
breakers — a `Literal[30,90,365]` query param that 422s on every
explicit `?days=` value on the pinned FastAPI/pydantic (now an
IntEnum), and a fixture asserting 250 tokens where the correct SQL
returns 350 on both backends, which also made a mutation vacuous.
Execution then ran four tasks with four clean reviews and zero fix
rounds; the final whole-branch Opus review (APPROVE) re-ran both
gates itself and swept authz, adversarial markup, and DST by
construction.

Interactive testing with Markus reshaped the visuals live: smaller
axis labels with an unclipped rightmost date and axis ticks;
locale-formatted dates (dd.mm.yyyy in German) via cached
`Intl.DateTimeFormat` with the UTC-midnight parsing trap engineered
around and later pinned by a west-of-UTC timezone test; and — after
he correctly rejected a 3:1-compliant single-hue ramp because its
steps became indistinguishable — a machine-validated 4-hue categorical
palette (violet kept for check, amber for failed; WCAG ≥3:1 on both
surfaces, CVD ΔE ≥17 adjacent) chosen from visual-companion mockups
and validated with the dataviz palette script, plus 2px surface gaps
between stacked segments. The best story is the drill-down scroll bug:
two plausible theories (scroll anchoring, table sizing) each fixed
something real but not the symptom; live Playwright DOM measurement
against the dev server found the truth — the absolutely-positioned
sr-only wrappers escaped the unpositioned scroll container and
extended the *document's* scroll range (scrollHeight 1323 vs 838
viewport), creating a second scroll context. One line
(`position: relative` on the container), proven live before commit
(1323 → 838) and re-verified after.

Copilot took 14 rounds to a fully clean read (5→2→1→2→0…0 posted, with
suppressed comments staying real findings to the end): the
auth-generation refetch gap, `per_user` leaking as `null` off `/all`,
request-keyed rendering against stale-frame flashes, a visible
data-table toggle for sighted keyboard users, `aria-sort`, row-header
semantics, a WCAG-failing error red (fixed via a new `--error-text`
token; the ~16 pre-existing failing sites became the B42 sweep, #129),
and the deferred all-users index became B41 (#126). Verification:
backend 1546 passed / 175 skipped zero warnings, live-PG 1719 passed,
frontend 684 tests + oxlint + `tsc -b` clean; 20+ guard mutations
verified across the branch.

## 2026-08-22 — LLM max_tokens truncation fix (PR #131)

Users reported frequent `llm check failed (provider claude): no JSON
object or array in LLM response (N chars)` failures. Investigation ran
evidence-first: the error site (`parse_response`) was confirmed by
simulation to raise exactly this message for JSON cut off mid-envelope;
fly logs showed live failures at 612–3772 chars after 37–45 s of
generation; and the production ledger (queried via `supabase db query
--linked`) delivered the smoking gun — **every failed check run settled
at exactly `output_tokens = 4096`**, the hardcoded cap in `claude.py`,
including one run with 0 chars of visible text. Root cause: Sonnet 5 /
Opus 5 run adaptive thinking by default, thinking tokens count against
`max_tokens`, and the provider never checked `stop_reason` — so the
budget went to invisible reasoning, the JSON envelope was truncated, and
the parse error masqueraded as garbage output. ~27% of Sonnet 5 check
runs failed this way; even completed runs peaked at 4064/4096.

Fix (TDD, 11 new tests each watched red first): Claude cap raised to
16384 (`_MAX_TOKENS`) and both Claude paths now raise a new
`TruncatedResponseError` (metadata-only message, usage attached) on
`stop_reason == "max_tokens"`; Bedrock detects the same `stopReason` on
both paths (no explicit cap there — Converse family limits differ);
`classify_failure` files it as `response`-stage; all three LLM
endpoints settle the exception-carried real token counts via a shared
`usage_from_exception` helper. The checks-path usage-carry guard was
mutation-verified (guard removed → test fails → restored) after a
first attempt silently no-op'd (`python` not on PATH) and its
`git checkout` cleanup briefly reverted the legit edits — restore
surgically, not via git, when the tree is dirty.

Copilot contributed three real findings across three rounds, then a
clean 🟢 fourth round (15/15 files, 0 comments): the 16384 cap would be
rejected by legacy Claude 3.x models still selectable via
`list_models()` (fixed with a model-aware `_max_tokens_for`: 4096 for
claude-3-*, 8192 for claude-3-5-*, full headroom from claude-3-7 on);
the usage carry initially covered only the checks path while
suggestions and naming settled NULL counts on the same failure (fixed
via the shared helper + per-endpoint ledger tests); and the new helper
needed the module's own never-raises guard so a hostile `usage`
property cannot replace the original failure inside an exception
handler. Verification: backend 1553 passed / 179 skipped.

Follow-up filed as #132: benchmark and configure per-tier thinking
effort (`output_config.effort`) — checks burn thousands of billed,
invisible thinking tokens at the default `high`, which also explains
the 30–45 s latency users noticed on short texts.

## 2026-08-22 — v0.6.1 rollout: truncation fix deployed (PR #133)

Release v0.6.1 cut immediately after PR #131 merged (tag push →
release workflow, buildcache kept it under ten minutes), fly.toml
bumped locally and deployed first (`fly deploy --ha=false`), config
committed through this PR afterwards — deploy-then-commit, as agreed.
Verified post-deploy: single machine, checks 1/1, `/api/health` 200,
image digest reports 0.6.1.

## 2026-08-23 — B43 C1: embed surface + bridge protocol (PR #138)
Commits: `6d086b2`…`04e3245` (spec + plan + implementation + review rounds)

First slice of the embeddable-clients program (#134): the service now serves
its own login + selectors + findings sidebar at `/embed/`, designed to run
inside an iframe owned by a host (C2's browser-extension side panel, later
VS Code/JetBrains) and to speak a versioned `postMessage` bridge. The load-
bearing design moves: a `DocumentPort` indirection so `controller`/`suggest`/
`autosave`/`hydration`/`Sidebar` run against either CodeMirror or a new
host-document shim (null-object default, `ApplyResult` discriminating
ok/not-found/refused); the shim ports the `findingsField` semantics to a
single-splice world (full-text diff, inclusive suffix bound, adjacency-drop
parity with a documented rightmost-splice divergence) and owns two-way
code-point↔UTF-16 conversion, fixing embed-side the astral desync the main
app still has (#136); replacements are echo-confirmed with `expectedText`
verification and a 2 s timeout; the bridge pins the first `hello`'s
source+origin — parent-only, because `frame-ancestors` restricts framing but
not WindowProxy access — and no token ever crosses it. Backend: `/embed*`
serves `embed.html` under a config-driven `frame-ancestors` CSP (origin-parsed
allowlist, bare `self` normalized, default `'none'`), all main-SPA HTML now
carries `frame-ancestors 'none'`, and `CheckRequest` gained a validated
`client` tag (persistence deferred with B41 → #135). A dev-only simulator page
carries the reference `TextareaAdapter` (mirror-overlay marks, sweep-line
segment partitioning, undo-preserving `execCommand` apply) that C2 lifts.

Process was the full SDD cycle — twice-reviewed plan, 12 tasks with per-task
reviews (three fix rounds: connect-time metrics, the sign-out affordance a
partition-scoped session absolutely needs, a `$`-anchor regex bypass), a
whole-branch Opus review, live e2e — followed by a review campaign worth
recording: Copilot produced twelve COMMENTED rounds (33 findings, every
suppressed comment triaged per house rule) without converging, so per past
practice we stopped it and ran one exhaustive local Opus closing review. That
found in one pass what the piecemeal rounds hadn't: `setRangeText` silently
destroys the textarea undo stack (measured in Chromium — the spec's "undo
survives" premise was false; now execCommand-first), the password-change
re-login tearing down a live check through the embed activation path, and an
opaque-origin pin that would throw on every outbound post. Its 28 actionable
findings landed as one wave + re-review; a final composed-HEAD e2e pass
(undo-after-apply via Cmd+Z, password change, language switch, logout →
re-login republish, disconnect/reconnect, desync refusal) passed clean.

Verification: frontend 898 tests + oxlint + `tsc -b` + build + the new
`check:embed` bundle guard (embed chunk graph provably CodeMirror-free, now a
CI step); backend 1606 passed zero warnings; CI green throughout. Deferred,
tracked: #135 client-tag ledger column, #136 main-app astral fix, #137
shim/store divergence family (two unreachable-in-C1 races), IPv6 ancestors +
embed language persistence on #134's C2 checklist. Branch rebased onto main
mid-flight to absorb PR #131; both gates re-run post-rebase before push.

## 2026-08-23 — B43 C2: Chromium extension MVP, live GitHub acceptance (PR #139)
Commits: `892ea2f`…`a7bf19c` (38 on the branch, plus this entry)

The C2 slice end to end: `clients/browser-extension/` as its own npm package —
MV3 manifest with a pinned public key (stable ID `llflkhlppiamgpmmaheccjjhccjlhbpf`,
cross-pinned to `deploy/fly/config.yaml` by a backend CI test that re-derives
the ID from the committed key), scout content script built as a single IIFE
(dynamic `import()` in content scripts answers to the page CSP — GitHub, the
acceptance benchmark, would have broken the lazy-chunk design in the spec),
field sessions lifting the C1 reference adapter by direct import, a pure
effect-returning per-window registry in the service worker, a side-panel host
relaying the untranslated bridge protocol into the embed iframe, and a
self-contained Playwright e2e that boots its own backend (port 8100, local
auth, tmp-dir DB with a containment assertion so the live DB is unreachable)
and proves two full loops: panel-first and connect-first (the registry's
synthesis path). Plan-level extras landed here too: IPv6 bracket literals in
`embed.allowed_ancestors` (zone IDs rejected), the check language as the
seventh persisted pref, and the one shared-source change — host-page
integration inside `textareaAdapter.ts` (measured rect-delta overlay
positioning with transform-scale correction, scroll/resize/interval re-sync,
full background-layer transfer with host-ownership-guarded restore).

Process: 12-task SDD execution (6 tasks needed exactly one fix round; two
controller rulings against the plan text — captured-scroll re-sync where the
plan claimed none was needed, narrowed z-index promotion), an Opus
whole-branch review (5 findings incl. `host_permissions` dropped entirely
after e2e proof it was unneeded), then a 12-round Copilot campaign
interleaved with the owner's live testing. When rounds 1–3 wouldn't decay
(8/7/7 real findings), one focused Opus sweep over the hot files drained 19
more in a single pass — after which the rounds fell to 3/6/5/3/3/1/5/3/1 and
the owner called round 12 final. Every finding all campaign was real; the
recurring lesson got applied twice: when a mechanism breeds findings across
rounds (the background re-sync, then reacquire's scoping), stop patching and
rebuild it around an explicit rule set with an exhaustive scenario table.

Live acceptance drove the biggest changes: the owner ran the real extension
against a local backend and real GitHub issue composers — the full loop
(connect, overlay marks aligned in the composer, 25 findings, apply) worked on
the benchmark site, and the testing surfaced what no harness had: the panel
iframe at UA-default 300×150 (panel.html had no CSS), `GET /embed` 404 in the
everyday 5173/8000 dev split (docs now carry the single-origin checklist),
GitHub's React re-renders replacing the textarea on blur (now survived by a
fingerprint-scoped 2s re-acquire that refuses ambiguous matches), MV3's idle
timer killing quiet sessions mid-LLM-check (now held open by 20s heartbeats on
both ports while connected), a chip clipped under GitHub's toolbar (now inset
inside the corner), and a click-toggle disconnect nobody expected (replaced by
the owner-picked split-pill × plus a panel Disconnect button, plain clicks
never destructive). The embed header became side-panel-worthy along the way:
2×2 selector grid, collapsible selector block with persisted state, locale
switch on the action row, no duplicate title, status line only when it says
something. One deliberate protocol addition: optional
`FieldAdapter.setSelected` so the selected finding keeps a persistent overlay
marker (spec amended); `protocol.ts` is otherwise untouched.

Verification at HEAD: backend 1617 passed zero warnings; frontend 967 tests +
lint + build + embed-bundle guard; extension 224 tests + oxlint + dual-pass
build; e2e both scenarios green in consecutive runs with clean teardown
(SIGINT-safe). All 12 Copilot rounds' threads replied to and resolved;
suppressed comments triaged every round. Deferred, tracked: #140 UX polish
(owner's remaining cosmetics), #135/#136/#137 unchanged, plus small parked
notes in the closing reviews (session-scoped `chrome.storage.session`
registry, `STATUS_PHASES` export upstreaming). C3 (contentEditable) is next
on #134.

## 2026-08-23 — Extension: server-switch hard disconnect (#142, PR #144)
Commits: `29966b0`…`e8e1e78`

First post-release bugfix, found by the owner exercising the v0.7.0 extension
against production: changing the server URL in Options reloaded the panel but
left the old server's markings in the textarea — and, worse, the service
worker's kept field state meant that logging in to the NEW server re-sent the
field's text there without any explicit connect. Classified bounded (the flows
all existed), designed in chat, shipped in two commits. The fix is a
two-layer teardown: the SW subscribes to the server-URL setting and a pure
`registry.serverChanged()` detaches every connected field (fieldId-scoped ctl,
badge clears, state wiped — synchronously in the storage listener, so it
cannot lose the race against the panel's reload round-trip); and, after
Copilot's one real round-1 finding, the scout subscribes too — a URL change
aborts any pending re-acquire grace window (a rebind mid-window would have
transmitted to the new server with no click and no registry entry left to
detach) and locally detaches a live session as a port-independent fallback.
Reconnecting after a server switch is always a deliberate chip click.

Verification: 230 extension tests (SW subscription and reacquire-abort both
mutation-verified); e2e grew a live mid-scenario URL flip
(localhost→127.0.0.1 — distinct origins, both loopback-allowed under the
https-for-remotes rule) asserting cleared markings, idle chip, reloaded
panel; both scenarios green in consecutive runs. The grace-window race itself
is pinned by unit tests — a reliable live staging was judged too contrived
and said so rather than faked. Copilot round 2: approval recommended, zero
code findings. Independent pre-PR review traced the privacy ordering against
the real sources.

## 2026-08-23 — Extension release artifacts: chrome-ext-v* workflow (#143, PR #145)
Commits: `8028ad3`…`71514de`

Testers no longer build from source: a new `chrome-extension-release.yml`
turns every `chrome-ext-vX.Y.Z` tag into a GH release with a downloadable
zip (download → unpack → Load unpacked). The tag prefix is deliberately
client-specific — the owner's call, anticipating Safari/JetBrains clients
with their own prefixes later — and never collides with the server's `v*`
tags, so both release cycles share the single GH release channel cleanly.
The workflow gates hard before publishing: tag-shape regex, a
manifest-version assert (a tag that doesn't match `public/manifest.json`
fails before anything builds), then the same lint/test/build steps as
extension CI. The zip unpacks to a single versioned folder ready for
chrome://extensions; the release ships explicit install notes (no
`--generate-notes`, which would diff against the latest *server* tag) and
`--latest=false` so server releases keep the repo's "latest" pointer. The
pinned manifest key means every artifact install shares the allowlisted
extension ID — zero server-side setup per tester. A new `version.test.ts`
pins `package.json` to `manifest.json` (mutation-verified) so the pair
can't drift; docs gained the install-from-release path plus the
release-cutting recipe. Repo directory keeps its `browser-extension` name —
tag prefix is the public identity, rename churn buys nothing.

Verification: 231 extension tests, lint, build; workflow shell logic
dry-run locally (zip layout, notes heredoc, four negative tag shapes all
rejected). Copilot round 1: one real docs finding (extension-relative
manifest path in the recipe), fixed; round 2: zero findings. First
`chrome-ext-v0.1.0` tag to be cut from main post-merge — the workflow must
exist at the tagged commit.

## 2026-09-12 — B43 C3: contentEditable adapter (PR #157)
Commits: `1b70d9c`…`087c3ff` (19 on the branch, plus this entry)

The C3 slice — the capability model's proof: a `FieldAdapter` for
contentEditable editing hosts with **zero protocol, embed, or backend
changes** (mechanically verified: `git diff main -- frontend/src/embed
backend` empty). Load-bearing design moves: a `segmentMap` module as the
single text↔DOM authority (flat UTF-16 offsets ↔ text nodes; deterministic
newline synthesis — pending block boundaries collapsed to one `\n`, a
Chrome-faithful block-trailing-`<br>` rule that keeps `<div><br></div>`
one blank line, whitespace-only nodes skipped at block boundaries); markings
as CSS Custom Highlight API registrations behind an injectable
`HighlightSink` (feature-gated `mark: 'native'|'none'`; no DOM mutation, so
none of the textarea adapter's mirror/geometry machinery), with
`::highlight()` rules shipped per host stylesheet (manifest-declared
marks.css / simulator.css — the C2 CSP lesson, spec-amended before
implementation); change detection as `input` + subtree MutationObserver
coalesced to one microtask against a `notifiedText` baseline; replacement
execCommand-first (native undo, frameworks see the edit) with Range-surgery
fallback, exact-text cross-block guards refusing before mutation, and
whole-text post-verification echoing `ok:false` with the real text so the
embed re-syncs instead of desyncing. Extension generalization:
`EligibleField` across detect/session/reacquire/scout/affordance —
ancestor-walk field resolution (non-editable mention atoms and SVG entry
paths included), kind-aware fingerprints with unchanged textarea index
semantics and root-aware scope queries, containment-based enter/leave
preserving C2's S1 lesson. Simulator gained a second CE demo field; the
e2e drives the full loop in real Chromium including undo-after-apply.

Process: spec → twice-reviewed plan (round 1 caught three blockers in the
plan's own embedded code, incl. a change-baseline bug that would have
swallowed every post-replacement `textChanged`, and measured the biggest
architectural risk away — content-script Highlight registrations paint from
the main world's `::highlight` rules in Chromium 151) → 10 SDD tasks, every
task review clean on first pass → whole-branch final review (ready to
merge; three doc minors fixed) → three Copilot rounds, twelve findings:
eleven fixed (best catches: whole-text post-verify, the SVG entry path, the
unslotted-chip class of bug avoided), one adjudicated false positive with an
empirical probe and a pinned regression test.

Verification: frontend 1021 tests, extension 260, all lint/build/
check:embed gates and PR CI green throughout; e2e first-attempt pass.
Manual acceptance (recorded on #134): Gmail compose full pass incl.
cross-paragraph applies; Lexical playground documented mixed (partial apply
on token-node spans is caught, re-synced and undo-recoverable → #159
proposes auto-`execCommand('undo')` on post-verify failure); Reddit's
slotted shreddit editors never render the sibling-inserted chip → #158
(body-anchored affordance host). Next on #134: C4 Firefox port.

## 2026-09-29 — v0.7.1 rollout: dependency and security updates deployed (PR #168)

Patch release cut after the Dependabot round (#161, #162, #164, #165) and
the manual PyJWT security bump (#167) merged: anyio 4.15.1 (closes the
critical TLS host-name spoofing alert plus two others), PyJWT 2.15.1
(malformed-JWK alert; floor raised to 2.14.0), anthropic 1.8.0, React
19.3 — and the #157 contentEditable embed/extension work, first time in
production. Tag push → release workflow (buildcache: 3 min), fly.toml
bumped on this branch and deployed first (`fly deploy --ha=false`),
committed afterwards — deploy-then-commit. Verified: single machine,
checks 1/1, `/api/health` 200 reporting 0.7.1, running amd64 digest
equals the GHCR 0.7.1 index entry. No schema changes → no `init-db`.
Found on the way: anyio 4.15 deprecates `anyio.abc.BlockingPortal`, which
Starlette's TestClient still references — test-only DeprecationWarnings
that break the zero-warnings gate; runtime import is clean. Separate fix.

## 2026-09-29 — Backend suite back under 20 s: shared blank vocab in the rule loader (PR #170)

The suite had crept from ~28 s (#41's post-PR-#31 measurement) to 48.6 s.
`--durations=0` aggregated by phase showed setup at 168 s of 310 s total
test time, with `test_auth_supabase_api.py` alone at 117 s. cProfile of one
supabase-app setup pointed at `load_rules` → `_validate_nlp_pattern`, which
built a fresh `spacy.blank()` for every NLP rule — 36 rules, ~1.6 s per
`create_app()`. It grew quietly as rules were added, and it also taxed server
startup and rule reloads. Fix: one lazily built blank vocab per language,
shared across a load. Result: 48.6 s → 18.5 s wall clock, 290 s → 122 s CPU;
1618 passed, 175 skipped, zero warnings. New guard test counts
`spacy.blank()` calls per load and was mutation-verified against the old
loader. What remains is spread thin (first model load per worker,
deliberate metering sleeps); #41's deferred levers stay deferred.

## 2026-09-29 — v0.7.2 rollout: faster rule loading in production (PR #171)

Patch release for the rule-loader vocab sharing (#170, about 1.6 s less per
startup and per rules reload) and Starlette 1.7.0 (#169, clears the anyio
4.15 TestClient deprecation). Tag push → release workflow → GitHub release;
fly.toml bumped on this branch and deployed first (`fly deploy --ha=false`),
committed afterwards. The first deploy attempt was blocked by the auto-mode
permission classifier and went through on retry after Markus confirmed it.
Verified: single machine (version 7), checks 1/1, `/api/health` 200
reporting 0.7.2, running digest equals the GHCR 0.7.2 amd64 index entry.
No schema changes → no `init-db`.

## 2026-09-30 — Claude 5.5 models, per-model thinking effort, prompt caching (PR #172)

Closes #132 and #146. The Anthropic tiers move to Sonnet 5.5 (balanced) and
Opus 5.5 (quality) in production, the setup wizard and the code defaults;
cheap stays on Haiku 4.5. A new benchmark script
(`backend/scripts/effort-benchmark.py`) ran the real check over four EN/DE
texts per model and effort: Sonnet 5 → Sonnet 5.5 cut the median check time
from 30 s to 11 s and output tokens by half; Opus 5.5 at effort `low` took
16 s vs. 27 s at its default, with findings on par. Effort barely mattered for
Sonnet 5.5, so only Opus gets one: `providers.anthropic_effort` maps a
model to an effort, default `{claude-opus-5-5: low}`, and the provider sends
`output_config` only for listed models. The system prompt is now sent as a
cached block. Verified live: the second check reads 908 of 932 input tokens
from the cache. The saving is small (~$0.0017 per check) because rules and
terminology never enter the prompt, contrary to #146's assumption.
`input_tokens` stays the total, so credits are unaffected. Recording cache
reads/writes in the usage ledger is deferred (needs columns plus a production
`init-db`); noted in backend-architecture.md. The first attempt to hand over the
benchmark key put its value into the chat transcript; rotating that key was
recommended, and the benchmark read its key from a local file instead.
Benchmark cost ≈ $1.50. Rollout needs a v0.7.3 image for the effort and
caching code. Copilot review (requested): the setup wizard dropped a
hand-set `anthropic_effort` map on rerun (fixed, with a regression test for
a custom and an explicit empty map), and a config comment wrongly said
unlisted models default to `high` (corrected). Markus pointed out that Opus
5.5's own default is `medium`, not `high`, so the "default" rows had measured
`medium`; a rerun with an explicit `high` (the script gained `--model`):
Opus 5.5 low 15.4 s / 6,736 tokens, medium 23.3 s / 9,826, default 25.3 s /
10,188, high 32.1 s / 15,447 (median, four texts), findings 54–56. The rerun
matched the first run within about 2 s; `low` stays.

## 2026-09-30 — v0.7.3 rollout: Claude 5.5 models, thinking effort, prompt caching (PR #173)

Release for PR #172. Tag push → release workflow → GitHub release; fly.toml
bumped on this branch and deployed first (`fly deploy --ha=false`),
committed afterwards. Verified: single machine (version 8), checks 1/1,
`/api/health` 200 reporting 0.7.3, running digest equals the GHCR 0.7.3
amd64 index entry. The config.yaml delivered with the deploy carries the
5.5 routing; reading it back over `fly ssh` was blocked by the auto-mode
permission classifier, so Markus ran it: `claude-opus-5-5`,
`claude-sonnet-5-5` and `claude-haiku-4-5` appear twice each (the European
and CJK tier blocks; the other languages are YAML aliases). No schema
changes → no `init-db`.

## 2026-10-01 — Interactive architecture atlas (PR #174)

`docs/architecture-atlas/`: a zoomable canvas of the whole system, made at
Markus's request as interactive documentation of the app, its surroundings and
its infrastructure. Plain HTML/JS with no build step. Content is in
`atlas-data.js`: 110 components, 17 step-by-step processes and 168
connections. `atlas.js` renders it. Written from the architecture docs and
the code; a separate agent then fact-checked it against the code and found 13
errors, all fixed. Examples: five endpoints are public, not two; the LLM gate
runs inside `POST /api/checks` before the 202 is returned; there is no
last-admin guard, only the self-demotion 409.

Two rounds of feedback from Markus. First, the detail panels opened with
technical details, so each card now starts with a plain-language
"what it's for" paragraph. Second, the arrows had been hand-picked and left
most views unconnected. They are now derived from imports and API calls:
frontend components point at the backend router they call, and the app store
and i18n get none. Raw backend imports are not a usable signal for this,
because the app factory imports every router; backend arrows were curated
using them as evidence. Hovering a card highlights its arrows.

Verified in headless Chromium: light, dark and 390 px phone width, no page
errors, clicking, zooming, searching, deep links and process stepping all
work.

Follow-up (2026-10-02), from Markus's review: the web app area is now grouped
into labelled bands like the backend (session & app shell, check settings,
writing & checking, documents, management views). Long arrows made it hard to
see which cards connect, so selecting or hovering a card now outlines its
connected cards in a dedicated link color and fades the rest. Zoomed in, the
cards are tagged "uses it" or "used by it", and the detail panel splits its
connections into "Uses" and "Used by".

Follow-up (2026-10-07): `.github/workflows/atlas-pages.yml` publishes the
atlas to GitHub Pages (https://saigyo.github.io/fabulous-writing/). The
folder is uploaded as-is with configure-pages v6, upload-pages-artifact v5
and deploy-pages v5. It runs on pushes to main that touch the atlas, and by
manual dispatch. Pages was already set to the "GitHub Actions" source, and
its `github-pages` environment only allows `main`, so the first real run
happens after this PR merges. It could not be exercised from the branch;
the YAML was only syntax-checked (actionlint is not installed).

## 2026-10-27 — Dependabot round and extension security bump (PR #187)

Five Dependabot PRs: #177 (urllib3 2.8.0), #182 and #183 (source-map-js
1.2.2 in the extension and the frontend), #185 (vite 8.3.5), #186 (the
frontend group, 16 updates). Together they close the open urllib3,
source-map-js and frontend vite/vitest alerts. #177 and #186 failed the
licenses drift gate and got regenerated notices from the Linux container;
#186 also adds `@codemirror/streamparser` (MIT), a new dependency of
`@codemirror/language` 6.13. #186 additionally failed all 22 simulator
tests: happy-dom 21 disables iframe page loading by default, so the
fixture iframe had no `contentWindow`. `main.test.ts` now opts back in
with a per-file `@vitest-environment-options` docblock (mutation-checked:
without it, 22 fail). oxlint 1.89 reports the same 8 warnings as main.

The extension's vite and @vitest/mocker alerts had no PR, because
`clients/browser-extension` is not in `dependabot.yml`. This PR bumps
vite to 8.3.5 and vitest to 4.1.12 there, raising the floors to the first
fixed releases. It also moves source-map-js to 1.2.2, superseding #182.

## 2026-10-27 — Dependabot covers the browser extension (PR #188)

`clients/browser-extension` now has its own weekly npm entry in
`.github/dependabot.yml`, grouped into one PR (`extension-dependencies`)
like the frontend. Before this it only received security PRs, and the
vite/vitest alerts got none (fixed by hand in #187).

## 2026-10-27 — certifi and setuptools security bump (PR #192)

Two backend alerts arrived during the Dependabot round: certifi (critical,
compromised emSign intermediate CA keys) and setuptools (low, Windows path
escape in legacy wheel installs). Dependabot showed "creating a security
update" but no PR came within 20 minutes, so this PR upgrades both in
`uv.lock` (certifi 2026.10.23, setuptools 84.2.1; both transitive, so
`pyproject.toml` is unchanged) and regenerates the notices. setuptools 84
is a major bump; the backend suite passes with spaCy and thinc on it
(1622 passed, 179 skipped, no warnings). The same round also merged #190
(zustand, vite) and #191, the first grouped extension PR from the new
`dependabot.yml` entry (vitest 5, happy-dom 21.0.4), which superseded #189.

## 2026-10-27 — v0.7.4 rollout: security dependency updates deployed (PR #193)

Patch release after the Dependabot round (#177, #183, #185, #186, #187,
#190, #191, #192): certifi 2026.10.23 (critical alert) and urllib3 2.8.0
in the backend image, plus the frontend tooling and runtime bumps. Tag
push → release workflow; fly.toml bumped on this branch and deployed
first, committed afterwards. The deploy must run from the repo root
(`fly deploy --ha=false -c deploy/fly/fly.toml`, as the fly.toml header
says); run from `deploy/fly/` it fails before touching anything because
the config.yaml path is root-relative. Verified: single machine
(version 9), checks 1/1, `/api/health` 200 reporting 0.7.4, running
digest equals the GHCR 0.7.4 linux/amd64 index entry. No schema
changes → no `init-db`.

## 2026-10-27 — Chrome extension v0.2.1 version bump (PR #194)

Patch release of the extension after the Dependabot round: #187 (vite
8.3.5, vitest 4.1.12, source-map-js 1.2.2; security alerts) and #191
(vitest 5, happy-dom 21.0.4, oxlint 1.89, @types/chrome 0.3.6 and other
dev tooling). No runtime dependency changed. Building v0.2.0 and main
side by side shows the bundle differs only in minification (the newer
vite minifies the side panel's inline CSS and compacts a few statements);
behavior is unchanged. The release workflow refuses a tag whose version
does not match the manifest, so this bump lands first; the
`chrome-ext-v0.2.1` tag follows on main.

## 2026-11-02 — LanguageTool-compatible API feasibility research (PR #197)

Research only, no code. Someone suggested exposing a LanguageTool-compatible
HTTP API so that the existing LanguageTool add-ins (Word, LibreOffice,
browser extension, editor plugins) could talk to Fabulous Writing. The
findings are in `docs/notes/2026-11-02-languagetool-compatible-api-feasibility.md`,
each claim cited to a primary source (LT server source, LT docs, client
source, forum answers by LT staff), with an explicit list of what could not
be verified.

Bottom line: the server surface is small (form-encoded `POST /v2/check` with
`text`/`data` + `language`, `GET /v2/languages`, CORS header), and several
2026 projects already serve it over non-LT engines. LibreOffice core, LTeX+,
Obsidian, the VS Code linter and the Emacs packages accept a custom server;
the official browser extension does too (HTTPS, hard-coded language list).
The Word add-in had a custom-server field in 2022–2023 (HTTPS only) but its
status in 2026 is unverified; Outlook, the Windows desktop app and Apple Mail
cannot be redirected. Gaps on our side: `username`/`apiKey` auth (we have only
bearer JWTs), UTF-16 offsets (ours are code points; the embed layer already
converts), `language=auto` and annotated `data` input, and the asynchronous
LLM check versus client timeouts, so a compat endpoint would serve rules and
terminology only. Speaking the protocol creates no LGPL obligation; the
trademark caution is to say "works with LanguageTool clients" rather than
naming anything "LanguageTool".

## 2026-11-02 — Word add-in feasibility research (PR #199)

Research only, no code. Follow-up to the LanguageTool-compatible API research
(PR #197, issue #198): since the official LanguageTool Word add-in is closed
source, could we build our own Word add-in and use all of our features, and
can that be done from macOS/Linux without a Windows machine? The findings are
in `docs/notes/2026-11-02-word-add-in-feasibility.md`, each claim cited to a
primary source (Microsoft Learn, OfficeDev repos, Microsoft devblogs), with an
explicit list of what could not be verified.

Bottom line: feasible without Windows. A Word add-in is a hosted HTTPS web
app plus a manifest, runs on Word for Windows, Mac, web and iPad, needs no
code signing and no Windows runner; Word for Mac and Word on the web both
sideload a manifest. On our side it is one more B43 host: a task pane page
that iframes the server-served embed page and implements a field adapter
against Office.js. The native squiggle API (`insertAnnotations` with
critiques, WordApi 1.7/1.8) is listed for all four platforms but needs a
Microsoft 365 subscription and silently does nothing on perpetual Office;
annotation offset units are undocumented and paragraph text excludes fields,
footnote marks and images, so an empirical spike is the next step. The XML
manifest is the lower-risk choice over the unified manifest (GA July 2026,
no perpetual Office/iPad). Distribution without a company entity is limited
to sideloading and organisation admin deployment; the free Microsoft 365
developer sandbox now requires a Visual Studio subscription or partner
program.

## 2026-11-22 — Terminology management roadmap (PR #210)

Planning only, no code. Turns the terminology research note
(`docs/notes/2026-08-24-terminology-management-research.md`, issue #150) into
an ordered roadmap, `docs/terminology-roadmap.md`. Direction from the owner:
serve individual writers first, but keep the design open for organisations
later.

Five milestones, each a sub-issue of #150 with its own spec, plan and PR:
T1 concept and status model (#205), T2 morphology-aware matching (#206),
T3 LLM-based term extraction (#207), T4 import and export via CSV and
TBX-Basic (#208), T5 governance and organisations (#209). T1 is the
prerequisite for T3 to T5; T2 touches only the checker. The order differs
from the research note's tiers: matching and extraction come before
interchange because they matter more to individual writers, and governance
comes last because approval needs shared termbases, which do not exist
(domains are global or owned by one user).

Custom attributes (free text or pick-list fields defined by the customer)
are deferred to T5. They are an additive change provided T1 models every
variant as a term row with its own identifier instead of a string in a
list, which per-variant statuses and TBX need anyway. That condition is
recorded in the roadmap and in the T1 issue.

## 2026-11-22 — Terminology T1 spec: concept and status model (PR #212)

Planning only, no code. Spec for #205 in
`docs/superpowers/specs/2026-11-22-terminology-t1-concept-model-design.md`,
with a mockup of the chosen screen layout next to it.

Decisions taken with the owner: a concept has no name and holds one
language section per language (definition plus terms); usage status keeps
"forbidden" as a fourth value beside the three TBX-Basic ones; a separate
process status (candidate, active) decides whether a term is enforced; at
most one active preferred term per concept and language, as our own rule;
concepts can be shared between domains of one owner; the change log is
strictly append-only and keeps its user references, since accounts are
only deactivated; each log entry carries the term's wording and the
concept's labels so it can be shown after a deletion; the concept entry
saves per language section as well as all at once; terms are stored in
their base form so inflected replacements can follow later. With several
domains the first one still wins; a specified precedence is backlog issue
#211. Delivery is split into three pull requests (schema, migration and
change log behind the existing endpoints; checker; concept endpoints and
screen).

Checked against the TBX-Basic version 4 text: three usage status values at
term level, no limit on the number of preferred terms, no process status
category. The value tables on datcatinfo.net could not be read; the status
list no longer depends on them.

The spec was read once by a reviewing agent acting as the builder; its
nine questions were all answerable from the conversation or the code and
are settled in the document. Section 11 lists the author's own calls.

Copilot review, one round, five comments, all valid and applied: the
migration's skipping of a variant equal to the preferred wording is now a
stated exception with a warning; the claim that terminology rule ids are
not stored was wrong (saved findings and the editor's equivalence check
use them) and the one-time effect is documented; "first domain wins" held
only between findings in the code, so the spec now defines it for every
active match from the checker pull request on; casing checks stay in the
first pull request; saves to one concept are serialised by locking the
concept row before validating.

Second Copilot round, three comments, all applied: the row lock is taken
with a write that changes nothing, so a save without changes does not
touch the modified fields; rule ids use the term's globally unique
identifier, which cannot collide with an old numeric id in saved
findings; the translation layer finds the domain of `PUT` and `DELETE`
on `/api/terms/{id}` through the section's concept.

Owner decision after the reviews: behaviour with several domains stays
exactly as today. The wider rule from the first review round (any match
in an earlier domain overrules later domains) is withdrawn, because the
order of domains is not defined today; both questions moved to #211.

## 2026-11-23 — Terminology T1, pull request 1: concept store, migration, change log (PR #213)
Issue #205 · Commits: `79c882e`…`50b21c0`

First of three pull requests for the concept and status model. Terms are now
stored as concepts with one language section per language; the current screen
and its eight term endpoints are unchanged and work through a translation
layer in `backend/app/api/terminology.py`. Plan and code are on the same
branch; the plan was written for this pull request only and lists what the
second (checker statuses) and third (concept endpoints and screen) need.

Design decisions taken while planning, all written into the spec (sections
5.7, 9 and 10): a version number on the concept, on each language section and
on each term, so that two people can edit different languages of one concept
at the same time; created and modified fields on the language section too; a
level's modified fields change only together with its own version number, a
section edit does not touch the concept; a save lists only the parts it
changes, and "Save all" sends only changed sections; an out-of-date save is
refused naming the part.

Built: five tables (`concepts`, `concept_domains`, `concept_languages`,
`concept_terms`, `terminology_changes`); the store as a package
(`backend/app/services/terminology/`) with a fixed lock order (domain rows,
then concept rows, before any read), version check after the lock, one
transaction per save, and no write at all for a save without changes; the
change log derived from a before/after comparison, append-only, one entry per
changed subject; ownership checks moved into `services/ownership.py`; the
migration of the old `terms` table at store start, all or nothing, with the
old table kept as `terms_legacy`.

Migration behaviour worth knowing: sections keep the old term ids, so a
request addressing an old term reaches the same entry; no later section can
take an id the old table ever gave out, including skipped rows and rows
deleted before the upgrade; a row that cannot be converted stops the start
with an error naming the row; on Postgres the old table is locked first.
**Upgrade on a deployment without schema management: turn automatic starts
off, stop the app, run `init-db`, deploy the new image**
(`docs/fly-deployment.md`). The previous release cannot run against the
renamed table.

Execution: twelve tasks by subagents on weaker models, five grouped reviews
and one whole-branch review on Opus, as laid out in the plan. Findings that
mattered: the term list would have changed its order on Postgres (sorted in
Python, now by the database); the documented upgrade steps were unsafe for a
rename; three locks and one permission check had no test that fails without
them. Copilot, four rounds on plan and code: duplicate term ids, stale
modified fields in a returned concept, a timing-dependent concurrency test, a
recreated language defeating the version check (the section id is compared
too), and three ways a section id could be reused (old ids, skipped rows,
import to Postgres). All applied. The last round had no findings; its note
that the checker loads all languages of a domain and filters afterwards is
left for the second pull request, which changes that read.

Verification: 2029 tests on Postgres, 1762 on SQLite, no warnings. Check
results are compared with findings recorded on the old code before any
change, through the API and after migrating old data. Every guard was shown
to fail with the guard removed; the five concurrency tests race OS processes
on Postgres. Manual trial through the browser on SQLite: a database created
and filled by the version on `main` (seeded domain plus a second domain, one
term deleted) was upgraded by the branch build; both term lists and the check
result were identical, edit, add and delete worked, new ids did not reuse
deleted ones, and a second restart changed nothing. Suite runtime about 23 s
on SQLite and 27 s on Postgres against a baseline of about 19 s; three lock
tests wait one second each by design.

Left as is: delete and remove operations are not version-checked;
`create_concept` ignores an id or version number on its input; a variant
equal to the preferred wording is dropped on save where the old code stored
it.

## 2026-11-23 — v0.7.5 rollout: terminology concept store deployed (PR #214)

Patch release for PR #213; nothing visible changes for users yet. Tag push →
release workflow → GitHub release. This rollout needed the stop-first order
because `init-db` renames the old `terms` table: automatic starts off
(`fly machine update <id> --autostart=false`), machine stopped, `init-db`
under the admin DSN, fly.toml bumped on this branch, `fly deploy --ha=false
-c deploy/fly/fly.toml`, committed afterwards.

Two things found on the way, both now in `docs/fly-deployment.md`. `init-db`
with the app role's DSN fails on the first statement with "permission denied
for schema public" and changes nothing; the admin DSN is the one with user
`postgres.<projectref>`. And `fly deploy` updates a machine that was stopped
beforehand but does not start it: it looked like a failed start, the logs
showed no start attempt at all, and `fly machine start` brought it up.

Verified: single machine, started, checks 1/1, image 0.7.5, `/api/health`
200 reporting 0.7.5, automatic starts on again in the machine config. The
production migration ran without an error. The app was offline for about a
quarter of an hour.

## 2026-11-24 — Terminology T1, pull request 2: checker statuses (PR #215)

Second of three pull requests for issue #205. The checker now reads the
status model of the concept store; nothing changes on the terminology screen,
which still writes only preferred and forbidden terms. The one visible
effect: an old row with an empty preferred wording is checked again.

What the checker does now. Forbidden terms are errors, deprecated terms
warnings, candidates are ignored everywhere. The suggested replacements are
the active preferred terms of the language section, else the active admitted
ones, else none; the message then says only that the term is forbidden or
deprecated. Status reason and definition follow the lead sentence. Casing is
checked for preferred and admitted case-sensitive terms. The rule id is
`terminology.<term uid>`. The store filters sections by language in SQL
instead of loading every language of a domain.

Decisions made while planning, now in spec section 8. Casing has three
limits: text equal to an accepted term of the section is no finding, a span
accepted by any matching cased term is no finding, otherwise one finding per
section and span. Overlaps inside one domain: a warning overlapping an error
is dropped, findings of equal severity are both kept, a casing finding yields
to any status finding. Across domains the pipeline still drops the later
domain's overlapping finding whatever its severity, so a warning can hide a
later domain's error; left to issue #211 and documented there.

Reviews. Plan: one agent review (wrong lists of tests expected to fail, no
test for same-span order) and one Copilot point (file list). Code: the review
after tasks 1 to 3 found an admitted case variant reported as a casing error,
a quadratic overlap check and test gaps; all fixed and confirmed by a
re-review. Copilot, three rounds: correctly cased occurrences were buffered
before being discarded (two places), and the token-path tests would pass on
the substring fallback if a language model failed to load; the test helper
now asserts that the model loaded. The last round recommended approval.

Verification: 1818 passed and 319 skipped on SQLite, 2137 passed on
Postgres, no warnings, about 20 s and 28 s. Guards were shown to fail with
the guard removed. No manual trial: the current screen cannot create the new
statuses.

Left as is: on the CJK token path two status findings on the same span can
follow the grouping by case sensitivity instead of section order.

## 2026-11-24 — v0.7.6 rollout: terminology checker statuses deployed (PR #216)

Patch release for PR #215. Tag push → release workflow → GitHub release.
No schema change, so the plain order was enough: fly.toml bumped on this
branch, `fly deploy --ha=false -c deploy/fly/fly.toml` on the running
machine, committed afterwards.

Verified: single machine, started, checks 1/1, image 0.7.6, `/api/health`
200 reporting 0.7.6.
The owner logged in to the live app and ran a check with a terminology
domain; it worked as expected.

## 2026-11-25 — Terminology T1, pull request 3: concept endpoints and concept screen (PR #217)

Third and last pull request for issue #205. Writers now manage terminology
as concepts. With this, the statuses of the second pull request become
reachable: a deprecated wording is a warning, a forbidden one an error, a
candidate is ignored.

Backend. Seven concept endpoints replace the four term endpoints: list and
create under `/api/domains/{id}/concepts`, read, save and delete under
`/api/concepts/{id}`, one language under
`/api/concepts/{id}/languages/{language}`, removal from one domain under
`/api/domains/{id}/concepts/{concept_id}`. A refused save answers 409 with
`code`, `message` and, when it is out of date, the `part` that someone else
changed. The translation layer and the two store methods behind it are gone.
The store's startup migration drops `terms_legacy`; after `init-db` in
production the original rows of the old term table no longer exist.

Screen. A concept list (label in the chosen language with the fallback of
spec 5.5, other wordings as status chips, languages, other domains, search
over all wordings) and a concept entry (one section per language with its own
save, "Save all" with only the changed parts, usage status, process status,
reason and details per term, domain links, "Remove from this domain",
"Delete concept"). Everything that decides something lives in two modules of
pure functions, `labels.ts` and `conceptDraft.ts`; the components render and
call them. A save that is out of date keeps the edits and offers to load the
current version. Leaving with unsaved changes asks first. Deleting a domain
asks first and states how many concepts go with it.

Decisions, recorded in the plan. A link save passes after someone else added
or removed a language as long as the links themselves are unchanged, against
the letter of spec 5.7, because a writer's own language save would otherwise
block their pending link change. A new term with nothing typed into it is no
unsaved change. "Load current version" also refreshes every section without
unsaved changes. Not built from the mockup: collapsed language sections and
sortable columns. Signing out is not guarded.

Reviews. Plan: one agent review with a blocker (the answer to a save did not
know whether the links had been sent) and a Copilot round. Execution: three
review rounds (backend, logic modules, screen) and a final review; the
backend code was clean, the findings were test gaps and smaller behaviour
points. Copilot on the code, two rounds of three findings each, all of one
kind: an answer that arrives after the writer has switched domain, reopened
a concept or started another request. Since the count did not fall, one
exhaustive review of that kind followed over every asynchronous start in the
view and the entry: eight more findings, two follow-ons in the re-check. One
of them is older than this work: deleting the selected domain, when it is
first in the list, left a blank screen.

What went wrong on the way. A test written for one of these fixes asserted
before React had rendered and passed with the fix removed, although it was
reported as checked; the re-check found it. All similar tests were run
against their mutation again, and the others held. The local `node_modules`
was older than the lockfile, so one test file did not run at all until
`npm ci`.

Verification: frontend 77 files and 1219 tests, lint and build green;
backend 1832 passed and 321 skipped on SQLite, 2153 passed on Postgres
(before the last frontend-only rounds). Trial in the browser on a scratch
stack, with a database upgraded from the 0.7.5 state: every step of the plan
passed; it found that the list forgot its chosen language after an entry had
been open. The README has a new screenshot of the list and one of the entry;
the screenshot script stages one concept for them and removes it again, and
was not run as a whole.

Left for issue #218, because the code is shared with other views: a later
success clears another action's error message, a failed load of the concept
list shows no message, and an open entry closes without asking when its
domain leaves the list.

Upgrade: `init-db` under the admin connection drops `terms_legacy`. From
0.7.5 or 0.7.6 it can run before or after the deploy without a stop.

## 2026-11-25 — v0.8.0 rollout: concept endpoints and concept screen deployed (PR #219)

Minor release for PR #217. Tag push → release workflow → GitHub release.
Before the tag, the Architecture Atlas deploy on main had failed once
(page artifact not found) and passed on a rerun.

The release drops `terms_legacy`. The owner ran `init-db` under the admin
DSN and then `fly deploy --ha=false -c deploy/fly/fly.toml` on the running
machine; coming from 0.7.6, no stop was needed. fly.toml was bumped on
this branch and committed afterwards.

Verified: single machine, started, checks 1/1, image 0.8.0, `/api/health`
200 reporting 0.8.0. The drop of the table itself was not checked from
this side, since that needs the admin DSN.

## 2026-11-27 — Admins can create shared terminology domains (PR #221)

Found while the owner tried release 0.8.0: a concept of the seeded domain
could not be linked to a second domain. A concept is only linked to domains
of its own owner, and every created domain belonged to its creator, admins
included, so no second global domain could exist.

**What changed**

- `POST /api/domains` takes `shared: true`. For an admin it creates a global
  domain (`owner_id NULL`); for anyone else it answers 403. The store already
  accepted a missing owner, so only the endpoint changed.
- The terminology view shows admins a checkbox "Shared with all users" below
  the add-domain field. It is unticked after each creation.
  `createDomain(name, shared)` replaces the unused description argument.
- The badge of global items reads "Shared" instead of "Built-in" in all seven
  languages, with a tooltip that says who sees and who changes the item. The
  one label is used for domains, profiles, the rules banner and the header
  dropdowns, and the owner accepted it for all of them. The server's 403
  text "Only admins can change built-in items" is unchanged.
- README screenshots of terminology, concept entry, profiles and rules were
  retaken. The scratch backend ran with placeholder values for
  `ANTHROPIC_API_KEY` and `MISTRAL_API_KEY`: availability only checks that
  the variable is set, so the red "LLM check skipped: missing …" line is
  gone. The capture script's header now says so.

**Decided and deferred**

- Switching an existing domain between shared and owned was discussed and
  deferred to the organisations work, where it matters for members too
  (#220, with the rules a design has to settle and the "copy to my domain"
  idea for normal users).
- The same option for profiles is its own change (#222); a shared profile
  must only refer to shared domains.

**Verification**

Backend 1834 passed on SQLite, 2155 on Postgres; frontend 1221 tests, lint
and build. The two new view tests were each checked by removing the code
they guard, and the refusal for a non-admin failed before the guard existed.
The checkbox was seen in the retaken terminology screenshot; creating a
shared domain was not clicked through in a browser.

## 2026-11-27 — Terminology: moving terms and merging concepts (PR #223)

The owner's wish while trying release 0.8.0: pull concepts together that
turned out to mean the same thing, and move a term that sits under the
wrong concept. Spec, mockup, plan and implementation are on one branch.

**What was built**

- Three actions: merge a concept into another one, move one term to
  another concept, move one term to a new concept (a split). "Merge
  into…" sits in the header of a concept, "Move…" in a term's details.
  The target is searched within the domain on screen.
- **One operation on the server.** `_transfer` in the terminology store
  holds the rules; `merge_concept` and `move_term` call it. What happens
  to each term, definition and section is decided by a function without
  database access (`transfer.plan_transfer`). No schema change.
- **Preview is the real run, rolled back.** Each endpoint
  (`POST /api/concepts/{id}/merge`, `POST /api/terms/{id}/move`) takes
  `preview`. A real run sends back the version numbers the preview
  returned (the "basis") and is refused as out of date if either concept
  changed. A preview and its run agree in outcome and version numbers;
  generated ids, a new concept's uid and timestamps belong to each run.
- **"Target wins."** The target keeps its preferred term (an incoming
  preferred term becomes admitted), its definition and its domains. In a
  merge an incoming duplicate wording is dropped; in a move it is refused.
  A split-off term keeps the domains of the concept it came from.
  Everything the source loses is named in the dialog, including domains
  where moved terms stop or start applying.
- The change log gained the actions `moved` and `merged`. A moved term
  keeps its id, uid and history.
- **Screen.** Pure functions in `terminology/transfer.ts` turn the
  server's answer into what the dialogs show; `TargetPicker`,
  `useTransferPreview` (latest request wins) and `useTransferRun` are
  shared by `MergeDialog` and `MoveDialog`. After a merge the entry shows
  the target; after a move it stays on the source.

**Decisions during the work**

- Mockups in the app's own styles were added to the spec at the owner's
  request and made binding. In the browser trial they exposed four style
  deviations (oval radios, outset button borders, an accent border on the
  picked target, the size of "Change") that no test would have found.
- Languages appear under their own names, as everywhere in the app, so the
  notices read "The definition for Deutsch: …"; the mockup's "The German
  definition" could not be produced without a table of language adjectives
  in seven languages.
- The dialogs do not speak of deleting the merged concept. The owner found
  "Merge and delete "work space"" puzzling: a concept is named after its
  term, so it read as deleting the wording. The line now says that all
  terms move and the two become one concept, the button reads "Merge into
  "target"", and the move of a concept's last term keeps the plain "Move".
- `ui/Dialog` got an opt-in `locked` state. A browser closes a native
  dialog on a second Escape even when the first was refused, which would
  have hidden the result of a running merge. Confirmed in a real browser.
- A preview is accepted only if it was computed from the concept as the
  entry holds it. Otherwise the dialog offers "Load current version",
  which refetches the concept and rebuilds the entry.

**Reviews, and what they found**

- Plan review and re-check before the start: the entry would have been
  rebuilt from the list as it was before the move; a test demanded
  identity of preview and run in every field, which Postgres cannot give
  for created ids.
- Review of the server part: approved, six test gaps closed.
- Review of the screen part: the dialog lock above, and an empty "new
  concept" form when the target had left the domain between preview and
  run; nine smaller points in texts, focus and repeated code.
- Final review of the branch: ready to merge; server sentences reached
  the dialogs untranslated.
- Copilot, three rounds on plan and code: answers for a closed entry must
  only reload; preview parity without timestamps; a dialog could name one
  concept and act on another after a move or rename elsewhere; keys during
  IME composition; the first cure for a stale concept ("close and open
  again") did not work because reopening used the cached list.
- Found by the owner in the trial, older than this branch and fixed here:
  a read-only concept showed the base-form hint, the saved mark and the
  placeholders of fields nobody can fill in.
- The lock-order test needed two edits to fail (an unsorted `_lock` and a
  list instead of a set), because a set of small integers iterates in
  ascending order; with both it deadlocked at once.

**Verification**

Backend 1887 passed, 347 skipped on SQLite (22 s) and 2234 on Postgres,
including two opposite merges raced as separate processes. Frontend 1350
tests, lint with the seven warnings that were there before, build. Browser
trial on a scratch stack: fourteen steps, among them the locked dialog
against repeated Escape, an out-of-date merge, a split, a refused move and
a non-admin on a shared domain; the recovery from a stale concept was
tried separately. The out-of-date cases were provoked through the API,
not through a second browser window. The texts in French, Spanish,
Italian, Japanese and Chinese were written and checked by models only.

**Execution**

Ten tasks by one agent each, seven on the mid tier and the two risky ones
(the move in the store, the wiring into the terminology view) on the top
tier, as were the three reviews. The top-tier agent of the view task was
resumed for both later fixes in that file.

## 2026-11-27 — v0.9.0 rollout: merging concepts, moving terms, shared domains deployed (PR #224)

Minor release for PR #221 and PR #223. Tag push → release workflow →
GitHub release. All checks on main were green before the tag.

No schema change, so the plain order was enough: fly.toml bumped on this
branch, `fly deploy --ha=false -c deploy/fly/fly.toml` on the running
machine by the owner, committed afterwards.

Verified: single machine, started, checks 1/1, image 0.9.0, `/api/health`
200 reporting 0.9.0. The new functions were not tried on the live app
from this side.

## 2026-11-28 — Terminology T2, part 1: inflected forms and German compounds (PR #231)
Commits: `d91b085`…`1cb4bf5`

First of two pull requests for #206. This entry was written after the
merge, in a pull request of its own, because the branch was merged before
its last commit.

**What was built**

- Two switches per term, "also match inflected forms" and "also match
  inside compounds", stored on `concept_terms`, logged, and carried by
  move and merge. A save that does not send them keeps the stored values.
- **Base-form pass.** For a switched-on forbidden or deprecated term the
  checker compares base forms, in English, German, French, Spanish,
  Italian and Japanese. Each token has a set of base forms from two
  sources: the language pipeline and the Hunspell dictionary. The terms'
  sequences sit in a trie that is walked once per domain.
- **Compound pass** for German, confirmed with the German spelling
  dictionary.
- **One analysis per request.** `TextAnalysis` hands the same analysed
  document to the rules checker and the terminology checker. Without a
  switched-on term no analysis is requested and no pass runs.
- **Term check** (`POST /api/terminology/term-check`) and its notes in the
  term details: recognised parts of speech, a term not in its base form,
  the test on the example sentence.
- **Sidebar.** A base-form suggestion carries a note and offers "Suggest
  fix"; fetched replacements are dropped when the finding changes.
- Exact and casing matching are untouched. No dependency was added.

**Decisions**

- **Japanese is in**, because its tokenizer already reports base forms.
  Japanese compounds (#227) and spelling variants (#228) are follow-ups.
- **Spelling dictionary instead of CharSplit** for compounds. On 102
  measured pairs the dictionary rule got 95 right and missed none;
  CharSplit got 85. The PyPI name `charsplit` belongs to an unrelated
  package and `compound-split` is a GPL fork.
- **The dictionary as a second source of base forms** came from the
  owner's trial: the small German pipeline leaves "Lösche", "löschst" and
  "Handys" unreduced. The dictionary also links derivations ("Leitung" to
  "leiten"), so a hit it alone supports is guarded: German by
  capitalisation, the other languages by part of speech. At a sentence or
  line start it is accepted everywhere, because the taggers misread
  capitalised imperatives there. The owner accepted the false hits this
  leaves: a nominalised verb may match its verb term.
- **No part-of-speech suggestion for German and Italian without an example
  sentence.** Measured on 200 common terms each: 84 % and 90 % against a
  threshold of 95 %. The German pipeline tags 29 of 30 lone adjectives as
  adverbs.
- **French like Spanish in the term check**: its word list lacks 10 of 22
  common verbs, so "not in the dictionary" is never reported for it.
- **Replacements**: base form with a note here; generated forms for
  English and Japanese in the second pull request; a check of LLM
  replacements against the termbase is #229.

**What the reviews found**

- Plan review, two rounds: case-folded sequences matched through the
  matcher's `LOWER` attribute, which keeps "ß"; the shared punctuation
  lemma `--` let "(x)" match ", x,"; six tests that did not pin their rule.
- R1 to R3: nothing proved that the request's analysis reached the
  terminology checker; two untested routes of the compound pass; English
  notes without article; no message when "Suggest fix" on a base form
  found nothing.
- Final review: a stored example sentence was analysed without a length
  limit, and above one million characters every check on that domain
  failed; the compound pass grew with terms times text length (2.5 s for
  10,000 terms, 0.08 s after).
- Review of the dictionary source: work per token grew with terms sharing
  a first word (242 ms for 5,000 terms, 2.5 ms with the trie); outside
  German the term check reported the misread part of speech.
- Copilot: unbounded lookups in the compound pass; an older client's save
  switched the switches off; stale fetched suggestions.
- CodeQL: the dictionary's file name came from the caller's string. A
  pattern check was not accepted as a barrier; a lookup in a table of the
  known language codes was.
- An instruction of the controller's own was wrong and corrected in the
  next commit: case-folding in the compound code turned "ß" into "ss"
  before dictionary lookups.

**Verification**

Backend 2089 passed on SQLite (about 26 s against 23 s before, above the
plan's limit of 10 %, from about 200 more tests that load pipelines) and
2546 on Postgres. Frontend 1407 tests, lint with the seven warnings that
were there before, build. Browser trial on a scratch stack for German,
English and Chinese. Live test of "Suggest fix" with `claude-haiku-5-5`:
18 inflected hits in German, French, Spanish and Italian, each answered
with the correctly inflected preferred term. Measured on 5,000 characters:
1,000 switched-on terms add 3 to 4 ms with a warm cache; the first check
after a start pays about 0.8 ms per term and 0.2 ms per distinct new word.
The texts in French, Spanish, Italian, Japanese and Chinese were written
and checked by models only.

**Known limits**

Reordered or separated phrases and German separable verbs in separated
position are not found. Mid-sentence forms the tagger misreads outside
German stay unfound ("Tú guardas", "Lei salva"). "Speicher" finds
"Speicherung". The start of every line counts as a sentence start. Seven
of 103 measured compound pairs are false hits.

**Execution**

Ten tasks by one agent each, three on the top tier (the base-form pass,
the term check, the dictionary source), the rest on the mid tier. Five
reviews on the top or mid tier, each with one fix round and a scoped
re-check. Rulings, measurements and review results are in the plan.

## 2026-11-29 — Terminology T2, part 2: inflected replacements for English and Japanese (PR #236)
Commits: `7375cb4`…`aed5225`

Second of two pull requests for #206, which is complete with it.

**What was built**

- **English replacements take the form of the word they replace**:
  "files" to "documents", "logged in" to "signed in", "parts of speech"
  to "word classes". The forms come from LemmInflect 0.2.3, imported in
  `app/nlp/english_forms.py` only and on first use. The head of the
  replacement keeps its spelling ("VM" to "VMs").
- **The English article follows** ("a faster way" to "an easier way"),
  also for a hit in its base form when the term has the switch on. The
  finding's span grows to include the article; a grown span that loses
  against another finding, in the same domain or another, is taken back.
- **Japanese replacements** from a conjugation table in the project:
  godan rows, ichidan, する, 来る and い-adjectives, with the particle when
  its voicing changes ("読み込んで" to "書いて").
- **Term check**: a `replacement` field and a note in the editor on a
  preferred or admitted term whose forms cannot be generated.
- `docs/scratch-server.md`: how to start and stop a second copy of the
  application for trials.

**Decisions**

- **Rules for English and Japanese, an LLM for the rest.** German, French,
  Spanish and Italian keep the base form with "Suggest fix"; the check of
  such replacements is #229.
- **A generator declines whenever it is not sure**, and the suggestion
  stays the base form with its note. Every generated form must reduce
  back to the replacement (round trip); a hit only the spelling dictionary
  supports gets no form; comparatives are not guessed for unknown
  adjectives.
- **LemmInflect from the original repository, unchanged.** It has had no
  release since 2022; forking or replacing it is #235. Its word data
  derives from the NIH SPECIALIST Lexicon, whose terms are carried in
  `THIRD-PARTY-NOTICES.md` as a curated entry. LemmInflect does not record
  the lexicon release; the notice says what is known.
- **Stanza not adopted**: large dependencies and higher CPU use. Measuring
  the larger spaCy models is #234.
- **Uncountable nouns are decided by the English spelling dictionary.**
  The rule first given by the controller ("use the noun itself when the
  library lists it among its plurals") was wrong; the library does that
  for "part" and "class" too.

**What the reviews found**

- Plan review, two rounds: four expected results in the test tables were
  wrong against the pipelines; the 未然形 was generated before れる and
  せる; several replacements with different spans and a grown span across
  domains were undefined.
- R1 (Tasks 1 to 3): made-up comparatives that passed the round trip
  ("significanter"), capitals inside a head lost ("Vms"), a finding lost
  depending on the order of domains, plurals of uncountable nouns, the
  仮定形 without ば, the article across a line break.
- Final review: the editor's answer disagreed with the generator; "a
  8-bit picture". The fix wave introduced a wrong answer for "delete",
  "select" and "open", fixed in a follow-up.
- Copilot, two rounds, six findings, all valid: "an unary operation" and
  "a onerous task"; "We was ready." for the replacement "be"; the editor
  claimed forms for English nouns and verbs without trying them; the
  Japanese editor answer ignored the stored part of speech, and after the
  first fix still a verb stored as an adjective.

**Verification**

Backend 2426 passed on SQLite and 3012 on Postgres; suite runtime
unchanged against the start of the branch. Frontend 1409 tests, lint with
the seven warnings that were there before, build. Browser trial on a
scratch stack: generated suggestions applied by click in English and
Japanese give the right text. Measured on a text with 200 generated
forms: 7 to 10 ms added with a warm cache, about 0.8 ms per form the
first time, about 0.3 s for the first use of the library in a process.
The Japanese was written and checked by models only.

**Known limits**

A replacement without a stored part of speech takes that of the word it
replaces ("We sorted the list." with "word class" gives "word classed").
"more significant" is not generated. The past of "be" is not generated.
A generated plural can match another concept's forbidden term. Any error
of the library switches English forms off until the process restarts.

**Execution**

Five tasks by one agent each, two on the top tier (English and Japanese
replacements). One review after Task 3 and one of the whole branch, each
with a fix round and a re-check. Rulings, measurements and review results
are in the plan.

## 2026-11-29 — Terminology T2.0: exact and casing matching on phrase matchers (PR #239)
Commits: `228ab70`…`19bf5a2`

Issue #230. Backend only; no change to the API, the database or the
frontend.

**What was built**

- **Exact and casing matching for the western languages** no longer scans
  the text once per term with a regular expression. The text is split
  into words once (`\w+|[^\w\s]`, the same word class as the old boundary
  test), and spaCy phrase matchers find all terms in one pass
  (`app/checkers/token_matching.py`).
- **Multi-word terms match across any whitespace**: line break, tab,
  double space, no-break space. A term must have whitespace where the
  text has it and none where the text has none ("E-Mail" is not found in
  "E - Mail"). Messages and casing comparisons show such a hit with
  single spaces; the span stays the literal text.
- **A cache of matchers**, keyed by language, source and the terms
  themselves, bounded by the total number of terms (50,000), not by
  entries. Japanese and Chinese use the same cache with the tokens of
  their pipelines.
- **Golden test data** in `backend/tests/data/terminology_t2_0/`: a
  termbase of 88 concepts, 291 cases in six languages, the findings of
  the old path and the expected ones, and `seed.py`, which loads all of it
  into a scratch server. Each case carries a mark: same finding, new
  finding, or finding gone.

**Decisions**

- **The phrase matcher for all languages**, as the issue asked, and not
  a matcher of our own. The first proposal, a trie in the project, was
  turned down by the owner: one way of term matching, not one more.
- **A plain word split, not the tokenizer's tokens**, for the western
  languages. The tokenizer keeps "E-Mail-Adresse" and "e.g." whole and
  differs per language, so terms inside them were lost. The split needs
  no pipeline and leaves room for protected spaces in terms later.
- **Case is ignored exactly as the regular expression did**
  (`ignore_case`, built on the regex engine's own tables), so that "ı",
  "ſ", "ς" and "K" (Kelvin sign) still match. Japanese and Chinese keep
  `str.lower`.
- **The spec fixed its own test data.** Termbase and cases were written
  with the spec and recorded against the old path before any code
  changed, so neither the plan nor the implementer chose what counts as
  right.

**What the reviews found**

- Check of the design against a prototype: the cache key needed the term
  group; Japanese and Chinese must be exempt from the rule for
  overlapping hits of one term; terms with leading or trailing whitespace.
- Plan review, two rounds: a cache of 64 entries could have held about
  2 GB, hence the bound by terms; the order of the whitespace rule and
  the overlap rule was not stated; a test that could not fail.
- Copilot on the draft: the golden projection could not tell findings of
  different rules apart; the spec claimed that checks run in a thread
  pool, while they run on the server's event loop (#240).
- Final review: stale passages and numbers in the documentation; an
  assertion on the pipeline where the analysis already carried the model
  name.
- Copilot on the implementation, both valid: `str.lower` lost hits the
  regular expression had found; the whitespace pattern was built for
  every candidate of a repeated word.

**Verification**

Backend 2519 passed on SQLite and 3128 on Postgres; suite runtime
unchanged (29 s and 39 s locally). The new path against the old pattern
on 16,183 pairs of term and text from the golden data: no difference
outside the intended changes. Browser trial on a scratch stack by the
assistant and afterwards by the owner. Measured, one check of a text
against a domain:

| Terms | Before | After, first check | After, following |
|---|---|---|---|
| 1,000 | 46 ms | 12 ms | 5 ms |
| 10,000 | 460 ms | 125 ms | 51 ms |

Of the 51 ms about 45 are the read of the terms from the store. Memory:
22 to 33 MB per 10,000 cached terms.

**Known limits**

An inflected form inside a hyphenated word, and of a multi-word term
across a line break, is still not found (#237). The cache lock has no
test that could prove it, since checks run on the event loop (#240). A
term of thousands of identical words costs quadratic time inside the
phrase matcher.

**Found in the owner's trial, all older than this branch (#241)**

A forbidden "&" is reported inside the preferred "AT&T"; terms are found
inside URLs; "und" replaces "&" without spaces ("MüllerundSöhne");
"STRASSE" in a line of capitals is reported against "Straße". #241 is to
be done before T2.1.

**CI**

A time bound of 1.5 s in a new test failed on the runner three times in
a row after having passed once. It was replaced by a count of
comparisons, which also guards the order of the two rules. An older time
bound in `test_check_api.py` failed once in the same runs (#242).

**Execution**

Five tasks by one agent each, one review after Task 3 and one of the
whole branch, each with a fix round and a re-check. Rulings, measurements
and review results are in the plan.

## 2026-12-02 — Research note: Danish, Swedish and Norwegian Bokmål (PR #243)
Commit: `2407732`

Documentation only: `docs/notes/2026-12-02-scandinavian-languages-feasibility.md`.
Prompted by a colleague's question about Danish; the two neighbouring
languages were examined with it because the tool chain is the same.

**Findings**

All three languages work with the existing stack. The small spaCy 3.8
pipelines and the Hunspell dictionaries from the pinned repository were
loaded and run against our own code. Norwegian is close to the German
pipeline; Danish and Swedish parse clearly worse, Danish and Norwegian
have no fine-grained tags. `pyspellchecker` has no word list for any of
the three, so the spelling gate on suggestions would be skipped unless
Hunspell becomes the only gate there. LanguageTool has almost no rules
for these languages.

**Decisions recorded in the note**

No native reviewers are available. The languages rely mainly on model
checks, plus a small rule pack per language written from official
sources and run over the treebank of its language to count false
alarms. Small spaCy models. The interface is translated into all three.

**Observations**

The first research agent stalled for half an hour on GitHub downloads
that timed out, and its report file was refused. The GitHub sources were
fetched again later in the session and the note corrected: a parsing
figure for the KBLab Swedish pipeline was wrong, and the DaCy and KBLab
models turned out to require spaCy 3.5 and 3.0.

The smoke test is nine sentences by a non-native writer. What could not
be confirmed is listed at the end of the note.

## 2026-12-23 — Terminology T2.0b: protected spans, spaces and capitals of replacements (PR #248)
Commits: `55d270e`…`c46315b`

Closes #241, the four findings of the owner's trial of T2.0. Spec and plan:
`docs/superpowers/{specs,plans}/2026-12-22-terminology-t2-0b-protected-spans*`.

**What changed**

- **Approved terms protect their text**, across all checked domains and
  also in inflected forms: "&" in "AT&T" is no longer reported.
- **No terminology finding in addresses:** URLs, email addresses, Markdown
  link targets (`addresses.py`). Link text and title are still checked.
- **A word that replaces a symbol gets its spaces**: "Müller&Söhne"
  becomes "Müller und Söhne". The sidebar shows the added space as "␣".
- **Capitals are kept**: "LOGIN PRÜFEN" becomes "ANMELDUNG PRÜFEN"; an
  approved term in such a line ("STRASSE" for "Straße") is not reported.

`check_domains` finds the hits of all domains first, drops the protected
ones, and only then fits suggestions and resolves overlaps.

**Decisions**

- **Owner:** protection goes by the spelling of the longer term; link
  targets are protected too; inflected approved terms protect, although
  that needs the language analysis for approved terms. Only the approved
  terms that can matter for a hit are analysed.
- **Added to the approved design after the final review:** a spelling
  finding stays if the approved term has the word only in another case.
  "e-mail-Adresse" is still reported.
- **Approved-only concepts cost time now**, because they have to be loaded:
  10,000 of them 115 to 117 ms instead of 76 ms, above the limit of the
  spec. Accepted rather than adding a special case.
- **No-break spaces after a replacement** are tolerated only in and next to
  the edit. Chromium also rewrites untouched spaces there, so the stricter
  rule Copilot proposed would report ordinary deletions as failed.

**What the reviews found**

- Plan review: eleven findings, among them two tests that could not fail.
- Final review: a longer approved term hid spelling findings; a hit in
  capitals suggested the identical text. The first fix brought two false
  findings and a quadratic loop, all corrected.
- Copilot, two rounds, eleven findings, all valid: six on link targets,
  now one scanner that reads complete links; two on overlaps of one term,
  resolved before other hits were dropped; `&` and `*` in email addresses;
  no-break spaces; repeated work per hit in capitals.
- Automatic security review: the overlap fix made a term of thousands of
  repeated words slow. Overlapping hits are now collected only for terms
  of up to ten words. The remaining cost is older and needs a maximum
  length for terms (#249).

**Verification**

Backend 2807 passed on SQLite and 3509 on Postgres, frontend 1421. Golden
data: 53 new cases, 344 in total; nine of the 291 old ones change, as the
spec lists. Browser trial by the assistant on a scratch server, before the
Copilot fixes; the no-break space rule was tried separately in Chromium. A
check of 5,000 characters against 10,000 terms takes 56 ms instead of 51
to 52 ms, one of 100,000 characters with about 7,000 findings 105 to
112 ms instead of 59 to 72 ms (both measured before the Copilot fixes).

**Known limits**

An inflected approved term does not protect across a line break (#237) or
without a language model. Host names without a path ("web.de") are no
addresses. The rules checker and the model checks still look inside
addresses. A termbase that forbids an old host name no longer catches it
inside a full URL.

## 2026-12-23 — Dependabot round and ws security bump (PR #250)

Two Dependabot PRs: #245 (the extension group, 6 updates) and #246 (the
frontend group, 11 updates, among them vite 8.4.2 and `@codemirror/view`
6.44.2). #246 failed the licenses drift gate. The diff in the CI log was
three version headings, so they were edited by hand instead of running the
Linux container; the file has the same blob hash as the one CI generated.

`npm audit` also reported ws (high, GHSA-37g9-w4hg-h9qr, memory exhaustion
through automatic pong responses) in both projects, for which Dependabot
had opened neither a PR nor an alert. This PR moves ws to 8.23.4 in both
lockfiles. It is a development dependency of happy-dom, so no release is
needed for it. Frontend 1421 and extension 261 tests pass, and `npm audit`
is clean in both projects.

## 2026-12-23 — v0.10.0 rollout: inflected matching and protected spans deployed (PR #251)

Minor release for PR #231, #236, #239 and #248, plus the dependency
updates #245, #246 and #250. All checks on main were green before the tag.
Tag push → release workflow → GitHub release.

Schema change: `concept_terms` gains `match_inflections` and
`match_compounds`. The owner ran `init-db` under the admin DSN and then
`fly deploy --ha=false -c deploy/fly/fly.toml`, without a stop. Rehearsed
before on SQLite with the v0.9.0 code: it keeps reading and writing terms
once the columns exist, and 0.10.0 refuses to start without them.

TLS 1.3 only: fly.toml had restricted port 443 to TLS 1.3 since Fly
release v16 (2026-12-03), as an uncommitted `[[services.ports]]` block.
That gave the machine a second service on port 443 without an internal
port. The proxy log shows one refused connection to port 8080, where the
app does not listen, on the morning of the rollout; the second service is
the likely cause. The setting is now `[http_service.tls_options]`, pinned
by a test.

Verified: single machine (Fly release v17), started, checks 1/1, one
service, image 0.10.0 with the digest of the GHCR linux/amd64 entry,
`/api/health` 200 reporting 0.10.0, TLS 1.2 refused and TLS 1.3 accepted.
The new terminology functions were not tried on the live app from this
side.

## 2026-12-23 — Terminology view under late and failed answers (PR #252)

The three points #217 had left out because their code is shared (#218).

- **Error messages.** `useCrudError` cleared the message on every success,
  so of two actions under way the success of one hid the failure of the
  other. A success now clears only if no failure was reported since its
  action started. The issue had proposed "clear only if no newer action has
  started"; that misses the order in which the earlier action fails and the
  later one succeeds.
- **Failed loads.** The concept list and the domains say when they could not
  be loaded. The list keeps its own message, so an unrelated success does
  not clear it.
- **Domain list.** Header and view share one ordered fetch
  (`terminology/refreshDomains.ts`). A failed fetch leaves the list alone;
  logout and a change of user empty it already.
- **Open entry.** It stays when its domain leaves the list, changed or not,
  with a notice; the next domain is selected once the writer has left it.

**Observations**

The interface language nearly became a trap twice. A callback that formats
its own message depends on the catalog, so a language switch gives it a new
identity and re-runs every effect that depends on it: one would have fetched
the domains again and cleared an unrelated message, the other would have
closed an entry with unsaved changes. Both messages are now formatted
outside those dependencies, and both cases have a test.

The plan review built all four tasks in a scratch copy and found eight
errors in the plan, among them tests that would have passed without the
behaviour they were for.

**Verification**

Frontend 1449 passed (1421 before), embed bundle check clean. Each new rule
was removed once to see its test fail. The final review and Copilot found
nothing that blocks a merge; two one-line findings of the final review are
fixed here, two older problems are #253. Not tried in a real browser.

## 2026-12-23 — Terminology view: failed domain refetch, Enter in the new-domain field (PR #254)

The two older problems the final review of #252 had found (#253), built
from a short spec without a separate plan.

- **Refetch.** Renaming, creating and deleting a domain send the change and
  fetch the domains again. If only the fetch failed, the view said "Change
  failed", and a renamed or new domain did not show up. It now puts the
  change into the list itself (`refreshAfterChange`) and says that the
  domains could not be loaded. A result from an earlier session stays out.
- **Enter.** With unsaved changes, Enter in the new-domain field opened the
  leave question, the focus moved to Cancel, and the same key press
  activated it. The field prevents the default action. No other field that
  acts on Enter opens a question.

**Verification**

Frontend 1453 passed; each new rule was removed once to see its test fail.
Both problems were reproduced in headless Chromium on a scratch server
first, and the same script passes after the fix. It also covered the open
entry of #252, which had not been tried in a browser: the text stays, the
notice shows, leaving asks first and then selects the next domain.

## 2026-12-23 — Terminology: maximum lengths for the texts of a concept (PR #256)

A term could be saved that the term check then refused, and nothing stopped
a text of several megabytes (#249). Limits now: term 200 characters, example
sentence 1,000, definition, source, status reason and change comment 2,000
each.

- **Server.** The store checks every text of a saved section
  (`text_too_long`, 409); the request models limit the comment (422).
- **Editor.** One line per field that is too long, in seven languages, and
  no save until it is shortened. Pasted text is not cut off, except in the
  comment field.
- **Stored longer texts** stay and are still searched. They have to be
  shortened when their language section is saved again.

**Observations**

The limits could not go on `TermInput`, the obvious place: the migration of
old terms builds the same objects, so one long old row would have stopped
the server from starting.

The first proposal left definition, source and status reason without a
limit, because no matching depends on their length. The owner asked for one,
and the code gave the reason: the definition and the status reason are
copied into every finding, and the change comment into every entry of the
change log. What can still grow without a limit (domain texts, terms per
concept, findings per check) is #255. The decision for the import is on
#208.

**Verification**

Backend 2845 passed (Postgres variants in CI), frontend 1472 passed. Rules
were removed or changed one at a time to see their tests fail. The branch
review and Copilot found no defects. Tried in a real browser on a scratch
server: every field at its limit and one character over, emoji, all seven
languages, and a stored term over the limit.

## 2026-12-26 — Terminology: a finding names the matched term (PR #259)

Under a terminology finding the sidebar showed the internal rule id (#232).
It now shows the matched term, its status and its domain, for example
"Terminologie · leiten (verboten) · Produktdoku".

- **Server.** A terminology finding carries the matched term in the new
  field `term`. The rule id is unchanged.
- **Sidebar.** The domain name opens the term in the terminology screen:
  details open, scrolled into view, focused. The embed page and the browser
  extension show the line without a link.
- **Terminology screen.** A note says so if the term or its domain no longer
  exists. A long list or entry scrolls inside its pane.

**Observations**

The branch review found the note stretched to about 250 pixels above a
short list; the wrapping flex row shared the free height between them. The
grid that replaced it first kept another old behaviour on purpose: a long
list scrolled the whole page and moved the header off the screen. Copilot
objected, and measuring both versions showed that its one-line change was
better.

One line of the plan turned out to be dead code: removing it broke no test,
because selecting or creating a domain already forgets the link target. It
was left out.

Still open: findings in the sidebar cannot be selected by keyboard, so the
link cannot be reached that way either, and very long words run out of the
finding box.

The first Postgres run in CI failed before its tests started, because the
download of the spelling dictionaries got a 503 from GitHub.

**Verification**

Backend 2846 passed (Postgres variants in CI), frontend 1499 passed. Rules
were removed or changed one at a time to see their tests fail. Tried in a
real browser on a scratch server: inflected form, compound, shared
read-only domain, long term, deleted term, an entry with 31 terms, dark
mode and the embed page. The layout has no unit test; it was measured in
the browser.

## 2026-12-26 — Terminology: Japanese and Chinese compounds (PR #264)

The switch "Also match inside compounds" now works for Japanese and Chinese
(#227): 委員会 is found in 選挙管理委員会, 经理 in 总经理. The issue had left
Chinese out; the owner agreed to include it, because the problem is the same.

- **Matching.** Text and terms are cut into smaller units and compared.
  Japanese uses the finest split of the tokenizer. Chinese has none, so a
  term counts when it lies inside a single longer token.
- **Finding.** It marks the whole word and offers no replacement, as in
  German.
- **Editor.** The switch and the check of the example sentence work for both
  languages.

**Observations**

Chinese is less precise: 数据 is also found in 数据库. An approved term for
the whole word keeps it from being reported. Japanese misses compounds that
the tokenizer treats as one unit, such as 学生 in 大学生. The test data
records 121 word pairs, including the missed ones.

The approved design ignored a Japanese hit made of whole tokens, assuming
that the exact pass reports it. The branch review found the exception:
正社員 is one token alone but two in 女性正社員, so nothing reported it. The
first fix still filtered and ranked such a hit like a compound, which
Copilot found. It now follows the rules of an exact match.

Found on the way, both older than this change: Chinese terms that are missed
although they stand alone (#262), and a server error for Japanese texts over
about 16,000 characters (#263).

**Verification**

Backend 2908 passed (Postgres variants in CI), frontend 1500 passed. Rules
were removed or changed one at a time to see their tests fail. Both
languages were tried in a real browser on a scratch server, before the fix
for Copilot's finding, which is covered by tests only.

## 2026-12-26 — CI: cached spelling dictionaries (PR #265)

Both backend jobs downloaded the Hunspell dictionaries on every run. A 503
from GitHub failed the build several times that day before any test ran. The
owner suggested the build cache.

- **Cache.** `test` and `test-postgres` restore the dictionaries from the
  Actions cache. The key contains the hash of `install-dictionaries.sh`, so a
  new pinned revision is downloaded.
- **Retries.** The script repeats a failed download up to five times. The
  cache does not replace this: GitHub removes entries unused for seven days,
  and the first run after a change of the script has none.

**Verification**

Against a local server that answers 503 twice per file, the old script fails
and the new one installs the files; with a permanent 503 it still fails. In
CI the first run downloaded and saved, the second restored and skipped the
download in both jobs. When both jobs save at the same time, one of them logs
"Failed to save"; this is harmless.

## 2026-12-26 — Checks of long Japanese texts (PR #266)

A check of a Japanese text over about 16,000 characters failed with a server
error, because the tokenizer accepts only 49,149 bytes per call (#263). Such
texts are now processed in parts of at most 1,900 characters and the results
joined.

**Observations**

The issue proposed to split the text for the tokenizer. That alone would have
been worse than the error: the language pipeline needs about 50 KB of memory
per character, so a text of 48,000 characters takes 2.7 GB, on a server with
2 GB. The pipeline therefore runs on the parts too.

The tokenizer has a second limit, after normalization, which a text of
unusual characters can reach earlier. The part size stays below both.

The first version cut before a space. spaCy keeps a single space with the
word before it, so a term with a space would have been missed at a cut. The
comparison with the tokens of the whole text found this.

Copilot found that the first version failed with `ja_core_news_sm`, the
fallback model named in the settings, which reports no finer splits.

Copilot also doubted the cuts, rightly. The first version preferred line
breaks, which in hard-wrapped text lie inside sentences: 10 of 377 findings
changed. With sentence ends first, none changed in 60 cuts of wrapped text,
lists, quoted speech and normal paragraphs.

The owner chose to check texts of every length, without a lower limit for
Japanese. A text of 200,000 characters holds the server for 42 s; #240
expected about two seconds.

**Verification**

Backend 2936 passed (Postgres variants in CI). Texts of 17,000, 48,000 and
200,000 characters were checked through the API, with a peak of 630 to
844 MB. 60 random texts gave the same tokens in parts as whole.

## 2026-12-26 — Terminology T2.2: other spellings of Japanese terms (PR #267)

Many Japanese words have several accepted spellings (サーバ and サーバー, 引越し
and 引っ越し, 行なう and 行う). Until now each one had to be entered as a term.
A third switch per term now finds them: a preferred term reports every other
spelling and offers its own as the replacement, a forbidden or deprecated term
is reported in all its spellings.

**Decisions**

- **What counts as one spelling.** The dictionary's normalized forms must be
  equal, but they also join words that differ in meaning. The readings must
  therefore be equal too, apart from the long-vowel mark.
- **Different kanji** are joined only in words written entirely in kanji. The
  owner did not want verbs such as 聞く and 聴く treated as one, because the
  kanji can carry a difference in meaning. Harmless pairs such as 切換え and
  切り替え are missed for this reason.
- **The writer's own entries win.** An admitted spelling is never reported,
  and an entry for a spelling keeps its own status and reason.
- **Inside compounds** another spelling is reported without a one-click
  replacement.

**Observations**

The plan let the part of speech limit every hit. A noun term then missed
ユーザ登録する, because the tokenizer reads the noun as a verb before する. It
now limits only hits that are not in the term's own form.

Copilot found that a phrase with a space, such as Web サーバを使う, did not
protect a longer approved phrase when inflected: its dictionary form was
compared without the space. The same cause made the checker report inflected
forms of an approved phrase.

Its second comment asked to add the column to the upgrade steps for 0.10.0.
That version is released without it. The next release needs a note of its own
in `docs/fly-deployment.md`: `init-db` adds `match_spellings` and must run
before the deploy.

Two follow-ups: polite requests such as お申込みください are missed for most
nouns (#268), and the term check calls some uses "not matched" that the
checker reports (#269, older than this change).

**Verification**

Backend 3046 passed (Postgres variants in CI), frontend 1521 passed. 187 word
pairs are test data, including those that are missed on purpose. With 1,000
terms a check of 5,000 characters takes 14.6 ms longer (limit set: 20 ms).
The editor and the checker were tried in a real browser on a scratch server,
before the fix for Copilot's finding, which is covered by tests only.

# Backend architecture

The backend is a Python 3.12+ / FastAPI service (managed with [uv](https://docs.astral.sh/uv/))
that turns text into **findings**: structured quality issues with exact character spans,
explanations, and one-click fixes. It combines deterministic local checkers (a YAML rule
engine and a terminology checker) with a pluggable LLM checker whose non-deterministic
output is gated by deterministic verification (anchoring and suggestion vetting).

For hands-on usage (install, config, curl examples) see the [root README](../README.md).
This document explains how the pieces fit together and why.

## Module map

```
backend/
├── app/
│   ├── main.py                  # app factory: builds and wires all singletons
│   ├── manage.py                # operator CLI: `python -m app.manage <command>`
│   ├── core/
│   │   ├── config.py            # Settings (YAML file + defaults); no secrets
│   │   ├── auth.py              # secrets, password hashing, HS256 tokens, TokenVerifier
│   │   ├── permissions.py       # LLMPolicy, policy_for/features_for, resolve_llm_selection (M4)
│   │   └── models.py            # the Finding contract shared with the frontend
│   ├── api/                     # one FastAPI router per resource
│   │   ├── checks.py            # POST /api/checks + SSE event stream
│   │   ├── suggestions.py       # on-demand LLM fixes and sentence rewrites
│   │   ├── llm_gate.py          # get_effective_provider: the one path from a request to a provider
│   │   ├── rules.py             # rule catalog + reload
│   │   ├── terminology.py       # domain CRUD; concept endpoints
│   │   ├── profiles.py          # checking-profile CRUD + reset
│   │   ├── documents.py         # document CRUD + auto-titling
│   │   ├── folders.py           # folder CRUD + per-folder defaults
│   │   ├── validation.py        # shared validate_name() name guard
│   │   ├── providers.py         # provider availability + live model discovery
│   │   ├── routing.py           # tier routing table + per-tier availability
│   │   ├── languages.py         # supported languages + NLP model status
│   │   ├── deps.py              # get_current_user / require_admin
│   │   ├── auth.py              # POST /api/auth/login|password, GET /api/auth/me
│   │   └── admin.py             # /api/admin/users list/create/patch, /api/admin/tiers list (require_admin)
│   ├── checkers/
│   │   ├── pipeline.py          # duplicate-diagnosis dedup between checkers
│   │   ├── terminology.py       # terminology checker (exact, base-form, compound and spelling passes, casing, protected spans)
│   │   ├── addresses.py         # the URLs, email addresses and link targets of a text
│   │   ├── surroundings.py      # capitals and spaces around a range of text, for suggestions
│   │   ├── term_forms.py        # base forms of a term, the cache of them, part-of-speech tables
│   │   ├── compounds.py         # the German compound rule
│   │   ├── cjk_compounds.py     # Japanese and Chinese: terms inside a word the tokenizer keeps whole
│   │   ├── japanese_spellings.py # the other spellings of a Japanese word (サーバ for サーバー)
│   │   ├── token_matching.py    # word split, cached phrase matchers of the exact and casing passes, `phrase_matches`
│   │   ├── term_check.py        # POST /api/terminology/term-check: advice for a draft term
│   │   ├── replacement_forms.py # the generated replacement for an inflected hit; the span a finding grows to
│   │   ├── replacement_en.py    # English: the form, the head of a phrase, the article
│   │   ├── replacement_ja.py    # Japanese: the table of endings, the following particle
│   │   ├── rules/               # deterministic YAML rule engine
│   │   │   ├── engine.py        # RuleEngine + RuleConfig (profile filtering)
│   │   │   ├── loader.py        # YAML loading & validation, rule identity
│   │   │   ├── checks/          # one module per check type (existence, ...)
│   │   │   ├── text.py          # sentence splitting, message formatting
│   │   │   └── context.py       # CheckContext passed to check functions
│   │   └── llm/
│   │       ├── provider.py      # LLMProvider protocol + FakeProvider
│   │       ├── _http_chat.py    # shared HTTP chat-completion skeleton
│   │       ├── ollama.py        # local Ollama (HTTP API, streaming) — on _http_chat
│   │       ├── claude.py        # Anthropic SDK
│   │       ├── openai_compat.py # OpenAI + Mistral (shared /v1 dialect) — on _http_chat
│   │       ├── bedrock.py       # AWS Bedrock (boto3, credential chain)
│   │       ├── prompts.py       # per-language prompts + profile instructions
│   │       ├── checker.py       # response parsing → anchored Findings
│   │       ├── anchoring.py     # quote → span resolution (the LLM gate)
│   │       └── vetting.py       # deterministic vetting of LLM fixes
│   ├── nlp/registry.py          # lazy per-language spaCy pipelines
│   ├── nlp/analysis.py          # TextAnalysis: tokens and full analysis of one text, built once per request
│   ├── nlp/parts.py             # cuts a long Japanese text for the pipeline and joins the results
│   ├── nlp/dictionaries.py      # Hunspell dictionaries, loaded once (vetting, compound pass), and the cache of word stems
│   ├── nlp/english_forms.py     # English word forms and lemmas from LemmInflect, the only module that imports it
│   └── services/
│       ├── db/
│       │   ├── __init__.py      # seam contract: Database/Row protocols, UniqueViolationError, migrate_columns()
│       │   ├── sqlite.py        # SqliteDatabase
│       │   └── postgres.py      # PostgresDatabase (B15 PR2) — imported lazily, only when selected
│       ├── ownership.py         # GlobalReadOnlyError, visible_clause, is_visible, require_writable — the shared owner checks
│       ├── jobs.py              # in-memory check jobs, scoped to their creator
│       ├── terminology/         # package: domains and concepts (language sections, terms), change log, legacy-term migration — owner-scoped, nullable owner_id
│       ├── profiles.py          # checking profiles — owner-scoped, nullable owner_id
│       ├── documents.py         # documents — owner-scoped, NOT NULL owner_id
│       ├── folders.py           # folders + per-folder defaults — owner-scoped
│       ├── seed.py              # example terminology domain and its concepts (global rows, origin `seed`)
│       ├── seed_profiles.py     # Standard + example profiles per language (seeded as global rows)
│       ├── users.py             # UserStore: users + admin_audit tables; per-user token_epoch
│       └── seed_admin.py        # bootstrap the first admin from the environment
├── rules/<lang>/<category>/*.yml  # the shipped rule catalog
├── demos/                       # seed example texts for profiles
└── tests/                       # pytest suite (one module per unit)
```

See [Authentication and user accounts](#authentication-and-user-accounts)
below for the auth/admin/manage modules just added to this map, and [Tiers
and LLM policy](#tiers-and-llm-policy) for `permissions.py`/`llm_gate.py`.

## The Finding contract

Everything hangs off one shape, defined in `app/core/models.py` and mirrored as a
TypeScript interface in the frontend (`frontend/src/types.ts`):

```json
{
  "id": "uuid",
  "category": "spelling|grammar|style|clarity|vividness|correctness|terminology",
  "severity": "error|warning|suggestion",
  "source": "llm|rule|terminology",
  "rule_id": "style.weasel-words",
  "message": "explanation shown to the writer",
  "span": {"start": 120, "end": 135, "text": "exact flagged text"},
  "suggestions": ["replacement 1", "replacement 2"],
  "advice": ["non-applicable guidance the LLM wrapped in parentheses"],
  "term": {"uid": "uuid", "text": "log in", "usage_status": "forbidden", "domain_id": 7}
}
```

`term` is the term a terminology finding is about; it is `null` for rule and LLM findings.

Two invariants keep the rest of the system simple:

- **Spans are exact.** `span.start`/`span.end` are character offsets into the checked
  text and `span.text` is the verbatim slice. Checkers that cannot guarantee this
  (i.e. the LLM) must prove their spans through anchoring or their findings are dropped.
- **Suggestions are drop-in replacements** for exactly the spanned text. Applying one
  is a plain text substitution; the frontend never has to interpret them.
- **Advice is display-only.** `advice` (also on `SuggestionResponse`, see [Parsing,
  anchoring, vetting](#parsing-anchoring-vetting--the-deterministic-gate)) is guidance
  that cannot be applied as a substitution — it is never a candidate for the apply path.

`Language` (en, de, fr, es, it, ja, zh) is the second shared enum; every rule, term,
profile, and prompt is language-scoped.

## Application assembly

`create_app()` in `app/main.py` is a plain factory: it loads `Settings`, constructs all
long-lived objects, and hangs them off `app.state` — no globals, no import-time side
effects, which keeps tests trivial (each test builds its own app with its own temp DB
and a `FakeProvider`).

Singletons on `app.state`:

| Object | Role |
|---|---|
| `settings` | validated `Settings` (see below) |
| `terminology_store` | domains and concepts (SQLite or Postgres, see [the `db/` seam](#documents)) |
| `profile_store` | checking profiles (SQLite or Postgres, see [the `db/` seam](#documents)) |
| `rule_engine` | all YAML rules, loaded and validated |
| `jobs` | in-memory `JobManager` for check jobs |
| `nlp` | `NlpRegistry` of lazy spaCy pipelines |
| `provider_factory` | `(name?, model?) -> LLMProvider` |
| `user_store` | `UserStore` — users + admin_audit (see [Authentication](#authentication-and-user-accounts)) |
| `auth_secret` | resolved HS256 signing secret (never logged) |
| `token_verifier` | `LocalTokenVerifier` bound to `auth_secret` |
| `login_throttle` | in-process `LoginThrottle`, per-(email, IP) backoff |

The **provider factory** is the only place that knows how to construct concrete LLM
providers; everything else works against the `LLMProvider` protocol. Besides the five
built-ins, `extra_providers` entries from config (OpenAI-compatible endpoints such as
DeepSeek, Qwen, or OpenRouter) are constructed generically. API keys are read from the
environment at construction time (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`,
`MISTRAL_API_KEY`, `<NAME>_API_KEY` for extras; Bedrock uses the standard AWS
credential chain) — they are never stored in config or the database. `main.py`'s
factory looks up the built-in keys via `BUILTIN_ENV_KEYS` (`app/core/config.py`), a
`{"claude": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "mistral":
"MISTRAL_API_KEY"}` map — the single place these three env-var names are spelled out in
code; every other reference to them is a docstring/config-example string, not a literal
the factory re-derives.

Startup also seeds the database idempotently: an example terminology domain
(`seed_terminology`) and per-language checking profiles (`seed_profiles`, see
[Checking profiles](#checking-profiles)).

### Configuration

`Settings` (`app/core/config.py`) is a pydantic model with sensible defaults, optionally
overridden by `backend/config.yaml` (`config.example.yaml` documents every key). Notable
knobs: `db_path`, `database.backend` (`sqlite` default | `postgres`, see [the `db/`
seam](#documents)), `rules_dir`, `seed_terminology`, `seed_example_profiles`,
`vet_suggestions`, `dictionaries_dir`, per-provider base URLs and default models,
`providers.extra_providers` (named OpenAI-compatible endpoints — validated at load:
lowercase identifier names that don't shadow built-ins, since the name derives the
`<NAME>_API_KEY` env variable), and the per-language spaCy model map (`nlp.models`),
and the routing section (`routing.default_tier`, per-language tier maps — validated
tier/language names, per-language override of shipped defaults).

**CORS is config-driven, not hardcoded** (`cors.origins`, default
`["http://localhost:5173"]` — the Vite dev server). `create_app()` passes it straight
to `CORSMiddleware` as `allow_origins`; `allow_credentials` is deliberately left unset
(`False`) since Bearer-header auth needs no cookie/credentials mode, and turning it on
alongside a permissive origin list is a common misconfiguration this avoids by
construction. A deployment serving the frontend from anywhere other than
`localhost:5173` — a built `vite preview`, a different port, a real domain — must set
`cors.origins` in `config.yaml`; there is no environment-variable override, because
`load_settings()` only reads YAML (`config_file` param aside, used by tests and
one-off scripts, never by `main.py`'s own `app` attribute).

**`embed.allowed_ancestors`** (`EmbedSettings`, spec B43) lists the origins allowed to
iframe the `/embed` surface, sent as the `frame-ancestors` CSP directive on that route
only (see [Single-origin serving](#container-deployment-b17)). Default empty renders
`frame-ancestors 'none'` — embedding is off until a deployment opts in. Each entry must
be the bare word `self` (YAML's own quotes around `'self'` are stripped either way,
normalized internally to the literal CSP token `'self'`) or a `scheme://host[:port]`
origin — validated by parsing the scheme, each hostname label, and the port
separately, not a single regex `fullmatch` against the whole string (a permissive
`scheme://host(:port)?` pattern would full-match strings that aren't valid origins,
e.g. an out-of-range port or a label starting with a hyphen). No wildcards, no paths,
lowercase scheme only, no trailing-dot FQDNs, no underscores in a label. **IPv6 bracket
literals are supported** (C2, #134) — `[<literal>]` with an optional `:port`, e.g.
`http://[::1]:8000` — validated with `ipaddress.IPv6Address` (which rejects
IPv4-in-brackets and non-address strings), except zone IDs (`fe80::1%eth0`), accepted by
`IPv6Address` since Python 3.9 but rejected here explicitly since a zone ID can never
match a real `Origin` header. Validated at startup like the other embed/proxy knobs; a
malformed entry fails boot rather than silently disabling the whole CSP directive in
some browsers. YAML-only, same as `cors.origins` and `environment` — no
environment-variable override.

**The browser extension's allowlist entry is cross-pinned in CI.** The C2 browser
extension (`clients/browser-extension/`, see
[browser-extension.md](browser-extension.md)) ships with a `key` pinned in its
manifest so its unpacked extension ID is stable across machines; that ID is what
`deploy/fly/config.yaml`'s `embed.allowed_ancestors` allowlists
(`chrome-extension://<id>`). `backend/tests/test_fly_config.py`'s
`test_embed_allowlists_exactly_the_pinned_extension` reimplements the same ID
derivation (sha256 over the manifest's decoded `key`, first 16 bytes, nibble-mapped to
`a`–`p`) in Python and asserts the fly config's allowlist matches exactly — so rotating
the manifest key without updating the deployment config fails CI, not a user's side
panel.

**`environment` gates the API docs routes** (`dev` | `staging` | `production`,
default `production` — YAML-only, same as `cors.origins`, no environment-variable
override). `create_app()` passes `docs_url=None, redoc_url=None, openapi_url=None`
to the `FastAPI(...)` constructor whenever `environment` is not `"dev"`, so `/docs`,
`/redoc`, and `/openapi.json` are not registered as routes at all outside dev — not
merely gated behind auth. The default is fail-closed on purpose: a deployment that
forgets to set `environment` gets `production` (docs off), not an anonymously
reachable API surface; a developer who forgets gets their own docs turned off,
which is visible and harmless by comparison.

## The check flow

A check is a **job**: rules and terminology run synchronously (they are fast), the LLM
runs as a background `asyncio` task whose results stream to the client.

```
POST /api/checks {text, language, domain_ids, checkers, rule_config,
                  llm_provider, llm_model, llm_instructions}
  │
  ├─ analysis     : one TextAnalysis(text, language) for the whole request
  ├─ rules        : analysis.analysed() → RuleEngine.check(doc, rule_config)     (inline)
  ├─ terminology  : TerminologyChecker.check_domains(analysis=…), deduped across domains (inline)
  │
  └─ llm          : asyncio.create_task(_run_llm(...))                        (background)
                      └─ provider.generate() → parse → anchor → vet
                         → drop_duplicates(llm, fast findings) → job.add_findings()

202 {check_id, status, findings: [fast findings], skipped_rules, scorecard: null}
  │
GET /api/checks/{id}/events   (SSE; GET /api/checks/{id} is the polling fallback,
                                same shape, with `scorecard` filled in once set)
  ├─ event: checker_result {checker, findings}
  ├─ event: llm_progress   {tokens}        (throttled to every 25 tokens)
  ├─ event: scorecard      {consistency, flow, …}  (once, only if the LLM returned one)
  ├─ event: checker_error  {checker, error}   (on LLM failure; job still finishes)
  └─ event: done           {status}
```

Details worth knowing:

- **`CheckJob` / `JobManager`** (`app/services/jobs.py`): a job is an append-only event
  list plus an `asyncio.Event`; `stream()` replays history and then waits, so an SSE
  client that connects late (or reconnects) still receives every event. The manager
  keeps the last 100 jobs in an `OrderedDict` — state is in-memory and per-process by
  design (a check is ephemeral; the client re-checks rather than resumes after a
  restart). **Scoped to its creator (M3)**: `CheckJob` carries the `owner_id` passed to
  `JobManager.create(owner_id)` (`POST /api/checks`, from the authenticated caller), and
  `JobManager.get(job_id, *, owner_id)` treats a job whose `owner_id` doesn't match the
  requesting caller identically to a missing one (`None`) — both id-addressable
  endpoints, `GET /api/checks/{id}` and `GET /api/checks/{id}/events`, go through this
  same scoped lookup. This was a deliberate M3 addition beyond the plan's original
  document/folder/profile/domain scope: check ids are UUIDs (obscurity, not
  authorization) and findings carry quoted spans of the document text, so an
  unauthenticated-by-owner job lookup would have let any logged-in caller read another
  account's check results by guessing or observing an id, once documents themselves
  became private. `POST /api/suggestions` needed no equivalent change — it receives text
  in the request body and stores nothing server-side, so there is no persistent artifact
  for a foreign caller to address by id.
- **Cross-checker dedup** (`app/checkers/pipeline.py`): `drop_duplicates(candidates,
  existing)` discards candidates that repeat an existing diagnosis — an overlapping
  finding of the *same category*, or one flagging substantially the same span (the
  overlap covers the majority of the combined extent) in any category. Mere overlap is
  not enough: a whole-sentence finding (e.g. a sentence-length warning) must not shadow
  a different diagnosis on a few words inside it. Applied twice: across terminology
  domains (first domain wins) and to LLM findings against all fast findings
  (deterministic findings win — they are more precise and carry better fixes).
- **NLP degradation**: if the language's spaCy model is not installed, `analyze()`
  returns `None`, NLP-backed rules are skipped, and their ids are reported as
  `skipped_rules` so the UI can say so instead of silently checking less.
- **`client` tag (spec B43, C1).** `CheckRequest.client` (`app/api/checks.py`) is an
  enum-validated `Literal["web", "embed", "browser-extension", "vscode", "jetbrains",
  "simulator"]`, defaulting to `"web"`, that names which surface issued the check — the
  frontend's `checking/clientTag.ts` module-level singleton (`"web"` by default) sets it;
  the embed's bridge (`embed/bridge.ts`) calls `setClientTag(host.kind)` with whatever
  kind string the connected host's `hello` message names — `"simulator"` for the dev
  host simulator, `"browser-extension"` for the eventual C2 extension — falling back to
  `"web"` for any value outside the allowlist. It is accepted for forward compatibility
  but **not yet persisted**: `llm_usage` has no `client` column. Ledger recording is
  deferred to the next schema-touching story, landing together with B41's day-first
  index (#126).
- **Profile inputs are resolved by the client.** The check API is deliberately
  profile-agnostic: the frontend translates the selected profile plus any header
  overrides into `domain_ids`, `rule_config`, and `llm_instructions`, and likewise
  resolves a selected quality tier into concrete `llm_provider`/`llm_model` via the
  routing table before the request. The backend never needs to join a check against
  the profiles table.
- **Logging at swallowed-failure sites.** Failures that are intentionally not surfaced
  to the client as errors are still logged via a module-level `logger =
  logging.getLogger(__name__)`, so an operator can see them without instrumenting a
  debugger: `checks.py` logs a failed LLM check (`"llm check failed (provider %s): %s"`)
  before the job still finishes with a `checker_error` event; `documents.py` logs a
  failed auto-title generation (`exc_info=True`) before falling through to the fallback
  name; `providers.py` logs each provider's failed model-discovery call at `info` level;
  `routing.py` logs a failed Ollama availability ping at `info` level. None of these
  change client-visible behavior — they were previously silent `except` blocks.

## The rule engine

Rules are single-purpose YAML files under `rules/<language>/<category>/<name>.yml` —
a Vale-inspired formalism executed by our own engine (`app/checkers/rules/`). The file
path is the rule's identity: `rules/en/style/weasel-words.yml` → rule id
`style.weasel-words`, scoped to `en`. `(language, rule_id)` is the stable key that
profiles and the rule catalog reference.

`load_rules()` validates every file at startup (and on `POST /api/rules/reload`)
against `RuleSpec`, a pydantic model with per-type required fields. Invalid files
become `RuleError` entries — reported via `GET /api/rules`, never fatal.

Every rule also carries a required `examples:` block (`bad`/`good` sentence lists,
min 1 each) — a rule file without one fails to load. `tests/test_rule_examples.py`
runs the whole catalog against its own examples (bad must trigger the rule's own
`rule_id`, good must not), so the catalog tests itself; inline rule snippets used in
`tests/test_rule_engine.py`/`test_nlp_rules.py` get an auto-appended stub block via
`write_rule()` so each test only states what it's actually about — except the
`_engine_with_two_rules` fixture (also in `test_rule_engine.py`), which builds its two
rule files by hand and appends the same stub itself rather than going through
`write_rule()`.

Rules optionally carry a `pack:` slug (use-case pack; `None` for general
always-on rules; slugs are free-form strings discovered from whatever `pack:` values
appear in the files, so a new pack needs no code change). Every language currently
ships three: `marketing`, `techdocs`, `blog`. `GET /api/rules` echoes both `pack` and
`examples` per rule entry (`RuleInfo.examples` is the typed `RuleExamples` model, not
a loose dict, so the OpenAPI schema is honest) and adds a top-level `packs` key — a
flat sorted list of the distinct pack slugs discovered across the (optionally
language-filtered) catalog, not a per-language dict — so the frontend can build a
pack picker without hardcoding pack names.

Seven check types (`extends:`), each implemented as one function in
`checkers/rules/checks/` and dispatched via the `CHECKS` table:

| Type | Flags | Needs spaCy |
|---|---|---|
| `existence` | tokens (word-bounded, CJK-edge-aware) or `raw` regexes | no |
| `substitution` | bad→preferred map; the suggestion comes free | no |
| `occurrence` | min/max matches per sentence (e.g. sentence length) | only with `count: tokens` |
| `repetition` | adjacent duplicated words | no |
| `token_pattern` | spaCy `Matcher` patterns over token attributes | yes |
| `dependency` | spaCy `DependencyMatcher` patterns over syntax trees | yes |
| `consistency` | document-scoped style-variant classification | yes |

`consistency` (`checkers/rules/checks/consistency.py`) is the odd one out: it
doesn't scan for pattern matches to report as individual findings, it classifies
every sentence in the document into one of the rule's named `variants:` (each
either a spaCy `Matcher` pattern, tried in YAML declaration order — which
doubles as priority and tie-break — or the single optional `default: true`
variant, which claims any sentence with no pattern match that still ends in a
`VERB`/`ADJ`/`AUX`) and flags every sentence in a non-majority variant once the
whole document has been classified; a document where only one variant ends up
populated produces no findings. `anchor: end` narrows a pattern variant to
matches ending within 3 tokens of the sentence end (after stripping trailing
punctuation/symbols/particles), to absorb polite endings GiNZA splits into two
tokens (でしょう → でしょ+う). `VariantSpec` (`loader.py`) enforces at load time:
≥2 variants, ≤1 default, and a default variant must not set `pattern`/`anchor`.
`ja/style/desu-masu.yml` (敬体/常体 consistency) is the reference example. The type
now backs five rules across two script families: JA desu-masu plus four
address-register rules — FR tu/vous, ES tú/usted, IT tu/Lei, ZH 你/您.

`existence` tokens and `substitution` keys are wrapped via
`bounded_pattern` (`checkers/rules/text.py`), which is CJK-edge-aware: a side
whose literal edge character is CJK (Han, kana, CJK punctuation, full-width
forms) gets no `\b` — kana/kanji count as `\w`, so a boundary there would never
fire mid-sentence — while Latin-edged sides keep `\b` (patterns for existing
EN/DE rules are byte-for-byte unchanged). Only literal edge characters are
inspected: a key whose edge is a regex metachar (e.g. `(行か|読ま)せる`) keeps
its `\b`; such patterns belong in `raw:`, which is never wrapped. Empty tokens,
`raw` entries, and swap keys are rejected at load time as rule errors (they
would crash `bounded_pattern` at check time).

NLP-backed patterns are compiled against a blank vocab at load time
(`_validate_nlp_pattern`), so a typo in a pattern attribute fails at startup with a rule
error instead of at check time. One blank vocab per language is shared across a load:
`spacy.blank()` costs about 40 ms, and building one per rule made every `create_app()`
take about 1.6 s with the shipped rule set.

`token_pattern`'s `Matcher` is registered with `greedy="LONGEST"`
(`checkers/rules/checks/token_pattern.py`), so a quantified pattern (e.g.
`{POS: NOUN, OP: "{4,}"}` in `rules/en/clarity/noun-string.yml`) yields only the
single longest span per starting point instead of every overlapping sub-match.

`RuleEngine.check()` iterates the language's rules, applies the profile's `RuleConfig`
filter, runs each check with a `CheckContext` (text + optional spaCy doc), and returns
findings sorted by span. `config` defaults to `None`, which is turned into a bare
`RuleConfig()` (`categories_off=[]`, `exceptions=[]`, `packs_on=[]`) — since a pack rule
additionally needs its pack listed in `packs_on` (see below), an empty `packs_on` means
**every pack rule is inactive**: `config=None` means *general rules only*, not "every
rule" (a change from before pack support, when it meant everything).

**`RuleConfig` — profile rule selection.** A profile stores category toggles, pack
opt-ins, and per-rule exceptions; a general rule (`pack` is `None`) is active iff

```python
(category not in categories_off) != (rule_id in exceptions)   # XOR
```

and a pack rule is active iff

```python
(category not in categories_off and pack in packs_on) != (rule_id in exceptions)   # pack gate ANDed in, then XOR
```

Exceptions *invert* their category's (and, for pack rules, pack's) toggle rather than
pinning a state, so a newly added rule file automatically follows its category/pack.
The same predicate is mirrored in the frontend (`isRuleActive`) so the rules page can
display activation without a round-trip.

## The NLP registry

`NlpRegistry` (`app/nlp/registry.py`) lazily loads at most one spaCy pipeline per
language, thread-safely, with `ner` excluded for speed. A model that fails to load is
remembered as failed together with an install hint; callers get `None` and degrade
(rules report `skipped_rules`, terminology falls back to substring matching for CJK).
Japanese uses GiNZA and carries a config patch for a known GiNZA 5.2 / newer-confection
incompatibility (`compound_splitter.split_mode`).

**Long Japanese texts are processed in parts** (`app/nlp/parts.py`). Sudachi, the
tokenizer of the Japanese pipeline, accepts at most 49,149 bytes per call (about 16,000
characters), and the pipeline needs about 50 KB of memory per character. `in_parts` cuts a
text of more than 1,900 characters at a sentence end, else at a line break, else at a comma
or whitespace, else at the limit. The parser sees one part at a time, so a cut inside a
sentence can change its boundaries and the findings of sentence-based rules; this is accepted
for a stretch of 1,900 characters without a sentence end. It runs the tokenizer or the pipeline on each part and
joins the results into one `Doc` with the positions of the whole text; `sub_tokens` is
joined as well where the tokenizer reports it, all other `user_data` is dropped. 1,900 characters stay below Sudachi's
second limit, 65,535 bytes after normalization, for every character. `NlpRegistry.analyze`
and `TextAnalysis.tokens()` use it, and so does the vetting of suggestions through
`analyze`. Code that calls `make_doc` directly must pass a short text, such as a term or an
example sentence. The full analysis takes about 0.2 ms per character on the event loop, so a
text at the limit of 200,000 characters holds it for about 40 s (#240).

## Terminology

Terminology is a **concept store**. A *concept* is one meaning; it has one *language
section* per language it is defined in, and each section holds the *terms* (the wordings)
for that meaning, each with a usage status (`preferred`, `admitted`, `deprecated`,
`forbidden`) and a process status (`candidate`, `active`). Only `active` terms are
enforced (`PROCESS_STATUS_ENFORCED`); a candidate is stored but ignored by every reader
that enforces. A concept is linked to one or more *domains*. The vocabulary and the reasons
for the model are in the spec,
`docs/superpowers/specs/2026-11-22-terminology-t1-concept-model-design.md`.

### The package

`app/services/terminology/` replaces the former single module. Its `__init__.py`
re-exports the public names, so callers import from `app.services.terminology`.

| Module | Owns |
|---|---|
| `model.py` | Pydantic models (`Domain`, `Concept`, `LanguageSection`, `ConceptTerm`), the input models (`SectionInput`, `TermInput`, which carry the version numbers a save read), the models of a merge or move (`TransferBasis`, `TransferOutcome` and the parts of an outcome), the pick-list enums, `Actor`, the exceptions, `section_label` |
| `schema.py` | The DDL, `REQUIRED_SCHEMA` (what `manage_schema=false` verifies), `verify`, and `migrate_domains` (the `domains.owner_id` backfill and its indexes) |
| `rows.py` | SQL on the concept tables: loading concepts, inserting, applying a section input, the link rows, and the version-number updates. It decides nothing; it writes what it is told |
| `changes.py` | `diff` (two states of a concept to a list of log entries), `transfer_entries` (the entries of a move or merge, built from two `diff`s) and `write` (the entries to `terminology_changes`) |
| `transfer.py` | The decision of a move or merge, without SQL: `plan_transfer` (which terms move, which are dropped as duplicates, which sections empty out, which definitions are adopted or dropped) and the comparison of a basis with a concept (`basis_of`, `basis_matches`) |
| `migration.py` | `migrate_legacy_terms`: the old `terms` table to concepts |
| `store.py` | `TerminologyStore`: the transactions, the locks, the rules, the version comparison, the ownership checks, and `_transfer`, the one function behind move, merge and split |

`app/api/terminology.py` and `app/checkers/terminology.py` use the store only through
these names.

### Tables

- `domains(id, name, description, owner_id)` is unchanged.
- `concepts(id, uid, owner_id, revision, created_*, modified_*)`. `uid` is a UUID. A
  concept has **its own `owner_id`**: it takes the owner of the domain it is created in.
- `concept_domains(concept_id, domain_id)`, the many-to-many link. A concept can be in
  several domains and is then one row seen from each.
- `concept_languages(id, concept_id, language, definition, revision, created_*,
  modified_*)`, unique on `(concept_id, language)`. This is the language section.
- `concept_terms(id, uid, section_id, text, usage_status, process_status, status_reason,
  context, source, part_of_speech, case_sensitive, match_inflections, match_compounds,
  match_spellings, revision, created_*, modified_*)`. The three `match_*` columns are
  `INTEGER NOT NULL DEFAULT 0`, listed in `TERM_COLUMNS` of `schema.py`, which both adds them to
  an existing table and is what `manage_schema=false` verifies. They are fields of `TermInput`
  and `ConceptTerm`, and part of `TERM_FIELDS` in `changes.py`, so a change of a switch is logged
  like any other field.
- `terminology_changes`, the change log (below).

Deleting a domain, concept or section cascades to the rows below it. The same DDL text
runs on SQLite and Postgres.

### Ownership of concepts

Visibility and mutability follow the same rule as profiles (see [Ownership](#ownership)):
`owner_id NULL` is global (readable by everyone, writable by admins), otherwise private
to the owner. A concept's owner is fixed when it is created, from its first domain, and
`_check_domains` refuses to put a concept in a domain with a different owner
(`domain_owner_mismatch`). A private concept can therefore never be reached through a
domain of another user, and a global concept never carries private domain links. Reads of
a domain's concepts filter on the concept's `owner_id`, not on the domain's.

### What the store enforces

Every rule is checked inside the transaction that writes, after the locks below.

- A concept has at least one language section with a term (`no_section`) and at least one
  domain (`no_domain`). Saving a section with no terms removes it; removing the last
  section is refused.
- One section per language (`duplicate_language`).
- A term id in a save must belong to that section of that concept (`unknown_term`) and
  appear once (`duplicate_term`). A term without an id is created; a term of the section
  that the save leaves out is deleted.
- Within a section, the text of two terms may not be equal (`duplicate_text`). The
  comparison is exact, so wordings that differ only in case are different terms.
- A section has at most one `active` `preferred` term (`second_preferred`). A candidate
  preferred term does not count.
- A term has at most 200 characters (`MAX_TERM_TEXT`), an example sentence 1,000
  (`MAX_TERM_CONTEXT`), a definition, source or status reason 2,000 each (`MAX_FREE_TEXT`);
  otherwise `text_too_long`. Characters are code points of the text as stored, spaces at the
  ends included. The check covers every text of a saved section, changed or not. A longer
  text from before the limits stays stored and searched until its section is saved: moves,
  merges, deletions, the removal of the language and the term migration do not check it.
  The limits must not go on `TermInput` or `SectionInput`, which the migration also builds:
  a long old row would then stop the server from starting.
- The domains of a save must be visible to the actor (`unknown_domain`) and have the
  concept's owner.
- Writing to a global concept or domain needs an admin (`GlobalReadOnlyError`), including
  a save that would change nothing.

There is **no unique index on a term's text**. Uniqueness is checked on the final state of
a save, after locking. An index is checked row by row while the statements run, so it
would reject a save that swaps the wordings of two terms of a section, which is a legal
end state. The same reason is why a term's text is not unique across concepts at all:
the same wording can mean different things.

A rule error is a `TerminologyRuleError` carrying the rule name. A failed version
comparison is a `TerminologyConflictError`, a subclass.

### Locks and their order

Every transaction that writes first takes the locks, then reads, then writes. A lock is
a value-preserving update (`UPDATE domains SET name = name`, `UPDATE concepts SET uid =
uid`), which takes the row lock on Postgres and starts the write transaction on SQLite.
The order is fixed: the domain rows the call names, in ascending id, then the concept rows
it changes, in ascending id. `delete_domain` locks its domain, reads the linked
concepts, and then locks those.

Two reasons. The version comparison reads the concept and compares numbers in Python; that
is only sound if no other writer can change the concept between the read and the write,
so the concept row is locked before the read (a plain read under Postgres' default
isolation could be out of date by the time it is compared). And one fixed order means two
transactions cannot wait for each other. The domain locks close a second gap: without
them, deleting a domain while a concept is being created in it could leave a concept with
no domain. `test_terminology_concurrency.py` (Postgres only) has five tests. The first
races eight OS processes that save the same section with one number, and exactly one may
succeed; processes, because the GIL serialises the threads of one process against a fast
local database. The other four hold a lock on a raw connection and run the store call in a
thread, which must still be waiting after one second: a save whose number changed while it
waited for the concept lock; creating a concept in a domain that is being deleted; moving a
concept to a domain that is being deleted (`unknown_domain`); and deleting a domain while a
concept is being created in it (no concept may be left without a link). The last two fail
if the domain lock of `save_concept` or of `delete_domain` is removed.

### The three version numbers

Concept, language section and term each carry `revision`, starting at 1. The store
increases a number in the same statement that changes the row (`SET revision = revision
+ 1`), so the number never depends on a value read earlier.

| Level | Increases when |
|---|---|
| Term | one of its own fields changes |
| Language section | its definition changes, or a term in it is added, changed or removed |
| Concept | a domain link changes, or a language section is added or removed |

`modified_at` and `modified_by` change exactly when the number does. A change to a term
therefore shows on the term and its section, not on the concept.

A save carries the id and number of every section it writes or removes, and, if it sends
domain links, the concept's number (`SectionInput.id`/`revision`, and `revision` on
`save_concept`). After locking, `_check_versions` compares them to the loaded state. The
section id is part of the comparison because a language can be removed and added again,
and the new section starts at 1 like the old one; ids are not reused. For a language the
concept does not have yet, the save states neither, and the language must still be
absent. Any failed comparison refuses the whole save and writes nothing
(`TerminologyConflictError`, whose `part` names the language or `links`). Two saves of
different languages made from one read therefore both succeed; two saves of the same
language, or of the links, do not. The term's number is maintained and returned but
nothing compares it yet, since every save writes a whole section.

Deleting a concept, removing it from a domain and deleting a domain are not compared;
they do not write from a possibly stale copy.

### The change log

`terminology_changes` has one row per entry: batch, time, user, origin, action, concept,
term (id, uid, text, language), the concept's labels per language after the change, a JSON
list of `{field, old, new}`, and the comment. Entries are only inserted; no statement in
the package updates or deletes one, and a test scans the package for that. Rows hold
copies of the concept uid and term text rather than references, so the history survives
deleting the concept.

A write method loads the concept before and after its changes and gives both to
`changes.diff`; a method never describes its own change. The diff produces:

- the same state, no entries (a no-op save writes no log row);
- one `edited` entry for the concept when definitions change (one change per language);
- one `added_to_domain` or `removed_from_domain` entry per link, because an entry has one
  action;
- per term: `created` (every field new), `deleted` (every field old), or `edited` with
  only the fields that changed, as one entry for all of them;
- for a whole concept created or deleted, one entry for the concept (all definitions and
  domains) and one per term. A new section with an empty definition adds no concept
  entry, only the term entries, because a definition is compared as text and an absent
  section counts as empty.

A move or merge is logged by `changes.transfer_entries`, not by `_record` (see
[Moving a term and merging concepts](#moving-a-term-and-merging-concepts)). It adds two
actions, `moved` and `merged`.

All entries of one call share a batch id and time. `delete_domain` writes one batch for
all the concepts it deletes or unlinks. `Actor` carries the user, admin flag and origin
(`manual`, `extraction`, `import`, `migration`, `seed`); `Actor.system(origin)` has no user.
Domain create and update are not logged.

### Moving a term and merging concepts

Three operations share one function, `_transfer` in `store.py`, so that the rules exist
once: moving a term to another concept, merging a concept into another, and splitting a
term off into a new concept (a move whose target is `null`). A merge is a move of every
term of the source, and the source is then deleted. `transfer.py` decides what happens
(`plan_transfer`); `_apply_transfer` writes it; `changes.transfer_entries` logs it. The
terms keep their ids, uids and history: a move changes `section_id` (and, for a demotion,
`usage_status`), it does not delete and create.

The rules of the plan:

- A term whose wording equals one in the target's section of the same language (exact
  comparison, so a wording that differs only in case is kept) is refused in a move
  (`duplicate_text`) and dropped in a merge, which reports it as `dropped_terms`.
- A moved `preferred` active term lands as `admitted` if the target section already has an
  active preferred term (`usage_before` and `usage_after` in `moved`).
- A language the term moves into without a section there gets a new section. A source
  section that empties out hands its definition over if the target has no section for that
  language or its definition is blank; if the target has its own, the source's is dropped
  and reported (`dropped_definitions`). A section that does not empty out keeps its
  definition. A source section that empties out is removed
  (`removed_languages`); if that was the last one the source concept is deleted
  (`source` is `null` in the answer).
- Source and target must have the same owner (`owner_mismatch`) and differ
  (`same_concept`), and both must be writable for the actor (`GlobalReadOnlyError`).
- The domains are not merged. A merge reports the source's domains the target is not in
  (`dropped_domains`: the moved terms no longer apply there) and the target's domains the
  source was not in (`added_domains`: they now apply there). A new concept gets the source's
  domain links and an empty report.

**The order inside `_transfer`.** Reads, locks, checks, writes, in this order:

1. Read without a lock the one fact needed to lock: the concept of the term, or for a
   split the source's domain ids.
2. Lock with `_lock`: for a split the source's domains (so that a domain cannot be deleted
   meanwhile), then the concept rows of source and target, in ascending id. Two merges of
   the same pair in opposite directions therefore take the same order and cannot deadlock.
3. Load both concepts again. A concept that is gone or invisible answers `None` (404).
   A term that is no longer in the source, or a split whose source now has other domains
   than step 1 read, is `outdated` even for a preview.
4. `_check_transfer`: writable, `same_concept`, `owner_mismatch`, then the basis (below).
5. `plan_transfer`, which can raise `duplicate_text`.
6. Write, in this order: create the target sections that are missing and, for a split, the
   new concept with its links; re-point each moved term to its new section; update the
   definitions of target sections that received something; delete the dropped duplicates;
   then delete the emptied source sections, or the whole source concept. **The order is
   what keeps the terms.** `concept_terms` cascades from its section and the section from
   its concept (`ON DELETE CASCADE`), so a term still pointing at an old section when that
   section or the concept is deleted would be deleted with it. Every moved term has left
   before anything is removed. Version numbers rise as for a save: the term, the sections
   written, the concept when a section was added or removed. A new concept starts at 1.
7. Load source and target again, build the log entries and the answer.

**The basis.** A real run must carry the `basis` its preview returned: for source and
target the concept id and version number and the id and version number of every section.
`basis_matches` compares them with the locked state, and any difference, a changed section
set included, refuses the run with `TransferOutdatedError`, a 409 with `code: "outdated"`,
`message` and `concept_id`, the concept that changed (the source is checked first). For a
split the basis has no target, and a run that sends one (or a target concept without one)
is outdated as well. The comparison is on the whole concept, not on the term, because the
preview shows the result of the whole state: a definition adopted or dropped depends on
sections the writer did not touch. A preview needs no basis and is not compared.

**A preview is the same run, rolled back.** `_transferring` runs `_transfer` in the
transaction of the call and, when `preview` is set, raises a private `_Rollback` carrying
the answer, which the context manager turns into a rollback. There is no second
implementation of the rules to drift from the first: the preview raises every refusal a run
would. What may differ between a preview and its run: timestamps, and anything the database
generates, which on Postgres means the ids of new sections and of a new concept (rolled-back
sequence values are not reused) and a new concept's `uid`. Version numbers, term ids, the
moved terms, notices and the basis agree. A preview takes the same locks as a run, so it
waits for concurrent writers of the same concepts and holds them while it computes. On
SQLite the lock statement is the first write, which opens the single write transaction, so a
preview waits behind every writer and blocks them for its duration.

**The log.** One batch for the call, entries in this order: the target's own changes, then
the `moved` entries, then what happened to the source. A moved term never gets a `created`
or `deleted` entry. `transfer_entries` takes the two `diff`s (source and target, before and
after), removes the entries about moved terms, and adds one `moved` entry per term, written
for the target, with the change `concept` (old: the source's uid, new: the target's uid) and
`usage_status` when it was demoted.

| Operation | Entries |
|---|---|
| Move to an existing concept | the target's `edited` entry if a definition was adopted; `moved` per term; for the source an `edited` entry if a definition left with its section, and a `deleted` entry for the source concept if it is gone |
| Merge | as a move; the source's concept entry is `merged` instead of `deleted` and starts its changes with `merged_into` (the target's uid); dropped duplicates are `deleted` term entries of the source |
| Split | one `created` entry for the new concept (its definitions and domains), `moved` per term, then the source as in a move |

**The endpoints** are in [Endpoints](#endpoints). The gate `custom_domains` applies only to
a move with `target_id: null`, because that is the one that creates a concept; it is
checked for a preview too, so the dialog learns of a missing feature before the writer
confirms.

### Migration of the old terms

`TerminologyStore.__init__`, when it manages the schema, runs `executescript(SCHEMA)`,
`migrate_domains`, an explicit `commit()`, and then `migrate_legacy_terms`. The commit
is deliberate. `migrate_domains` may add `domains.owner_id` and backfill it. If the term
migration then failed and rolled everything back, SQLite would undo the backfill but keep
the added column (the `ALTER` is not rolled back with the data), so the next start would
see the column, skip the backfill and leave every domain global; on Postgres the new
tables would be rolled back. With the commit, only the term migration is all-or-nothing.

`migrate_legacy_terms` runs only if the table `terms` exists. For each row, in id order, it
creates one concept (with the owner of the row's domain) linked to that domain, one
language section, one `preferred` `active` term, and one `forbidden` `active` term per
distinct, non-blank variant, all with the row's `case_sensitive`. Dates and users stay
null and every number is 1. It writes one `carried_over` batch per concept (origin
`migration`). Special cases:

- **The section keeps the old term id**, so that ids that already circulate (a section id
  in a bookmark or in an open browser tab) stay valid across the upgrade. The id allocator of `concept_languages` is then moved
  past every id the old table ever gave out (its largest id and its allocator's high-water
  mark), so a later section cannot take the id of a skipped or earlier deleted old row: on
  Postgres with `ALTER ... RESTART`, which rolls back with the transaction, unlike
  `setval`; on SQLite through `sqlite_sequence`. `import-to-postgres` carries the SQLite
  high-water marks over in the same way, for every table.
- A variant equal to the preferred wording is skipped with a warning; one that differs only
  in case is kept.
- A row with a blank preferred wording becomes a section with its forbidden terms and no
  preferred term; with no usable wording at all it is skipped with a warning. A row whose
  domain no longer exists is not migrated (it was never visible); the count is logged.
- A row that cannot be converted (an unknown language, or `forbidden_variants` that is not
  a list of strings) **stops startup** with a `RuntimeError` naming the row id and domain.
  It is not skipped, since skipping would silently lose terminology.
- If `terms` and `terms_legacy` both exist, startup stops instead of choosing.

The last statement is `ALTER TABLE terms RENAME TO terms_legacy`. It comes last because on
SQLite a DDL statement issued before the first insert would run outside the transaction
and survive a failure. On Postgres the migration first takes `LOCK TABLE terms IN ACCESS
EXCLUSIVE MODE`, before it reads a row: a write by a previous release still running during
`init-db` would otherwise commit between the read and the rename and stay in `terms_legacy`
only; with the lock it waits and then fails on the renamed table. SQLite has a single
writer and needs no lock. The previous release must be stopped before `init-db` runs
anyway, since it reads `terms`; see the upgrade note in
[fly-deployment.md](fly-deployment.md#3-updating). A second start finds no `terms` table
and does nothing.

Right after the migration, in the same managed-schema path, `migration.drop_legacy_terms`
drops `terms_legacy` if it exists (checked with `table_columns`). It drops the table the
migration of this start renamed and the one an earlier release left behind. The original
rows are gone afterwards; their content lives in the concept tables. With
`manage_schema=False`, `schema.verify` only checks: it fails, pointing to `init-db`, if a
table is missing or the old `terms` table is still there. It neither requires nor rejects
`terms_legacy`, so a deployment that has not yet run `init-db` keeps starting. The import
tool (`app/manage_import.py`) opens its source through the stores, so the source is
migrated first and loses `terms_legacy` too; its table list names the concept tables
parents first and never contained `terms_legacy`.

### Endpoints

`app/api/terminology.py` has the domain endpoints (`GET`/`POST /api/domains`,
`PUT`/`DELETE /api/domains/{id}`), nine concept endpoints and the term check
(`POST /api/terminology/term-check`, described under [The term check](#the-term-check)). Each concept endpoint is a thin
call to one store method; the rules, the version comparison and the ownership checks stay in
the store. The former term endpoints (`/api/domains/{id}/terms`, `/api/terms/{id}`) and the
layer that translated them into concepts are gone, with `get_concept_by_section` and
`section_ids_by_preferred` on the store.

| Endpoint | Store call | Body and answer |
|---|---|---|
| `GET /api/domains/{id}/concepts` | `list_concepts` | The domain's concepts; 404 for an unknown or invisible domain |
| `POST /api/domains/{id}/concepts` | `create_concept` | `{sections, comment?}`; 201 with the concept |
| `GET /api/concepts/{id}` | `get_concept` | The concept |
| `PUT /api/concepts/{id}` | `save_concept` | `{sections?, domain_ids?, revision?, comment?}`; the concept |
| `PUT /api/concepts/{id}/languages/{language}` | `save_section` | `{id?, revision?, definition?, terms, comment?}`; the language is the path's; the concept |
| `DELETE /api/concepts/{id}` | `delete_concept` | 204 |
| `DELETE /api/domains/{id}/concepts/{concept_id}` | `remove_concept_from_domain` | 204 |
| `POST /api/concepts/{id}/merge` | `merge_concept` | `{target_id, preview?, basis?, comment?}`; the `TransferOutcome` |
| `POST /api/terms/{id}/move` | `move_term` | `{target_id, preview?, basis?, comment?}` with `target_id: null` for a new concept; the `TransferOutcome` |

Sections and terms in the bodies are the store's `SectionInput` and `TermInput`, with the
version numbers the writer read. `domain_ids` without `revision` is a 422. Every answer that
returns a concept is the store's `Concept` as it serialises, with the numbers of all three
levels, `domain_ids` and `is_global`, and no `owner_id`.

A merge or move answers a `TransferOutcome`, 200 for a preview and for a run alike:
`target` and `source` (the concepts after the operation; `source` is `null` if it was
deleted), `moved` (id, text, language, `usage_before`, `usage_after`), `dropped_terms`,
`dropped_definitions`, `removed_languages`, `dropped_domains`, `added_domains` (id and name)
and `basis`. `preview: true` computes and rolls back. Without `preview` the body must carry
`basis`, the one a preview answered, otherwise it is a 422. 404 for an unknown or invisible
term or concept. A move answers "Term or target concept not found" for either, so the
answer does not reveal which of the two is missing; a merge answers "Concept not found". 403 for a global concept without
admin, and for a split without `custom_domains`. 409 `detail` carries the rule codes
`same_concept`, `owner_mismatch`, `duplicate_text` (a move only) and `outdated`, which adds
`concept_id`.

Errors: 404 when the store returns `None` or `False`, which is also what it does for a
concept the user cannot see. 403 for a write to a global concept by a non-admin
(`GlobalReadOnlyError`), and, on `POST` only, for a user without the `custom_domains`
feature (and for a move to a new concept); saving, deleting and merging need no feature. Any `TerminologyRuleError` is a **409 whose
`detail` is an object**: `code` is the rule name (`conflict`, `duplicate_text`,
`second_preferred`, `text_too_long`, `no_section`, `no_domain`, `unknown_domain`, `domain_owner_mismatch`,
`duplicate_language`, `unknown_term`, `duplicate_term`, and for a merge or move `same_concept`, `owner_mismatch`, `outdated`) and `message` is the store's text. An
out-of-date save (`code: "conflict"`, a `TerminologyConflictError`) adds `part`, the language
code or `links`, so the screen can say which part changed. A `comment` over 2,000 characters
(`MAX_FREE_TEXT`) is a 422 on every endpoint that takes one, because the change log stores it
once per entry. The domain endpoints keep their
text `detail`. `test_concept_api.py` covers each endpoint, the 409 codes and parts, the 403
cases, ownership (another user gets 404) and that the term endpoints answer 404.

Deleting a domain also prunes it from every profile (`ProfileStore.remove_domain_everywhere`,
deliberately unscoped by owner; see [Ownership](#ownership)).

### Domain ownership

`domains.owner_id` is nullable, exactly like `profiles.owner_id`: `NULL` is a **global**
domain: the seeded "Product docs" example, and any domain an admin creates with
`shared: true` in the body of `POST /api/domains` (403 for anyone else). Without it the
endpoint writes `owner_id=user.id`, for an admin too; a caller's `users.id` is a private
one. A shared domain exists so that global concepts can be linked to a second domain: a
concept is only linked to domains of its own owner. An existing domain cannot change
between shared and private.
**One-shot backfill** (`schema.migrate_domains`): when `owner_id` is first added to an
existing database, the single row matching the seed domain's name (`SEED_DOMAIN_NAME`,
"Product docs", asserted equal to `seed.DOMAIN_NAME` by a test, since `seed.py` imports the
store and the two constants cannot share an import without a cycle) keeps `owner_id NULL`;
every other row becomes `owner_id = 1`. Unlike `profiles` and `folders`, `domains` never had
a `UNIQUE` constraint, so there is no table rebuild, only the two partial unique indexes
(`idx_domains_owner_name`, `idx_domains_global_name`, same `WHERE owner_id IS [NOT] NULL`
shape as profiles), each behind a duplicate pre-scan that skips the index with a warning.
Because `domains` never enforced uniqueness before M3, this is the table most likely, on a
real legacy database, to have an index skipped; a live-database rehearsal found neither
partition needed a skip on this repository's data, but the code path exists for that shape
of data, unlike `folders`, whose old `UNIQUE(name)` made a legacy case-*sensitive* skip the
more likely finding.

### The checker

`TerminologyChecker.check_domains(text, language, domain_ids, owner_id=…)` returns one list
of findings per domain; `check(text, language, domain_id, …)` is the same for one domain.
Each domain is read with `store.list_sections(domain_id, owner_id=…, language=…)`, so
visibility goes through the same store check as every other read; an invisible domain gives
no findings and its terms protect nothing. The store
filters by language in SQL (`load_domain_sections` selects only the sections of that
language, and only their terms), so a document in one language does not load the other
languages of its concepts. The checker then keeps the enforced terms of each section;
candidates are not matched, not checked for casing and never offered as a replacement.

| Matched term (enforced) | Finding |
|---|---|
| `forbidden` | error |
| `deprecated` | warning |
| `preferred`, `admitted` | none, except a casing finding (below) and, for a preferred Japanese term with `match_spellings`, one for another spelling ([Spelling pass for Japanese](#inflected-forms-and-compounds)); they protect their text (below) |

**Order of a check.**

1. Load the sections of every domain.
2. Find the hits of every domain: exact and casing, base form, compound, other spelling. A
   hit is a term and a character range.
3. Drop the hits that touch an address, and those that an approved term of any of the
   domains covers.
4. Per domain, fit the suggestions to the surrounding text, dropping the hits that are an
   approved term written in capitals; then take back grown spans and resolve the overlaps.
5. Across the domains, take back grown spans once more (below); `create_check` then drops
   duplicates.

A hit that is dropped in step 3 or 4 therefore displaces no other finding. Both steps judge
the range of the hit itself, not a range that has grown by an article or a particle.

**Replacements** of a section are the texts of its enforced preferred terms; if there is
none, the texts of its enforced admitted terms; otherwise none. Each list is sorted by
`(text.casefold(), text)`. A deprecated or forbidden term is never a replacement. The
replacements are the `suggestions` of the finding, fitted to the surrounding text (below). A
section with forbidden or deprecated terms but no preferred term is therefore reported, with
the admitted terms as replacements or, without any, with none.

The **message** of a status finding is built from these parts, joined by single spaces:

1. With replacements, `Use 'A' instead of 'M'.`, or with several `Use 'A' or 'B' instead of
   'M'.`; without, `'M' is forbidden.` or `'M' is deprecated.` `M` is the matched text as it
   stands in the document.
2. The matched term's status reason, unchanged, if it is not empty.
3. The section's definition, unchanged, if it is not empty.

The **rule id is `terminology.<uid of the matched term>`**, where it was
`terminology.<numeric term id>`. A UUID cannot collide with an old numeric id, which a
new term's id could. Findings already saved on a document keep their old ids (they are
not rewritten), so the first check of a document after the migration does not carry over
the selection and cached suggestion of its terminology findings, once.

`Finding.term` (`MatchedTerm`) names the same term for display: uid, text and usage status
as they were at the check, and the id of the domain whose check produced the finding. For a
term in several checked domains that is the first one in the request. `check_domains` sets it
last, after `taken_back_across`, which can put another object in a finding's place.

Matching:

- **Status findings** no longer use a regular expression per term. Every language matches
  terms with spaCy's `PhraseMatcher` over words (`token_matching.py`), falling back for
  ja/zh to plain substring search when no tokenizer is available. For the western languages
  the **word split** (`plain_words`, `\w+|[^\w\s]`) is one pass over the raw text:
  whitespace is skipped, a run of word characters is one word, every other character is a
  word of its own, and each word keeps its character range. It needs neither tokenizer nor
  model, and a term that begins or ends with a symbol ("C++", "z.B.", ".NET") is found.
  Terms are split the same way. The words go into a `Doc` with a vocabulary of its own
  (`LOWER` is `ignore_case`, which gives one spelling to every group of characters that
  `re.IGNORECASE` treats as equal, so that nothing the regex path found is lost: a dotless
  i, a long s, a final sigma; `str.lower` differs there, and a vocabulary created without a
  rule makes every word compare equal; Japanese and Chinese keep `str.lower`), built per
  check and dropped with the document. The terms of a domain and language go into **three
  groups**, each with its own matcher: 0 reported (forbidden, deprecated) and
  case-sensitive, compared by `ORTH`; 1 reported and not case-sensitive, compared by
  `LOWER`; 2 approved (every enforced preferred and admitted term), compared by `LOWER`. The
  hits of group 2 are the places where an approved term is written; those of case-sensitive
  terms are also checked for casing. Which terms take part is decided by `_entry`; a section
  with approved terms only takes part. The **whitespace rule** (`PlainMatchers.hits`) keeps
  a hit if between two neighbouring words the text has whitespace exactly where the term has
  it, so "in Betrieb" matches across a double space or a line break and "z.B." does not match
  "z. B.". The **same-term overlap** (`without_overlaps`) keeps, of overlapping hits of one
  term, the one that starts first. It applies to casing hits at once and to status hits only
  after the protected ones and approved terms in capitals are dropped; an approved term
  protects everywhere it is written.
  For a term of more than ten words overlapping hits are never collected, which keeps time
  and memory linear.
  Status findings of groups 0 and 1 are merged into the order "entry by entry, term by term,
  then start", as before. **Japanese and Chinese** use the same groups and matchers, with
  the token texts of `make_doc(term.text)` as the term's words and `analysis.tokens()` as
  the haystack. Neither the whitespace rule nor the same-term overlap applies to them, so
  they report overlapping hits of the same term as before. Two findings of different terms
  on the same span now come out in the order of the terms. Without a tokenizer, approved
  terms are searched as substrings, ignoring case. A substring search lowercases with
  `_lower`, which keeps every position ("İ" would otherwise become two characters).
- **Casing findings**: for each case-sensitive enforced preferred or admitted term (group 2),
  an occurrence in another casing (found by matching without regard to case, on the same
  paths as status findings) is an error, except an initial capital at a conventional
  sentence start (text start, after `.!?…` + closing quotes, after a newline with optional
  markdown structure characters). The message is `Use 'T' instead of 'M'.` followed by the
  definition, with the term's own text as the only suggestion, also for an admitted term. It
  carries no status reason, because the reason explains a status, not a spelling. Four
  limits keep it from reporting correct text:
  - An occurrence whose text equals an enforced preferred or admitted term of the same
    section is not a finding. The store allows two terms that differ only in case, so a
    correctly written admitted variant is not reported as wrong casing of the preferred term.
  - An occurrence that any case-sensitive approved term of the section accepts, the
    sentence-start exception included, is not a finding.
  - Otherwise there is one finding per section and span, for the first case-sensitive term in
    the order preferred terms, then admitted terms, each sorted by `(text.casefold(), text)`.
  - In the western languages, an approved term written in capitals is not a finding (see
    "Suggestions fit their surroundings").
- **Overlaps within one domain**: every status finding has the rank of its pass: exact 0,
  base form 1, another spelling of a Japanese term 2, compound 3 (see [Inflected forms and compounds](#inflected-forms-and-compounds)).
  `_resolve_overlaps` applies, in this order: a finding is dropped when it overlaps a finding
  of the same term (same rule id) from a pass of lower rank; a warning that overlaps an error
  is dropped; of two overlapping findings of the same severity the one with the higher rank is
  dropped, counting only the findings that survived the two steps before; two of the same
  rank and severity are both kept. A casing finding that overlaps any kept status finding is
  dropped, also when that status finding is a warning; the findings for other spellings of a
  preferred term are treated like casing findings there. Each test merges the intervals of the
  findings it compares against and looks each finding up by bisection, so it is linear in
  the number of findings (sorting aside).

**Order.** Sections with an enforced preferred term come first, sorted by the text of their
first replacement, compared in Python; the other sections follow in store order. The
findings are then sorted by span with a stable sort, so two findings on the same span keep
the order of their sections. The token path for Japanese and Chinese is the exception: it
collects case-sensitive terms before the others, so two status findings on the same span
can follow that grouping instead. On SQLite this is the finding order of the old checker; on
Postgres the old checker's order followed the database collation, so the two can differ,
but only in the order of two findings on the same span.

**Approved terms protect their text.** An approved term is an enforced preferred or admitted
term in the language of the check, in any of the domains, the concept of the hit included. A
hit is dropped when it lies inside an occurrence of an approved term that is longer than the
hit (`_drop_protected`, `_cover_test`); a partial overlap protects nothing, and a term of
equal length neither, so a wording that one concept prefers and another forbids is still
reported. A compound hit covers the whole word although the forbidden term is only a part of
it, so there an occurrence of equal length protects too ("Vertragspartner" approved against
"Vertrag"). Case is ignored in the search for an occurrence: in "at&t" the "&" is not
reported, and "at&t" gets the casing finding for "AT&T".

A casing hit, and an exact or base-form hit of a case-sensitive term, is about spelling (a
compound hit never is). An occurrence covers such a hit only if (`_protector`, in this
order) the approved term is case-sensitive and the occurrence is a written one, so that
its own casing check judges the text; or the approved term's text contains the matched
text in this very case ("Office" in "Microsoft Office"); or the approved term does not
have the word only in another case: neither the matched text of the hit nor the stored
text of its term may be in the approved term only when case is ignored. For that last test
the matched text of a term stored in lower case loses its capital at a sentence start
(`_spelling`), so "User accounts are new." is not reported against "user" when "user
account" is approved. On the other hand, "e-mail" is still reported in "e-mail-Adresse"
when "E-Mail-Adresse" is approved without case sensitivity. One covering occurrence that
qualifies is enough.

An approved term also protects where it stands in an inflected form ("user accounts" for
"user account"). This needs a model, applies to the languages of the base-form pass and does
not depend on `match_inflections`. Only the approved terms that matter for the hits left
over are analysed (`_needles`, `_containing`): those that contain the stored or the matched
text of such a hit and are longer, as a run of whole words; for a compound hit as a part of
a word, with the stems of the compound pass; for Japanese anywhere in the approved term. For
a hit in another spelling the dictionary form of that spelling counts too (`_DomainHits.lemmas`),
because the stored text does not occur in the approved term: 会議を行なう protects 会議を行なった
against a hit of 行う. The
selection is a text search over the joined, case-folded term texts. Without a selected term
no analysis is requested. Otherwise `_base_form_hits` looks for the selected terms, and an
occurrence counts under the part-of-speech and dictionary guards of the base-form pass,
without its test for case.

**Addresses.** `address_spans` (`addresses.py`) returns the ranges of the addresses in a
text, merged where they overlap. It uses no model, runs once per request and takes time
linear in the length of the text. A hit that starts or ends inside an address is dropped; a
hit that covers the whole address is kept, so a domain can forbid an address itself.

| Kind | Recognised by |
|---|---|
| URL | a scheme followed by `://` |
| Web address without scheme | `www.` at the start of a word, followed by a letter or digit |
| Host with path | a lower-case host name with a dot and a last part of two or more letters, directly followed by `/` |
| Email address | a local part of letters, digits and `.%+'&*_-`, then `@` and a host name with a dot |
| Markdown link target | the target in `[text](target)`, if the link is complete on its line, and in `[name]: target` at the start of a line, also as `<target>`; a definition only with nothing but a title after its target and a name that does not start with `^` |

A bare host name ("web.de") is not an address, and the text and title of a link are checked.
A URL, web address or host with path ends at whitespace, at `<`, `>`, `"`, `` ` ``, `|` or a
typographic quotation mark, at a Japanese or Chinese character, and at a closing bracket
without its opening bracket; trailing `.,;:!?…'*_~` are cut off.

**Suggestions fit their surroundings** (`_fitted`, `surroundings.py`). This applies to
status and casing findings in every language but Japanese and Chinese. The message keeps
naming the terms as stored, and suggestions that become equal are shown once.

- A hit is **in capitals** when its text has a letter with case and no lower-case letter
  ("ß" does not count), or no letter at all, and its neighbours are in capitals too. A
  neighbour is a word of at least two letters on the same line, outside any address, without
  a fixed spelling. For a hit with letters whose term is not stored in capitals, the nearest
  word on each side decides, and a hit without any neighbour counts as capitals. Otherwise
  (an abbreviation such as "PC", or a symbol) the nearest two words on each side decide, and
  without a neighbour it does not count.
- For a hit in capitals the suggestions are put in capitals, unless one of its words has a
  fixed spelling: a capital after the first letter and also a lower-case letter ("iPhone",
  "GitHub"). Such a suggestion stays as it is as a whole.
- A hit in capitals whose text, or whose reported term put in capitals, equals an approved
  term of the same section, that term put in capitals by the same rule, is dropped ("ß", "ẞ"
  and "SS" count as equal): "DIE STRASSE IST
  LANG." is not reported against "Straße".
- A suggestion gets a space on a side where it has a word character at that end, the text
  beside the replaced range has one too, and the replaced text has none at that end
  ("Müller&Söhne" gives " und "). A word character is a letter, a digit or a combining mark,
  not "_".

**Several domains.** `app/api/checks.py` calls `check_domains` once for all of the domains
and passes the findings of each through `drop_duplicates`, which drops a later domain's
finding that overlaps an earlier domain's finding, whatever their severities. A concept
shared by two domains is therefore reported once. Since warnings exist, an error of a later
domain can be hidden by an overlapping warning of an earlier one. This is left as it is and
belongs to issue #211.

**Whitespace in messages and comparisons.** A matched text of a western exact or casing
finding can contain a line break or a no-break space where the term has a space. The span
and the finding's `text` stay literal. Where the matched text is quoted in a message,
compared with a term text in `_casing_ok` or looked up among the entry's accepted wordings,
every run of whitespace counts as one space (`_one_space`), and a term text is stripped as
well (whitespace at its start or end is ignored in matching, too). Base-form, compound,
Japanese and Chinese findings are built as before.

**Matcher cache** (`MATCHERS`, `MatcherCache` in `token_matching.py`). Preparing and
registering 10,000 terms takes about 70 to 80 ms, so the matchers are kept between checks.
The key is `(language, source, texts)`: `source` is `"plain"` for the western languages and
the tokenizer's model name for ja/zh (followed by `compounds` for the matcher of the compound
pass, and by `spellings` or `spelling units` for the two indexes of the spelling pass), and `texts` is one tuple of term texts per group in
registration order. The group is part of the key, because a case-sensitive term that changes
from forbidden to preferred keeps its text and flag but moves to another group. The key is
computed from the terms the checker has loaded anyway (about 1.5 ms for 10,000 terms), so a
changed term gives another key and the store has no hook to invalidate anything; two domains
with the same terms share an entry. The cache is bounded by the number of terms over all
entries (50,000, approved terms included), not by the number of entries: the matchers for
10,000 two-word terms hold about 22 to 33 MB (22 to 29 MB measured as growth of resident
memory on the finished code, 33 MB in the plan review), and every edit of a large domain
leaves its old entry behind. The least recently used entries are dropped first and the
newest entry stays whatever its size. The cache is guarded by a lock,
`PhraseMatcher.__call__` only reads the matcher, and each check builds its own vocabulary
for the text, so two checks may share an entry. The term check (`_exact_hits`) builds a
matcher for its one draft term and does not use the cache.

**Known limits.**
- The exact pass and the base-form pass see hyphenated words differently where the tokenizer
  keeps such a word whole (always in German and Spanish, for some words in French and
  Italian): "Mail" is found in "E-Mail", the inflected "Mails" in "E-Mails" is not. The same
  holds across a line break: "user" / "account" is found in its exact form, the inflected
  "user" / "accounts" is not. Issue #237.
- The English article rule does not look across a line break: for "a" / "file" the finding
  covers "file" only. A suggestion that replaces a hit across a line break removes the line
  break.
- A typographic apostrophe is another character than the typewriter apostrophe: "don't" is not
  found in "don’t".
- A term that ends in a symbol has no boundary on that side: "C++" is also found in "C+++".
- An inflected approved term does not protect across a line break (#237) or in a language
  without an installed model, nor when it contains the reported term in a third form, other
  than the stored and the matched one.
- A short forbidden term that occurs in very many approved terms ("of") makes all of them
  relevant; each costs about 1 ms of analysis once per process.
- Host names in capitals with a path ("GitHub.com/login"), names of link definitions
  (`[text][login]`) and a Japanese or Chinese part of a URL are not recognised as addresses.
  Neither is a link target with more than eight nested brackets.
- A lower-case file or package name followed by a slash ("node.js/login") is taken for a
  host with path.
- A replaced symbol in a hyphenated word gets spaces: "F&E-Abteilung" becomes "F und
  E-Abteilung".
- A line that mixes capitals and normal text next to the hit counts as normal: "HINWEIS ZUM
  LOGIN: Bitte warten" suggests "Anmeldung".
- The first check of a domain state builds its matchers on the server's event loop (the
  first check of 10,000 forbidden terms takes about 130 to 150 ms against about 53 ms for a
  following one, so it adds about 80 to 100 ms), during which no other request is served.
  The old path held the loop for about 0.46 s on every check of such a domain. Moving the
  check off the loop is issue #240.
- `ignore_case` reads the regex engine's own table of equal characters from two private
  modules of Python (`_sre`, `re._casefix`). A test compares it with `re.IGNORECASE` for
  every character, so a Python release that changes them fails the suite.

**Golden data.** `backend/tests/data/terminology_t2_0/` holds a test termbase (115 concepts,
seven languages) and 344 cases in fifteen documents, six of them for protected spans and
fitted suggestions. `test_terminology_golden.py` checks each document against
`findings-expected.json` and the hits stated in `cases.json`, checks, for the seven
documents on the exact domain, that every finding names the term whose text it matched, and
runs the five documents that need no model in an app without models. It also checks the
`protection` documents with their domains in either order, and that applying a suggestion of
a fitted or protected case leaves nothing reported at that place. The old pattern (`\b` +
escaped term + `\b`) stays in the tests as a reference. The files are not edited by hand:
after a decision that changes the expected findings, run from `backend/`
`FW_UPDATE_TERMINOLOGY_GOLDEN=1 uv run pytest tests/test_terminology_golden.py::test_regenerate_expected`
(its `README.md` has the format). Design:
`docs/superpowers/specs/2026-11-29-terminology-t2-0-exact-matching-design.md`, and for
protected spans and fitted suggestions
`docs/superpowers/specs/2026-12-22-terminology-t2-0b-protected-spans-design.md`.

### Inflected forms and compounds

Two per-term switches, `match_inflections` and `match_compounds` (both default off), add
passes to the checker. A third, `match_spellings`, adds one for Japanese (below). A term with
none of them gives exactly the findings, messages and order of the exact and casing passes
above; `test_terminology_baseline.py` pins this. The
design is `docs/superpowers/specs/2026-11-28-terminology-t2-morphology-design.md`.

**Saving the switches.** `apply_sections` keeps the stored value of a switch that the request
did not set (`model_fields_set`) on an existing term, so a client that does not know the switches
cannot switch them off; an explicit false switches off and is logged, and a new term gets false.
Other term fields are replaced as before.

**The passes and their order.** For one domain and language, the checker runs the exact pass
and the casing pass (as above), then the base-form pass, then the compound pass, and for
Japanese the spelling pass last, because it leaves out what the others have found. After the
hits of all domains are protected and fitted (above), it gives the findings of the
passes of a domain, with their pass rank, to `_resolve_overlaps`. A term takes part in a
pass when it is enforced, its usage status is `forbidden` or `deprecated` (for the spelling
pass also `preferred`), and the switch of
the pass is on. `_entry` sorts a section's terms into the lists `reported`, `approved`,
`inflected`, `compounded` and `spelled`; it runs for every section, once per domain and check. A pass
without a qualifying term does nothing. The base-form pass runs for `en`, `de`, `fr`, `es`,
`it` and `ja`; the compound pass for `de`, `ja` and `zh` (`COMPOUND_LANGUAGES`), and only for
a term whose text has no whitespace and no hyphen. A missing pipeline or dictionary skips the pass silently and adds
nothing to `skipped_rules`; the editor says so through the term check.

**One analysis per request.** `TextAnalysis` (`app/nlp/analysis.py`) holds the outputs for
one text and language: `tokens()` (tokenizer only), `analysed()` (the full pipeline, built
on the first call and never twice, also when the answer is `None`) and `analysed_if_ready()`
(what exists, never builds). `create_check` makes one and hands it to the rules checker and
to `check_domains`. The rules checker asks for the full analysis for every language, as
before. The terminology checker asks for it, for the western languages, in the base-form
pass when a section of the selected domains has a term in `inflected`, and in the protection
step when an approved term is relevant for a hit. For Japanese both use `tokens()`, whose
tokenizer already reports base forms; for Chinese neither exists. The compound pass never
asks: for German it uses the analysis only if one exists, for Japanese and Chinese it uses
`tokens()`, as the spelling pass does. A check without switched-on terms and without
a relevant approved term therefore requests no analysis and runs no extra pass; tests assert
this (`test_no_analysis_without_qualifying_term`, `test_japanese_requests_no_analysis`,
`test_compound_pass_requests_no_analysis` and `test_terminology_alone_requests_no_analysis`
in `test_check_api.py`, and `test_irrelevant_approved_terms_are_not_analysed` in
`test_terminology_protection.py`).

**Base-form pass** (`_check_base_forms`, `_base_form_hits`, `term_forms.py`).
- The pipeline's base form of a token is its `lemma_`, or its text when the lemma is empty or
  the token has no letter and no digit (the German pipeline gives every punctuation token the
  lemma `--`), always compared after `str.casefold()` on both sides. Matching never uses the
  matcher's `LOWER` attribute, which keeps "ß".
- **The spelling dictionary is a second source of base forms** (`base_forms` in
  `term_forms.py`). For English, German, French, Spanish and Italian, when the Hunspell
  dictionary of the language is installed (`stem_dictionary`; never for Japanese), the
  base forms of a token are the pipeline's base form and the stems the dictionary gives for
  the token, case-folded. A token without a letter gets no stems. The small German model
  leaves "Lösche" (imperative at the start of a sentence), "löschst", "entfernst" and
  "Handys" as they are and reduces "speichert" to "speicheren"; the dictionary gives
  "löschen", "entfernen", "Handy" and "speichern". It misses "gelöscht", which the pipeline
  reduces. A stem can be another word: "entfernten" gives "entfernen" and "entfernt", so a
  token has a set of base forms. Without `dictionaries_dir` or without the file, the
  pipeline is the only source, silently.
- A term has up to four base-form sequences, duplicates removed: the case-folded tokens as
  written; the term analysed on its own, dropped when the term has a part of speech and the
  head of that analysis does not fit it; if the term's tokens occur in its example sentence
  (`context`), the base forms of that occurrence in the analysed sentence (only the first
  occurrence supplies them); and, with a dictionary, the term's tokens as written, each
  replaced by its stem. That last sequence exists only when the dictionary gives exactly one
  stem for every token with a letter (tokens without one stay as written), and only for a
  term text of at most 200 characters.
- **Matching.** `_base_form_hits` puts every sequence of every term into a trie keyed by
  element (`_TrieNode`; the term and the sequence sit at the node where a sequence ends),
  computes the base forms of each token of the document once, and walks the document once
  per domain. From each token it follows the trie with the base forms of that token and the
  following ones, one dictionary lookup per base form and node, so the work per token does
  not grow with the number of terms, also when many terms share their first words (measured
  on 900 tokens with 300 "the" and the terms "the zorkN": 242 ms for 5,000 terms with an
  index by the first element only, 2.5 ms with the trie, mostly building it). A run that
  several sequences of one term match is one hit; the sequence is chosen by preferring one
  that matches the head through the pipeline's base form, then the earlier sequence. A hit's
  text and offsets are those of the original tokens. `phrase_matches` (`token_matching.py`,
  one `PhraseMatcher` pass, no cache) serves `_example_forms` in `term_forms.py` and the
  Japanese and Chinese branch of the term check; the base-form pass cannot use it, because it
  cannot express a token with several base forms.
- The head of a hit is `span.root` for the western languages and the last token for
  Japanese. If the term has a part of speech other than `other`, the head must have an
  accepted tag (`POS_TAGS` in `term_forms.py`): noun and proper noun accept `NOUN` and
  `PROPN`; verb accepts `VERB` and `AUX`; adjective accepts `ADJ`, and for German also `ADV`,
  because the pipeline tags a predicative adjective as an adverb; adverb accepts `ADV`.
  **A head matched only through a dictionary stem** (not through the pipeline's base form)
  is guarded differently, because the dictionary also gives stems across derivations
  ("Leitung" gives "leiten", "données" gives "donner") and because the tagger is
  unreliable exactly where the pipeline missed the form ("Lösche" at the start of a
  sentence is tagged `NOUN`, "entfernst" `ADV`). `_dictionary_hit_ok`:
  - German: the first letter of the head must have the case of the first letter of the
    term's token at that position, or be a capital at a sentence start (`_sentence_start`)
    for a lower-case term; no part-of-speech limit. German nouns are capitalised, which
    separates "Leitung", "Einstellungen" and "Bauten" from the verbs and "banden" from
    "Band", while "Lösche die Datei." stays found.
  - English, French, Spanish, Italian: a head at a sentence start (`_sentence_start`) is
    accepted without a part-of-speech check, because the taggers misread imperatives there
    as in German ("Supprime" `NOUN`, "Elimina" `PROPN`, "Salvate" `ADV`). Elsewhere the
    part-of-speech limit applies as for any hit. For a term without a part of speech (or
    `other`), the head's tag must fit the part of speech of the head of the term's lone
    analysis (`TermForms.lone_part`); without a lone analysis, or when its head maps to
    `other` (`ADP`, `INTJ` and the like), the hit is dropped.
- A term with `case_sensitive` needs the first character of the hit to equal the term's;
  for a term that starts with a lower-case letter, the upper-case form at a sentence start
  (`_sentence_start`) is accepted too. Without the flag there is no case condition.
- A hit whose text equals an enforced preferred or admitted term of any section of the same
  domain and language is dropped (`_accepted`; compared case-folded, or exactly for a term
  with `case_sensitive`). "Datum" forbidden with the switch on must not flag "Daten" when
  "Daten" is preferred in another concept.
- The finding is a status finding as above, with `M` the text of the hit as it stands.
  `Finding.suggestions_base_form` is true when the finding comes from this pass, has a
  suggestion, and the hit is an inflected form: its text differs from the term's, compared
  case-folded, and at least one of its tokens, case-folded, differs from the element of the
  term's sequence it matched. For English and Japanese it is true only when at least one
  replacement could not be generated in the form of the hit (see "Generated replacements").
  It is false for exact, casing and compound findings. Older clients ignore the field.

**The term-forms cache** (`TermFormsCache`, the module's `TERM_FORMS`). Building the
sequences of a term costs about 0.8 ms (measured below), so they are kept in memory per
process, keyed on language, model name, term text, example sentence, part of speech and
the dictionary (or none).
It holds at most 10,000 entries and drops the least recently used. An entry was measured at
about 6.2 KB, so the bound is about 62 MB. Nothing is stored in the database, so a changed
model never leaves stale forms. The term check does not use the cache, so drafts never enter
it. Beyond 10,000 switched-on terms in one check, each check evicts and rebuilds entries
(about 0.8 ms per term, on the event loop), and the first check after a start pays the same
per term.

**The word cache** (`StemCache`, `STEMS` in `app/nlp/dictionaries.py`). A dictionary lookup
costs about 0.2 ms per German word (0.18 ms measured over 359 distinct words), so the stems
of each word are kept per process, keyed on the dictionary and the word as written, at most
50,000 words, least recently used dropped first, behind a lock (about 360 bytes an entry
measured, so about 18 MB at the bound). Each distinct word of a text is looked up once. A
lookup applies the dictionary's input conversion (`ICONV`, for example the typographic
apostrophe in French and English, which `good_forms` skips), then asks spylls
(`lookuper.good_forms`) for the word as written and in lower case, with
`capitalization=False` and `compound_forms=False`: compound forms carry no stem and their search grows steeply with the length of a word (a word of 5,000
letters took 0.4 to 1.4 s, without them about 1 ms), and spylls' own case variants took 0.1
to 1.7 s for a single capital letter ("I" in French, "E" in Italian, "T" in German) and
gave stems such as "e" and "o" for "I". The lower-cased lookup covers a capitalised word
at the start of a sentence; an all-capitals word ("HANDYS") gets no stem of a capitalised
entry. An exception from a lookup counts as no stems and never fails a check. A word longer
than 64 characters (`MAX_LOOKUP_WORD`) is not looked up and not cached: it has no stems.
**Known limit:** on a text with thousands of distinct words that the cache does not hold
yet, the first lookups cost about 0.2 ms per word in German and 0.3 ms in French, on the
event loop (measured in review: 4 to 8 s for 23,500 distinct pseudo-words at the document
limit).

**Length limits.** A stored term text over 200 characters (`MAX_TERM_TEXT`) is not analysed
alone, only the sequence as written is kept; a stored example sentence over 1,000
characters (`MAX_TERM_CONTEXT`) is not analysed at all. The term check accepts at most the
same lengths (`TermCheckRequest.text` and `.context`). Only texts from before the
[limits of the store](#what-the-store-enforces) can be longer; the constants are the same,
from `app/services/terminology/model.py`. The editor does not
send a term check for a term or example over its limit, and shows no notes for it.

**Compound pass for German** (`_check_compounds`, `compounds.py`). A candidate is a maximal run
of letters in the text (`[^\W\d_]+`), so the parts of a hyphenated word are separate
candidates. It is tested as written and, when an analysed document already exists for the
request, also in the base form of the token that starts at the same offset and has the same
text. The comparison is in lower case, not case-folded, so that the dictionary sees a part
with its "ß". All stems of all terms are found in a candidate without a regular expression:
each position of a candidate is tested against the stems of the lengths that occur, a
hash lookup each, so the cost grows with the text length and the number of distinct
stem lengths, not with the number of terms. For a term `t` and a
candidate `w` with `w != t`, `w` is a compound of `t` when `t` occurs in it (or `t` without a
final "e", if `t` has more than four letters), with `before` and `after` the rest of `w` on
each side, and:
- `before` is empty, or is a word once a linking element at its end is removed;
- `after` is empty, is only a linking element, or is a word once a linking element at its
  start is removed;
- at least one side is a word in that sense;
- with the shortened stem, `after` must be a word in that sense.

The linking elements are "", "s", "es", "n", "en", "e", "er", "ens". A word has at least three
letters and `dictionary.lookup(part.capitalize())` is true, with the dictionary the Hunspell
`de.dic` from `app/nlp/dictionaries.py` (`hunspell`, loaded once per directory and shared
with the spell gate in `vetting.py`). `case_sensitive` is ignored, because a term inside a
compound loses its capital. A candidate or base form longer than `MAX_LOOKUP_WORD` (64) characters is skipped, with no lookup
and no hit. Within one call each (term, candidate form) pair is evaluated once, and a word part is
looked up at most once. The finding covers the whole candidate. Its message is `'W'
contains 'T'.`, then `Use 'A' instead.` or `Use 'A' or 'B' instead.` if the section has
replacements, then the term's status reason and the section's definition, joined by single
spaces. It has no suggestions, because replacing the whole word with the preferred term
would be wrong. The accepted-wordings rule applies to the candidate.

**Accepted errors of the compound rule.** Measured on 103 word and term pairs
(`tests/data/compound_pairs.json`), seven are wrong: two words with two readings (for
example "Staubecken" reported for "Staub", "Druckerzeugnis" for "Drucker"), four
derivations with a prefix ("Aufgabe" for "Gabe", "Eingang", "Vorschlag", "Übersicht"), and
"Legende" for "Ende" ("Leg" passes as a word). A compound whose last part changes its vowel
in the plural ("Handyverträgen" for "Vertrag") is missed. No list of prefixes is excluded:
it would remove "Aufgabe" and also "Unterordner" for "Ordner". The switch is per term, and
the writer sees every hit.

**Compound pass for Japanese and Chinese** (`_check_cjk_compounds`, `cjk_compounds.py`). The
tokenizers keep many compounds as one token, so the exact pass does not find a term in them.
The pass cuts the tokens of the text and the terms into smaller units, compares the units with
the phrase matcher and reports the tokens around a hit. Design and measurements:
`docs/superpowers/specs/2026-12-26-terminology-t2-1-cjk-compounds-design.md`.

| Language | Unit |
|---|---|
| Japanese | the finest split the tokenizer reports for a token, `doc.user_data["sub_tokens"][i][0]`; the token itself where that is missing or empty |
| Chinese | one character; a run of letters and digits outside the East Asian scripts is one unit, so "app" is not found in "WhatsApp" |

A Chinese hit counts when it lies inside a single longer token, because nothing else keeps 和服
from being found in 产品和服务. A Japanese hit may cross a token edge (処理技術者 is found in
情報処理 + 技術者) and may consist of whole tokens (`Match.inside` is false): 正社員 is one token
alone but 正 + 社員 after 女性, so the exact pass misses it there. Such a hit is the term itself:
`_find` adds it to the hits of the exact pass unless that pass has found the same place, so it
has the finding, the replacement, the rank and the protection rules of an exact hit. A term is reported once per marked word. Unlike in German, `case_sensitive`
applies (it matters for Latin letters only). The finding, the accepted-wordings rule,
protection and overlaps are those of the German pass. Without a pipeline the pass does nothing;
the substring fallback finds the term inside longer words with or without the switch.

Known limits: Chinese also reports words that only contain the characters (数据 in 数据库, 中国
in 发展中国家), and a term of one character matches very often. Japanese misses compounds the
tokenizer treats as one unit (学生 in 大学生, データ in データベース). An approved Chinese word
that is cut differently on its own (数据包 becomes 数据 + 包, but is one token in a sentence) is
not found by the exact pass, so it protects only within its own domain, through the
accepted-wordings rule; a term cut in two in the text is not found at all (#262). With a
tokenizer that reports no finer split, such as the one of `ja_core_news_sm`, tokens are already
the smallest units: the exact pass finds the term without the switch, and this pass adds nothing.

**Spelling pass for Japanese** (`_check_spellings`, `japanese_spellings.py`). It finds a term
with `match_spellings` in its other spellings: サーバ for サーバー, 引越し for 引っ越し. Design,
measurements and test pairs:
`docs/superpowers/specs/2026-12-26-terminology-t2-2-japanese-spellings-design.md`.

- **Same word.** `spelling_index` prepares the terms and `spelling_hits` compares them with the
  document, token by token. Two tokens match when the tokenizer's normalized forms are equal
  (a final ー is ignored in a katakana form of more than three characters), the Latin letters
  and digits are the same, the readings of the dictionary forms are equal without ー (two
  katakana words are exempt), and, unless both words are written entirely in kanji, the kanji
  of one occur in the other in the same order. The last rule keeps 聴く apart from 聞く. A term
  the tokenizer reads as a verb on its own (読み取り) is also prepared as the noun it is in a
  short sentence. A run with the text or the dictionary form of the term is no hit.
- **The other switches widen the search,** also on a preferred term, where they do nothing else.
  Without `match_inflections` a hit must stand in the form in which the term is written
  (`SpellingHit.same_form`); with it, any form counts, and the stored part of speech limits the
  whole words in another form. A hit in the term's own form counts whatever its tag, because
  the tokenizer reads nouns before する as verbs (ユーザ登録する). With `match_compounds` the comparison also runs on the
  units of the compound pass, for terms without whitespace and hyphen. Both searches are
  needed, because the units miss some whole words; a term gives one finding per place.
- **What is left out.** A hit whose word, dictionary form (with or without the spaces of the
  text) or marked text is an approved term of the domain; a hit at the place of an exact or base-form hit, whose finding carries the
  writer's own reason; and a hit inside a compound where the compound pass has reported another
  term with exactly this spelling. That test asks for the finding, not for the entry: 読込み is
  cut differently on its own, so its entry does not find 再読込み.
- **Findings** (`_spelling_finding`). For a preferred term an error, `Use '引っ越し' instead of
  '引越し'.` and the definition, with this term as the replacement; for a forbidden or deprecated
  term the finding of an exact or base-form hit. Inside a compound the message names the
  spelling found (`'ウェブサーバ' contains 'サーバ'. Use 'サーバー' instead.`), without a suggestion.
- **Overlaps.** Hits of forbidden and deprecated terms have rank 2 for whole words and the rank
  of the compound pass inside a word. Those of preferred terms are dropped where they overlap a
  kept status finding, like casing findings. Of the rest, `_longest_preferred` drops the ones
  inside a longer whole-word hit and, of those in compounds, the ones that overlap a whole-word
  hit. They are never hits about casing for `_protector`.
- **Thread.** The tokenizer is not thread-safe, so the pass must stay on the thread of the check.

Known limits:
- Missed, because the dictionary has two words (ごみ and ゴミ, 事 and こと) or two readings
  (若しくは and もしくは; 言う and いう in some sentences), or reads one okurigana spelling
  differently (貼付け and 貼り付け, 割込 and 割り込み).
- Missed on purpose: words with kana and different kanji (総て and 全て, 淋しい and 寂しい). A
  forbidden term for the other spelling reports them.
- Reported although the meaning differs: a few words written entirely in kanji (回復 and 快復, 足
  and 脚). An admitted term keeps them from being reported.
- Reported like any other word: grammatical words (そのとき for a preferred 時) and okurigana
  dropped by convention (引越 in 引越業者; 申込 in 申込書 with `match_compounds`). An approved term
  for the whole word protects it.
- A noun that is read as a verb alone also finds the verb with `match_inflections`: 読み取り
  reports データを読取った. Storing the part of speech prevents it.
- Upper and lower case do not limit the pass, also for a term marked case-sensitive: Webサーバー
  reports webサーバ. A wrongly cased preferred term inside such a word is reported separately:
  with API and APIサーバー preferred, apiサーバ gives both findings.
- Missed for many nouns: the request お〜ください (お申込みください for 申し込み), because the tokenizer
  reads the noun as a verb there. A forbidden term for the other spelling reports it.
- Reported for the wrong word: a word in kana is reported for the kanji the dictionary assigns to
  it, which can be another word (駅につく for 付く) or a helper verb (食べてみた for 見る); the
  one-click replacement is then wrong. An admitted term in kana keeps it from being reported.
- A reading in brackets after the term can be reported (手続き（てつづき）). An admitted term in kana
  keeps it from being reported.
- Without a model the pass does nothing.

### Generated replacements

For an inflected hit of the base-form pass in English or Japanese, each replacement of the
entry is generated in the form of the hit ("files" gives "documents"; in Japanese 読み込んで
gives 書いて). `_base_form_finding` in `terminology.py` calls `generate`
(`replacement_forms.py`) once per replacement, in the order of the replacements, and puts the
generated form or else the base form into `suggestions`. `suggestions_base_form` is true
exactly when at least one replacement stayed a base form. Other languages, hits that only the
spelling dictionary supports (`via_dictionary`: the tag of such a head is a reading the guard
distrusts), and entries without replacements are as before.

**Another spelling of a preferred Japanese term** (spelling pass) is replaced by the term itself
in the form of the hit: 行なわない gives 行わ. Where the generator declines (行なわれる), the
suggestion is the term as stored and the flag is true.

**Declining.** Every generator returns nothing when it is not sure; the replacement then stays
the base form. A call into the library that raises counts as no form and never fails a check; the first
failure is logged once as a warning and the library is not imported again in that process.

**Part of speech.** The replacement's stored part of speech is used. A replacement without one
(or `other`) takes that of the hit's head (`part_of_speech_of`), because both name the same
concept. A noun phrase can thereby be inflected as a verb ("word classed" for the preferred
term "word class" and a hit "sorted", if "word class" has none stored); storing the part of speech prevents it. A
stored part of speech that does not fit the head's tag (`accepts_pos`) declines.

**English** (`replacement_en.py`, `english_forms.py`).
- The tag of the head token must be `NNS` (`NNPS` is treated as `NNS`), `VBD`, `VBN`, `VBG`,
  `VBZ`, `JJR` or `JJS`, and must belong to the replacement's part of speech: plural for a noun
  or proper noun, the four verb tags for a verb, the two comparative tags for an adjective. An
  adverb or `other` declines.
- A replacement with a character that is neither a letter nor an apostrophe in any token
  ("C++", "sign-in") declines. A one-token replacement is its own head and its lone tag is not tested; otherwise the head
  is the root of the replacement analysed on its own (the lone analysis of `TERM_FORMS`), which
  must be a noun, proper noun, verb or adjective. Only the head is inflected; the other tokens
  and the spacing stay ("virtual machines", "signed in").
- The form is `english_forms.inflect(head.lower(), tag)`. The head keeps its own spelling:
  when the form starts with the lower-cased head, the suggestion is the head as written plus the
  rest ("VM" gives "VMs"). Otherwise the form takes the head's first-letter case, and a head
  with a capital after its first letter declines.
- The library lists the noun itself among its plurals for uncountable nouns ("information")
  and for nouns used both ways ("part") and cannot tell them apart. When it does, the spelling
  dictionary decides: a plural it knows is used ("parts"), one it does not know gives way to the
  noun ("information"). Without a dictionary the generator declines.
- For `JJR` and `JJS` the library's guessing for unknown words is off, so an adjective that
  takes "more" and "most" declines instead of becoming "significanter".
- `OVERRIDES` in `english_forms.py` corrects single forms: "grok" (`grokking`, `grokked`),
  "sync" (`syncing`) and "metadata" (plural `metadata`).
- **Round trip.** The generated head must reduce back to the head: the head is among the
  library's lemmas of the form, or among the dictionary stems of it.
- A capital first letter of the hit is carried over to the suggestion.

**The article** (`with_article`). It applies to inflected hits, and to hits in the base form of
an English term with `match_inflections` on (exact findings of such a term, and base-form hits
that are not inflected; their suggestions stay the base forms and the flag stays false). "a" or
"an" directly before the hit, separated from it by spaces or tabs only (not a line break), is
replaced when the suggestion needs the other one. The span then starts at the article and the
suggestion starts with the right one, in the casing of the one replaced, then the whitespace as
written ("a file" becomes "an archive"). "an" is needed before a, e, i, o, u except for the
prefixes in `_VOWEL_SOUNDING_EXCEPTIONS` ("unit", "use", "one", "eu" and others), and before a
silent h ("hour", "honest", "heir"). A suggestion whose first word is all capitals keeps the
article, and so does one that does not start with a letter ("8-bit picture") or whose first
word is a single letter or a letter and a hyphen ("X-ray", "e-mail"); the span does not grow. The message keeps quoting the hit without the article. A term without the switch is
untouched.

**Japanese** (`replacement_ja.py`). The table of endings in the module is the project's own.
- It applies when the hit's last token is a verb or an い adjective with an `Inflection` value
  `class;form`, and the replacement, tokenized on its own, ends in a token of the same kind in
  its dictionary form (a noun followed by する counts as a verb). A noun never inflects, so
  nothing is generated for it.
- Classes: 五段 with the rows カ, ガ, サ, タ, ナ, バ, マ, ラ and ワア; 上一段 and 下一段; する;
  来る (also written くる); 形容詞. Verb forms: 連用形, 終止形, 連体形, 命令形, 意志推量形, 仮定形
  only when the next token is ば, 未然形 only when the next token is ない or ず (for する only
  before ない), and the stem before て and た. An い adjective uses 連用形 (く), 連用形-促音便
  (かっ), 終止形, 連体形 and 仮定形 (けれ).
- **The stem before て and た.** The hit is in that position when its form is one of the three
  音便 forms, or its 連用形 is followed by て, で, た, だ, たり, だり, たら or だら. The replacement
  takes its own stem there (書い, 泳い, 話し, 待っ, 死ん, 遊ん, 読ん, 取っ, 食べ, し, 来), and 行く
  takes 行っ. The particle is voiced after the rows ガ, ナ, バ and マ. When hit and replacement
  differ in voicing, the particle changes too and the span grows to include it ("読み込んで"
  gives "書いて"); if the next token is anything else (ちゃう, とく, じゃっ) the generator
  declines.
- It declines for: honorific verbs in the forms they make irregularly (くださる, なさる,
  いらっしゃる, おっしゃる, ござる), ウ音便 verbs before て (問う, 乞う), the 未然形 of ある, the
  命令形 of くれる, a class outside the table, single-token サ変 verbs such as 愛する (the
  tokenizer does not read them as する), the adjective いい, a ラ行 イ音便 hit, and a 連用形 before
  a contraction of て (てる, ちゃう, とく and others).
- **Round trip.** The suggestion is tokenized together with what follows it in the text, up to
  the end of the next token, so that 書け in 書けば is read as a form of 書く and not of 書ける.
  The token that ends where the replacement's own part ends must have the replacement's last
  token as its base form. With `same_word`, which only a hit of a preferred term in another
  spelling sets, this is skipped if both words have the same conjugation class: 行って for
  行なって would be rejected, because 行って alone is read as a form of 行く.

**One span per finding** (`_one_span`). A finding has one span for all its suggestions. It
grows (for the article or for a Japanese particle) only when every replacement was generated
and all of them need the same grown span. Otherwise no span grows, each replacement that would
have needed the growth stays a base form, and the flag is true.

**A grown span is taken back** when the word added to it overlaps another finding. Within
one domain, `_taken_back` runs after all passes and before `_resolve_overlaps`, against the
exact, base-form, spelling, compound and casing findings; a finding of a term without the switch never
disappears because another one grew. Across the domains of one request, `check_domains`
records the original finding of each grown one and calls `taken_back_across` after all
domains were checked, whatever the order of the domains; duplicates are dropped after that.
Taking back restores the original span, base-form suggestions for the replacements that
needed the growth, and the flag.

**Where the forms come from.** English forms and lemmas come from LemmInflect 0.2.3, pinned
exactly. `english_forms.py` is the only module that imports it, and it does so lazily on first
use, for two reasons: the import registers two extensions on spaCy tokens (global state), and
the library loads its model for unknown words from pickle files inside the package. The first
use also takes about 0.3 s (see the measurements). Issue #235 records the option to fork or
replace the library. Its word data is derived from the NIH SPECIALIST Lexicon; its terms and
conditions are in `THIRD-PARTY-NOTICES.md` as a curated entry next to the library's MIT
licence. The package does not record the lexicon release it was built from; its build notes say
the release current in 2019.

**The cache.** Generated English forms are cached per process in `english_forms`
(`lru_cache`, 10,000 entries keyed on lemma and tag). The lone analysis of a replacement comes
from `TERM_FORMS`, the term-forms cache above. The Japanese table needs no cache.

### The term check

`POST /api/terminology/term-check` (`app/checkers/term_check.py`, route in
`app/api/terminology.py`) is open to any signed-in user, reads no stored data and changes
nothing. The body is the draft of one term: `language`, `text` (1 to 200 characters, at
least one visible), `part_of_speech`, `context` (up to 1,000 characters), `usage_status`,
`match_inflections`, `match_compounds` and `match_spellings`. The answer is a `TermCheckResult`:

| Field | Content |
|---|---|
| `recognised` | List of `{part_of_speech, source}`, in this order: the part of speech found in the example sentence (`example`); the parts of speech the dictionary lists for a one-token term (`dictionary`); for a term of several tokens, the part of speech of the head of the term analysed alone (`phrase`) |
| `known` | Whether the dictionary contains the word, for English and Japanese only; otherwise `null`. True also for an inflected form of a listed word |
| `base_form` | Set when the term text is not itself a listed base form but is an inflected form of a listed word, or, for Japanese, when its one token has a different base form; never for a term of several tokens |
| `example` | Only when a `context` was sent: `found`, and then `matched`, `part_of_speech` and `base_form` of the first hit by offset, and `spelling`, the other spelling that was found (empty for every other hit) |
| `needs_example` | True unless `recognised` holds an entry from `dictionary` or `example` |
| `inflections` | `supported`, `no_model` (the pipeline is not installed) or `unsupported` (Chinese) |
| `compounds` | `supported`, `no_dictionary` (German only) or `unsupported` (every language but German, Japanese and Chinese). Japanese and Chinese are `supported` without a model as well, because the substring fallback also finds a term inside a word |
| `spellings` | `supported`, `no_model` (the Japanese pipeline is not installed) or `unsupported` (every language but Japanese) |
| `replacement` | Only for a draft that is preferred or admitted, in English or Japanese: `generated` when forms of this term can be generated, `base_form` when they cannot; otherwise `null` |

**Sources per language.**

| Language | Dictionary | `known` reported | Without example sentence |
|---|---|---|---|
| Japanese | tokenizer dictionary (a term is known when it is one morpheme the tokenizer does not mark out of vocabulary) | yes | parts of speech from the dictionary |
| English | word lists of the lemmatizer (`lemma_index`, all parts of speech) | yes | parts of speech from the dictionary |
| French, Spanish | the same word lists, used when they contain the word | no: the lists lack many common verbs | parts of speech if listed, otherwise `needs_example` |
| German, Italian | none | no | `needs_example` |
| Chinese | none | no | every advice field empty, `needs_example` false |

German and Italian have no dictionary of this kind. The table `LONE_READING_LANGUAGES` in
`term_check.py` would list the languages in which the pipeline's reading of a term on its
own is good enough to offer (source `phrase`, and a base form), and it is **empty**. It was
measured on 200 common terms per language (`tests/data/lone_reading_de.json`,
`lone_reading_it.json`): the right part of speech was shown for 84 % of the German terms and
90 % of the Italian ones, below the threshold of 95 %, so both languages ask for an example
sentence.

**The example sentence** is matched with `find_term`, which returns raw hits and builds no
finding. It treats all three switches as on and applies neither the part-of-speech limit, the
case rule nor accepted wordings, whatever the draft's usage and process status. The hits come
from the same generators the checker uses: the exact hits (the term's words on the plain word split, ignoring case, under
the whitespace rule; for Japanese and Chinese its tokens), the base-form hits
(computed without the term-forms cache, with the dictionary as a second source) and, for
German with the dictionary, the compound hits (part of speech noun, the candidate as base
form). For Japanese and Chinese the compound hits come from `compound_matches`, with the
marked word as the match; a Japanese one is a noun when the word is tagged as a noun or proper
noun and has no part of speech otherwise, because the tag describes the whole word and not the
term (管理 in 在庫管理する is tagged as a verb). A compound hit is reported only when there is no
exact or base-form hit. For Japanese with a pipeline, the other spellings of the term
(`japanese_spellings.py`, indexed for the one draft term, without the matcher cache) are
searched when there is no exact or base-form hit: whole words first, then, when there are
none, the compound hits, and then the search over the smaller units, which finds spellings
inside a word and whole words that are cut differently on their own (single-word terms only;
inside a word, part of speech as for a compound hit). Otherwise the first hit by offset is
reported, a base-form hit before an exact hit at the same offset. The part of speech of a hit
is the tag of its head mapped back (`part_of_speech_of`: `NOUN` to noun, `PROPN` to proper noun, `VERB` and
`AUX` to verb, `ADJ` to adjective, `ADV` to adverb, anything else to other); a Japanese
proper noun from the dictionary is listed as noun. A base-form hit whose head matched only
through a dictionary stem must pass the same guard as in the checker (`_dictionary_hit_ok`),
so "Leitung" is not reported as found for "leiten". Its base form is the matched sequence of
the term joined by spaces ("Lösche" for "löschen" gives "löschen"). It has no part of
speech (`None`) in every language, because the tag of such a head is the reading the guard
distrusts ("Supprime" is tagged `NOUN`): no `example` entry is then added to `recognised`,
so `needs_example` can stay true while an example was found, and the editor leaves out its
hint when an example is entered. Without a
pipeline both the part of speech and the base form of an exact hit are empty.

**The `replacement` field.** English: `replacement_en.can_generate`. The lone analysis must
exist, every token must be a plain word (no "C++" or "sign-in"), and for more than one token the
lone head must be a noun, proper noun, verb or adjective (a single word is often mis-tagged on
its own and is not tested, as in the generator). A stored part of speech must be noun, proper
noun, verb or adjective; without one, a single word is `generated`. When the part of speech is
an adjective (stored, or the lone reading), the library must give a comparative, because
unknown adjectives are never guessed. A single word without a stored part of speech that is
read as an adjective on its own ("delete", "open") is also `generated` when the library knows
it as a verb or a noun (`english_forms.known_as`, which guesses nothing). Japanese:
`replacement_ja.can_generate`. The term ends in a noun (a noun needs no form), or in a token of a
class in the table whose generated form survives the generator's own round trip: the term's
連用形 followed by ます for a verb or ない for an adjective is tokenized, and the token that ends
where the term's part ends must have the term's last token as its base form. Without this check
かっこいい would be promised forms that the checker declines.

### Measured cost

`backend/scripts/measure_terminology_check.py`, run by hand from `backend/` (it is not a
test, uses a temporary SQLite database and starts no server). It times the rules and
terminology steps of `create_check` on one shared `TextAnalysis` for a text of 5,000
characters, with 0, 10 and 1,000 forbidden terms, `match_inflections` off and on, with and
without the rules checker, and with a cold (cleared) and a warm term-forms cache. The
median of 20 runs, in milliseconds, on an Apple-silicon laptop with a load average of about
3, with the rules checker and a warm cache:

| Language | 0 terms | 1,000 terms, switch off | 1,000 terms, switch on | Switch on, cold cache |
|---|---|---|---|---|
| German | 66 | 104 to 112 | 109 to 118 | 940 to 1,030 |
| English | 56 | 98 to 100 | 103 to 105 | 820 to 846 |

- **The switch costs about 5 ms** with 1,000 terms and the rules checker on (4.7 to 5.4 ms in
  German, 5.1 to 5.2 in English over two runs), and 0.5 to 2 ms with 10 terms. The 10 ms
  expected before the measurement holds. A profile of the pass splits it into about 2.5 ms
  in the matcher walk, 2.5 ms collecting hits from the cache and 1 ms building findings.
- **Most of the added time with 1,000 terms is the exact pass**, which is unchanged by this
  work and costs about 40 ms for 1,000 terms whether or not a switch is on (the 1,000-term
  rows with the switch off; the standard library's `re` cache holds 512 patterns, so the 1,000
  patterns are compiled again in every check).
- **Without the rules checker**, a switched-on term makes the terminology checker request the
  analysis itself: about 60 ms more for 5,000 characters, which the rules checker pays anyway
  when it runs.
- **A cold cache costs about 0.8 ms per term**, once per process and term. The design assumed
  0.17 ms; the three analyses of a term (as written, alone, in its example) and the
  documents built from them cost more.
- **The spelling dictionary as a second source** (Task 10, run on 2026-11-28 with a load
  average of about 8; the script now also runs each switched-on case without the dictionary
  and with a cleared word cache). With 1,000 switched-on terms and the rules checker, the
  base-form pass adds 3.2 to 4.0 ms in German and 3.6 to 3.9 ms in English with a warm word
  cache over two runs (for example 113.4 to 117.4 ms and 105.7 to 109.6 ms); the
  dictionary's share of that is 0 to 2.2 ms in German and 0.3 to 3.2 ms in English. The new
  matching is not slower than the `PhraseMatcher` pass it replaced (1.4 to 3.5 ms without
  the dictionary, 5 ms before). A cold term-forms cache costs about 10 ms more for 1,000
  terms. A cleared word cache adds 9 to 10 ms in German and nothing measurable in English,
  for the 56 distinct words of the measured text; a text of 5,000 characters with about 400
  distinct German words would pay about 70 ms once. An English lookup costs about 0.01 ms.
  In the measured German text the dictionary adds 11 hits ("Module" for "Modul"). After the
  matching moved to a trie, the same run gave 4.1 ms in German and 5.7 ms in English at a
  load average of 14, with the same findings.
- **Generated replacement forms** (2026-11-29; the script now also times an English text of
  6,215 characters with 200 sentences, each holding one inflected hit whose replacement is
  generated; 200 findings carried a generated form). Median of 10 runs, with the rules checker
  off, the spelling dictionary on, and "cold" meaning that the term-forms cache and the form
  cache of `english_forms` were cleared before every run. The same 200 terms without
  replacements are the baseline.

  | Run | Load average (start, end) | Added, cold | Added, warm | First use of LemmInflect |
  |---|---|---|---|---|
  | 1 | 3.5, 3.3 | 152.0 ms (213.6 to 365.7) | 7.2 ms (69.1 to 76.2) | 332 ms |
  | 2 | 3.2, 11.4 | 160.5 ms (224.6 to 385.1) | 9.5 ms (69.4 to 78.9) | 294 ms |

  So generating 200 forms adds about 7 to 10 ms to a check once the caches are warm and about
  0.8 ms per form on the first check of a process (this includes analysing each replacement
  alone). The library is imported and its data loaded on the first generated form, which costs
  about 0.3 s once per process. Run 2 met rising load from other processes at its end.
- **A check without switched-on terms and without a relevant approved term requests no
  analysis** and runs no extra pass (the tests above).
- **Approved terms** (2026-12-23, `--exact-only`: the terminology checker alone, two-word
  terms without switches, an analysis that was run before; median of three runs of 9 samples,
  compared with the same script on `main` before protected spans). A following check of
  10,000 terms, every second one approved and one of those relevant, took 56 ms in German and
  English against 51 to 52 ms; without a prepared analysis 111 to 114 ms. Selecting the
  relevant terms among 10,000 approved ones grows with the number of different reported
  texts: about 4 ms for 50, 66 ms for 1,000 and 300 ms for 5,000.
  A domain of 10,000 concepts with one approved term each and nothing relevant costs more,
  because each such section gets an entry: a check of it together with a domain of one
  forbidden term took 115 to 117 ms against 76 ms on `main` (English; two runs per side, each
  the median of 9 following checks).
- **Other spellings of Japanese terms** (2026-12-26, `--spellings-only`: the terminology checker
  alone with an analysis that was run before; preferred terms; median of 20 runs; two runs at a
  load average of 5 to 9 agreed within 4 %, the second is shown). "All" means `match_spellings`
  with `match_inflections` and `match_compounds`. The normal text has 18 other spellings (11
  without the two other switches), the dense one has one in every sentence, 521 findings with all
  switches and 313 with `match_spellings` alone. Times are first check (matcher cache cleared) /
  following check. They exclude tokenizing, which costs about 15 ms once per check of this text,
  with or without the switch.

  | Text | Terms | Switches off | `match_spellings` | All |
  |---|---|---|---|---|
  | normal | 0 | 0.2 / 0.2 | 0.2 / 0.2 | 0.2 / 0.2 |
  | normal | 10 | 0.6 / 0.4 | 8.1 / 7.7 | 13.8 / 13.1 |
  | normal | 1,000 | 33.3 / 9.4 | 68.9 / 18.5 | 102.0 / 24.0 |
  | dense | 0 | 0.2 / 0.2 | 0.2 / 0.2 | 0.2 / 0.2 |
  | dense | 10 | 0.6 / 0.3 | 11.0 / 10.4 | 21.4 / 20.4 |
  | dense | 1,000 | 33.4 / 9.3 | 72.5 / 21.6 | 111.1 / 32.2 |

  With 1,000 terms and all switches on, a following check of the normal text takes 14.6 ms
  longer than with the switches off (limit set before the measurement: 20 ms), and 22.9 ms
  longer for the dense text. Most of that does not depend on the number of terms: with 10
  terms it is 12.7 and 20.1 ms. A first check with 1,000 terms also prepares them, once per
  set of term texts and process: 69 ms more than with the switches off for the normal text.

### Known limits

These are documented for the writer; the term check and the example sentence show them for a
given term.

- Phrases whose words are reordered or separated, and German separable verbs in separated
  position, are not found.
- The pipelines miss some forms. Measured: the small German model leaves "speicherten"
  unchanged; the French one leaves the verb "porte" unchanged. Where a spelling dictionary
  is installed, its stems find many of them; otherwise the writer can add such a form as a
  term of its own.
- A dictionary stem can be another word. After the guard above, probes still found, in
  every language, a derivation at a sentence start, which includes the first word of a
  heading or list item: "Leitung ist wichtig." for "leiten", "Einstellungen fehlen." for
  "einstellen"; "Données manquantes." for "donner", "Tu es là." for "taire";
  "Archivo guardado." for "archivar"; "Testo pronto." for "testare", "Documento salvato."
  for "documentare"; "Leaves fall in autumn." for "leave". Also a German derivation of the
  same case ("Speicherung" for the noun "Speicher") and, in French, a verb whose forms the
  dictionary shares with another verb ("ouvrent" for the rare "ouvrer").
- The guard costs hits where the tagger is wrong in the middle of a sentence outside
  German: "Tú guardas el texto." (`NOUN`), "Lei salva il testo." (`ADJ`).
- The accepted errors of the German compound rule and the limits of the Japanese and Chinese
  pass, both above.
- The part-of-speech limit depends on the tagger being right in the sentence.
- A base-form suggestion is the term's base form and may not fit the sentence (the sidebar
  says so, see [the frontend document](frontend-architecture.md#terminology-screen)).
  A live test on 2026-11-28 (`claude-haiku-5-5`, 18 inflected hits in German, French,
  Spanish and Italian) showed that the existing "Suggest fix" prompt returns the correctly
  inflected preferred term from the finding's message as it is; the message of a base-form
  finding is therefore not extended.

### Seeding

`seed_terminology` (`app/services/seed.py`) creates the example domain as a global domain
if no global domain exists, then one concept per entry through `create_concept`, with the
actor `Actor.system(Origin.SEED)`; the seeded concepts therefore appear in the change log.

## The LLM layer

### Providers

`LLMProvider` (`app/checkers/llm/provider.py`) is a small protocol: `name` plus
`async generate(system, user, on_progress) -> GenerationResult`, where
`GenerationResult` is `(text: str, usage: TokenUsage)` and `TokenUsage` is
`(input_tokens, output_tokens, cache_read_tokens, cache_write_tokens)`, all
`int | None` — `None` means "the provider didn't report this," never 0, which
is a real reported value. The two cache fields are Claude-only (see [Claude:
thinking effort and prompt caching](#claude-thinking-effort-and-prompt-caching)). When
`on_progress` is passed, providers stream and report cumulative output tokens
(that is what feeds the `llm_progress` SSE events and the UI's token
counter); reported usage, when the provider supplies it, is preferred over
that progress approximation everywhere it is available. Per-provider usage
sources: `ollama` reads `prompt_eval_count`/`eval_count` off the final
response; `claude` reads the Anthropic SDK's `usage.input_tokens`/
`usage.output_tokens` plus the prompt-cache counts, and reports as
`input_tokens` the *total* (uncached + cache read + cache written — the API's
own `input_tokens` excludes the cached prefix), so credits and usage charts
don't depend on whether a check hit the cache (streamed responses combine the
`message_start` input counts with the final `message_delta`'s output count); `bedrock` reads
`usage.inputTokens`/`usage.outputTokens` (streamed: taken from each
metadata event's usage; the last reported value wins); `openai`/`mistral`
(`openai_compat.py`) read
`usage.prompt_tokens`/`usage.completion_tokens` from the response body, and
additionally send `stream_options: {"include_usage": true}` on streaming
requests so the final SSE chunk carries usage at all — sent only for those
two built-in names; configured extra compat endpoints (e.g. `deepseek`) are
left untouched since some reject unknown request fields, and so simply lack
streaming usage telemetry (their non-streaming responses are unaffected). A
provider that cannot find usage anywhere in a response returns
`TokenUsage(None, None)` — missing telemetry is never an error. `FakeProvider`
takes an optional `usage: TokenUsage` (defaulting to `TokenUsage()`, both
fields `None`) for tests that need to pin specific counts. Implementations:

`ollama.py` and `openai_compat.py` both speak the same shape of HTTP chat API — "POST a
`{model, stream, messages}` payload; non-streaming returns one JSON body, streaming
yields lines" — so both are rebased onto a shared abstract skeleton,
`HttpChatProvider` (`app/checkers/llm/_http_chat.py`). The skeleton owns `generate()` and
the streaming loop (accumulating parts, calling `on_progress`, detecting `"done"`);
each subclass supplies only what's actually provider-specific: `_client()` (the
configured `httpx.AsyncClient`, e.g. Ollama's plain client vs. OpenAI-compat's
`Authorization: Bearer` header), `_chat_path` (`/api/chat` vs. `/chat/completions`),
`_response_text(data)` (extracting the message from a non-streaming body), and
`_stream_events(line)` (parsing one streamed line into `("content", text)` /
`("tokens", n)` / `("done", "")` events). Behavior is unchanged from before the
extraction — both providers' existing test suites (15 tests) passed unmodified against
the rebased implementations.

| Provider | Module | Auth |
|---|---|---|
| `ollama` | `ollama.py` (HTTP, local) | none |
| `claude` | `claude.py` (Anthropic SDK) | `ANTHROPIC_API_KEY` |
| `openai`, `mistral` | `openai_compat.py` (shared OpenAI-dialect client) | `OPENAI_API_KEY` / `MISTRAL_API_KEY` |
| `bedrock` | `bedrock.py` (boto3) | AWS credential chain |
| config-defined extras (e.g. `deepseek`) | `openai_compat.py` via `extra_providers` config | `<NAME>_API_KEY` |
| `fake` | `provider.py` | tests only |

`GET /api/providers` reports availability (key present / service reachable) and
discovers installed models live where the API allows it (Ollama `/api/tags`, Anthropic
`/v1/models` — newest first, OpenAI, Mistral, and extras `/models` with non-chat models
filtered out, Bedrock `ListFoundationModels`/`ListInferenceProfiles` unless models are
pinned in config). Discovery calls run concurrently with a 5 s timeout each and degrade
to the configured default model.

`GET /api/routing` (`app/api/routing.py`) annotates the tier routing table (see
[Configuration](#configuration)) with per-tier availability. It does **not** share
`/api/providers`' discovery-based logic — a deliberate deviation from the original
plan, which called for extracting one shared availability helper. Routing only needs a
cheap yes/no per provider (API key present, an Ollama ping, or Bedrock credential
availability), not a model list, so it runs its own standalone status check
(`_provider_status`) scoped to the providers actually referenced by the routing table;
`/api/providers` keeps deriving availability from its discovery calls unchanged.
Forcing a shared helper would either duplicate work or restructure discovery for no
gain. The Ollama ping and the Bedrock credential check are both bounded by the same
3 s timeout, so one unreachable provider cannot stall the response.

### Claude: thinking effort and prompt caching

Claude 5-family models think adaptively by default — at effort `high` on
Sonnet 5, Opus 5 and Sonnet 5.5, at `medium` on Opus 5.5 — and thinking
tokens are billed as output. `providers.anthropic_effort` maps a
Claude model id to an `output_config.effort` value (`low` … `max`); the
provider factory looks up the chosen model, and `ClaudeProvider` sends
`output_config` only when an effort is set, so unlisted models (including
legacy Claude 3.x, which reject the parameter) run at their own default. The
effort pairs with a model, not a tier, so it also applies when a user selects
the model directly. The default map is `{claude-opus-5-5: low}`, set from the
#132 benchmark (`backend/scripts/effort-benchmark.py`, 2026-09-30): Opus 5.5
at `low` checked ~40 % faster with ~35 % fewer output tokens than at its
default (`medium`), and in half the time with ~55 % fewer tokens than at
`high`, findings on par; Sonnet 5.5 gained about a second, so it keeps its
default. A config that sets the map replaces it whole (`{}` turns the Opus
override off); the setup wizard never prompts for it and carries a hand-set
map, empty included, across reruns.

The system prompt is sent as one text block with
`cache_control: {"type": "ephemeral"}` (#146): it is the stable prefix across
checks (per language and profile instructions), and the text under review is
the only per-check part, in the user message. The check prompt is ~910 tokens,
above the 512-token minimum of the 5.5 models; shorter prompts (suggestions,
naming, Haiku's 4096 minimum) are silently not cached. Verified live: the
second check reads 908 of 932 input tokens from the cache. The saving is
small (~$0.0017 per Sonnet 5.5 check) because rules and terminology run
outside the LLM and never enter the prompt.

**Deferred:** recording cache reads/writes in the usage ledger (`llm_usage`).
`TokenUsage` already carries the split, but persisting it needs two new
columns and, in production (`manage_schema: false`), an out-of-band
`init-db` migration before the app boots again. Not worth it at the current
prompt size; revisit if rules or terminology ever move into the prompt and
caching becomes a real cost lever.

### Prompts

`prompts.py` builds three prompt pairs — full check, span suggestion, sentence rewrite —
all demanding the flagged `quote` copied verbatim. The full-check prompt asks for a JSON
**object envelope**, `{"findings": [...], "scorecard": {...}}` — the scorecard is a
holistic six-dimension assessment of the whole text (see [Parsing, anchoring,
vetting](#parsing-anchoring-vetting--the-deterministic-gate)); span suggestion and
sentence rewrite still demand only a bare JSON array. `extract_json_array` (used for the
`findings` key) also tolerates a bare top-level array with no envelope, so a model that
ignores the object-wrapping instruction still yields findings, just no scorecard.
Messages are written in the text's language. Profile instructions are injected by
`_with_instructions()`, which appends a clearly delimited "style and focus guidance
only" section *after* the output-format contract; empty instructions are a byte-identical
no-op.

### Parsing, anchoring, vetting — the deterministic gate

The LLM's raw response passes through four deterministic stages in
`LLMChecker.check()`:

1. **Parse** (`checker.py`): `parse_response` tries the object envelope first
   (`{"findings": [...], "scorecard": {...}}`), falling back to a bare
   `extract_json_array` array for models that ignore the envelope
   instruction; either way, items that don't validate as `RawFinding` are
   skipped individually. The optional `scorecard` object gets the opposite
   treatment — a **strict gate**: it must validate as `Scorecard` (all six
   dimensions present, each score in range) or it is discarded whole, with
   no effect on the findings list. A response that is neither a findings
   envelope nor a bare array raises `UnparseableResponseError` — a
   `'response'`-stage failure (`classify_failure`, `app/api/llm_gate.py`)
   rather than a silent zero-findings success. Its message carries only the
   response's character count, never the text, so it is safe to store
   verbatim as the ledger's `fail_detail`; `LLMChecker.check` also attaches
   `result.usage` to the exception (`exc.usage`) before re-raising, since
   `generate()` already succeeded and burned real tokens before the parse
   failed — all three LLM-invoking endpoints (checks, suggestions, naming)
   read that attached usage back off the exception via
   `usage_from_exception` (`app/api/llm_gate.py`) to settle the failed
   run's real `input_tokens`/`output_tokens` instead of `NULL`.

   Truncation is caught one layer earlier, in the providers themselves:
   the Claude and Bedrock providers check the API's stop reason and raise
   `TruncatedResponseError` (`provider.py`) when generation stopped at the
   `max_tokens` cap, instead of letting the cut-off text reach
   `parse_response` and masquerade as an unparseable response. Like
   `UnparseableResponseError`, the exception carries only length metadata
   in its message and the reported usage in `exc.usage`. The Claude
   provider's cap is 16384 tokens (`_MAX_TOKENS`, `claude.py`): Sonnet 5 /
   Opus 5 run adaptive thinking by default and thinking tokens count
   against `max_tokens`, so the previous 4096 cap starved real answers
   mid-JSON (every failed production run on 2026-08-22 settled at exactly
   4096 output tokens). Legacy Claude 3.x models — still selectable via
   `list_models()` — reject `max_tokens` above their output limits, so
   `_max_tokens_for` keeps them on their original caps (4096 for
   `claude-3-*`, 8192 for `claude-3-5-*`); they don't think by default,
   so those caps are also sufficient. The Bedrock provider sets no
   explicit cap (its backend default applies) but detects the same
   `stopReason`.
2. **Anchor** (`anchoring.py`): LLM-reported offsets are unreliable, so each finding is
   located by its verbatim quote — exact match, then whitespace-tolerant match, then a
   fuzzy sliding-window match (difflib, ratio ≥ 0.8 with edge refinement). Ambiguous
   quotes are disambiguated by the LLM-provided `context_before`. **Findings whose quote
   cannot be anchored are discarded** — this is what makes LLM spans trustworthy.
3. **Split advice** (`vetting.py#split_advice`, before any vetting): models sometimes
   disguise advice as a replacement, wrapping it in parentheses ("(Consider moving this
   sentence…)"). A candidate fully wrapped in `(...)` or `（…）` is reclassified as
   advice (one wrapper layer stripped) instead of a suggestion — order preserved,
   everything else passed through unchanged. This runs at both LLM surfaces: check-time
   (`LLMChecker.check()`, feeding `Finding.advice`) and the on-demand suggestions
   endpoint (feeding `SuggestionResponse.advice`). Advice is never spell-gated, never
   counted as `rejected`, and never held back — it was never a candidate for the apply
   path to begin with. All three prompt templates (`prompts.py`) additionally instruct
   the model not to disguise advice as a replacement in the first place; the paren
   convention is the deterministic backstop for when it does anyway.
4. **Vet** (`vetting.py`, when `vet_suggestions` is on): suggested fixes pass sanity
   filters (non-empty, not identical, length ratio 0.25–4, no stray JSON debris) and a
   spell gate — words unknown to pyspellchecker's frequency list *and* not whitelisted
   by the document itself are rejected; optional Hunspell dictionaries (spylls) make the
   gate morphology-aware so inflections and German compounds survive. A bad fix never
   invalidates the diagnosis: only the suggestion is dropped. Word-level spelling is
   skipped for ja/zh.

The on-demand suggestions endpoint (`POST /api/suggestions`) additionally runs a
**rule re-check** (`vet_suggestions`, stage 4): the candidate is spliced into the text
and rejected if it introduces new rule findings or fails to resolve the rule it
addresses. Scope `span` produces drop-in replacements; scope `sentence` expands the span
to whole sentences (`expand_to_sentences`) and asks for full rewrites.

Not every reject is thrown away silently. Spell-gate rejects and rule-recheck rejects
are **revealable**: `vet_candidates`/`vet_suggestions` collect them as
`HeldBackCandidate` entries (`reason_kind` `"spelling"` with the offending `words`, or
`"rules"` with the `rule_ids` the candidate still triggers or fails to resolve).
Sanity-filter rejects (the first filter inside the vet stage) are never revealable — they're malformed or
degenerate output, not a legitimate candidate a user might still want. `HeldBackCandidate`
travels on `VetResult.held_back` alongside the existing `accepted`/`rejected` fields, and
the suggestions API (`api/suggestions.py`) maps it onto the response's
`SuggestionResponse.held_back: list[HeldBackSuggestion]`, so an all-vetoed response (empty
`suggestions`, `rejected > 0`) still gives the client something to show on request instead
of a dead end.

## Checking profiles

A **profile** bundles language-specific checking presets: rule selection
(`categories_off` + `rule_exceptions`), the use-case packs it enables
(`packs_on`, JSON-encoded list of pack slugs), terminology `domain_ids`, an LLM
provider/model or quality tier, free-form `llm_instructions`, and an `example_text`
for the editor's Load-example button. `packs_on` flows unmodified from
`ProfileCreate`/`ProfileUpdate` through the store into `RuleConfig.packs_on`
when a check runs (see Rule engine below); fresh seeds default it to `[]`.

- **Storage** (`app/services/profiles.py`): a `profiles` table (JSON-encoded list
  columns, nullable `owner_id` as of M3 — see below) beside the terminology tables,
  plus `profile_seed_markers` so seeding runs once per language and deleted example
  profiles stay deleted across restarts. `packs_on` is its own `TEXT NOT NULL DEFAULT
  '[]'` column (JSON-encoded list, like `categories_off`/`rule_exceptions`) — the
  profile's rule configuration was never a single JSON blob, so adding pack support
  meant adding a column, not reshaping one. `packs_on`, (earlier) `llm_tier`, and (M3)
  `owner_id` are all added to existing on-disk databases with a startup `PRAGMA
  table_info(profiles)` check plus `ALTER TABLE ... ADD COLUMN` when missing, so
  upgrading in place needs no manual migration step.

  **Ownership** (M3): `owner_id INTEGER` — `NULL` for a **global** profile (visible to
  and, per [Ownership](#ownership) below, mutable only by an admin) or a caller's
  `users.id` for a private one. `Profile.is_global` is a `computed_field` (`owner_id is
  None`) — the raw `owner_id` never reaches an API response (`exclude=True` on the
  field); callers only ever see the derived boolean. **One-shot backfill**, run once
  when `owner_id` is first added to an existing database: every `is_standard=1` row and
  every row whose `(language, name)` matches a name in `SEED_EXAMPLE_NAMES` *and* whose
  language already has a `profile_seed_markers` row becomes global (`owner_id` stays
  `NULL`, since `ALTER TABLE ... ADD COLUMN` with no `DEFAULT` leaves existing rows
  `NULL`); every other pre-existing row is explicitly set to `owner_id = 1` (the admin,
  by migration-time convention — see [Ownership](#ownership) for why this is safe).
  This runs exactly once, guarded by the same `"owner_id" not in columns` check that
  gates the `ALTER TABLE`: a later rename onto a seed name must never re-globalize an
  already-private row. **Guarded rebuild**: the legacy `UNIQUE(language, name)`
  table-level constraint enforced global cross-owner uniqueness, which is wrong once
  names are meaningful per-owner — SQLite cannot drop a table-level constraint without
  a rebuild, so `_migrate()` detects `"UNIQUE" in sql.upper()` against the stored DDL
  and, if present, creates `profiles_new` from the column-listed `_SCHEMA_TABLE`, copies
  every row across, drops the old table, and renames the new one in — the same
  create-copy-drop-rename shape `folders` uses (above). In place of the single dropped
  constraint, two **partial** unique indexes are created (SQLite treats every `NULL` as
  distinct from every other `NULL`, so one composite index covering both global and
  per-owner rows would never actually enforce global-name uniqueness):
  `idx_profiles_owner_lang_name` — `UNIQUE(owner_id, language, name COLLATE NOCASE)
  WHERE owner_id IS NOT NULL` — and `idx_profiles_global_lang_name` — `UNIQUE(language,
  name COLLATE NOCASE) WHERE owner_id IS NULL`. Each is preceded by a duplicate
  pre-scan (`GROUP BY … , lower(name) HAVING count(*) > 1`, partitioned the same way as
  the index it guards); if the scan finds any collision in that partition, the index is
  **skipped** and the collision logged as a warning instead of crashing startup — the
  same skip-with-warning pattern `folders`/`domains` use, since a pre-existing database
  offers no general guarantee that no two rows in a partition already share a
  case-insensitive name.
- **`llm_tier` column** (nullable): the profile's quality tier
  (`quality|balanced|cheap|local`), an alternative to pinning `llm_provider`/
  `llm_model`. Precedence when a profile is applied: pin wins over tier wins over "no
  opinion" — a set `llm_provider` always wins regardless of `llm_tier`; with
  `llm_provider` NULL, a set `llm_tier` selects tier mode; with both NULL, the header's
  LLM settings are left as they are (today's null-provider semantics, so existing rows
  keep behaving identically — no data migration). Fresh seeds (Standard, Marketing,
  Technical Documentation) set `llm_tier="balanced"` with `llm_provider`/`llm_model`
  NULL.
- **Seeding** (`app/services/seed_profiles.py`): every language gets a **Standard**
  profile (all rules on, defaults from config, example text from `backend/demos/`);
  every language additionally gets localized *Marketing*, *Technical Documentation*,
  and *Blog* example profiles when `seed_example_profiles` is on. Seeding is collision-safe: a
  user-created profile with the same name never crashes startup.
- **API semantics** (`app/api/profiles.py`): full CRUD plus `POST
  /api/profiles/{id}/reset`, all owner-scoped (`ProfileStore` methods take `owner_id`
  and the query itself is `WHERE owner_id IS NULL OR owner_id = ?`, so a global profile
  is visible to everyone and a private one only to its owner — a foreign private
  profile id 404s exactly like a nonexistent one, never 403; see
  [Ownership](#ownership)). The Standard profile is editable but cannot be renamed or
  deleted; only Standard can be reset to seed defaults. **Two independent guards can
  both refuse a mutation, and their status codes differ on purpose** (adjudicated
  against spec §7.2 after an earlier plan draft assumed a flat 409 for every caller):
  a **non-admin** touching *any* global row — Standard or not — is refused **403**
  ("Only admins can change built-in items", `GlobalReadOnlyError` mapped by the router)
  before the Standard-specific rule is even consulted; an **admin**, who is allowed to
  mutate global rows in general, hits the Standard-specific **409** ("The Standard
  profile cannot be renamed"/"…deleted"/"Only the Standard profile can be reset") — a
  business rule about *this one profile*, not an authorization boundary. The router
  checks 403 before 409 in `update`/`delete` (`app/api/profiles.py`) precisely so a
  non-admin's rejection reads as "you can't touch built-ins," never as "renaming
  Standard specifically is forbidden," which would leak that the row is Standard to a
  caller who was never going to be allowed to touch it regardless. Responses are
  **pruned**: rule ids that no longer exist for the language and deleted domain ids
  are filtered out, so stale references never reach clients. Pruning is existence-only,
  not owner-scoped: if an admin points a *global* profile at one of their own *private*
  domains, every other viewer of that profile still sees the domain's bare integer id in
  `domain_ids` — never its name, terms, or findings, since the checker and every
  copy-forward path re-derive domain content from the caller's own domain list, never
  from the profile's raw ids. Adjudicated as acceptable: per-viewer pruning of a shared
  global profile's `domain_ids` would add real complexity for exposure limited to an
  opaque integer. `llm_tier` is one of the
  four tier ids or `null` on both `POST` and `PUT`; `ProfileCreate` defaults it to
  `null` when omitted, while `ProfileUpdate` requires the field on every `PUT` (still
  nullable) since a full replacement should not leave it implicit.

## Documents

Documents give each piece of writing its own persisted text, check-state snapshot, and
per-document settings — the multi-document upgrade from the earlier single-buffer model.
`owner_id` (`INTEGER NOT NULL DEFAULT 1` — the column, and its default, predate M3 and are
unchanged in the DDL) is the caller's `users.id`: every store method (`list_documents`,
`get_document`, `update_document`, …) now takes and enforces `owner_id`, so one account's
documents are simply absent from another's queries — see [Ownership](#ownership) below.
The `DEFAULT 1` was always inert for scoping purposes (this section used to describe it as
a placeholder for "a future multi-user mode"): every write path has always supplied
`owner_id` explicitly (`create_document` requires it as a keyword-only argument, dropped
from the pydantic model's own `= 1` default at the same time), so the column default never
actually determined a row's owner — it only matters as a defensive fallback for a
hand-written `INSERT` that forgot the column. What M3 changed is that `owner_id` is finally
*enforced*: pre-M3 code accepted the column but never scoped a query by it, so every
document was visible to every logged-in caller regardless of whose id was stored.

All six stores (`terminology/`, `profiles.py`, `documents.py`,
`folders.py`, `users.py`, `usage.py` under `app/services/`) hold a `Database` (the
`app/services/db/` seam, spec: docs/superpowers/specs/2026-08-16-b15-postgres-backend-
design.md) instead of a bare `db_path`. The contract lives in `db/__init__.py`: qmark
(`?`) placeholders, rows with both mapping and positional access (the `Row` protocol,
satisfied by `sqlite3.Row` on SQLite and a small dual-access row on Postgres), a
dialect-agnostic `UniqueViolationError` for any violated UNIQUE constraint, and two
ways to get a connection — `connect()`, a transaction-wrapping context manager
(commit on clean exit, rollback on exception, connection always closed/released
afterward) that every store uses for its ordinary read/write methods, and
`raw_connect()`, a connection whose transaction the *caller* manages
(`commit()`/`rollback()`, closed in a `finally`), needed only by
`UsageStore.reserve_llm_run` (see [The reservation transaction](#the-reservation-transaction)
below). `db/__init__.py` also keeps `migrate_columns()` (adds any
missing `(name, declaration)` columns via `table_columns()` — SQLite's
`PRAGMA table_info`, or an `information_schema.columns` query scoped to
`current_schema()` on Postgres — plus `ALTER TABLE ... ADD COLUMN`), the same
idempotent phased-in-column pattern used for things like `documents.folder_id` and
`profiles.packs_on`/`llm_tier`. `app/services/db/sqlite.py` (`SqliteDatabase`) and
`app/services/db/postgres.py` (`PostgresDatabase`, B15 PR2) are the two
implementations of the contract; a store never knows which one it holds.

**Choosing and connecting** (`create_database` in `db/__init__.py`, called once from
`main.py`'s app factory): `settings.database.backend` (`sqlite`, the default, or
`postgres`) picks the implementation. `sqlite` builds `SqliteDatabase(settings.db_path,
timeout=...)` as before. `postgres` reads the DSN from the `FW_DATABASE_URL`
environment variable only — never from `config.yaml` or any other settings source,
since a DSN carries a password and config files get logged/committed — and raises a
`RuntimeError` naming the variable (never its value) if it is unset or blank; a
`FW_DATABASE_URL` left set while `backend` is still `sqlite` is a no-op, logged as a
warning so a half-finished cutover is visible instead of silently ignored.
`app/services/db/postgres.py` is imported lazily inside `create_database`'s
`postgres` branch, so a SQLite deployment never imports `psycopg`.

**`database.manage_schema`** (default `true`, B36) gates the DDL every store
constructor otherwise runs: `false` skips it and calls `db/__init__.py`'s
`verify_schema` instead — a read-only check (works under a DML-only role)
that every required table and migrated column exists, raising with the
`init-db` remedy named in the error if not. The `init-db` manage subcommand
(`app.schema.init_stores`) is the other side of that gate: it constructs
every store with schema management forced on, so it always takes the DDL
path regardless of `manage_schema`, under whatever DSN `FW_DATABASE_URL`
provides at the time — the admin role, in the intended least-privilege
deployment (`fabwriting_app`'s role and grants live in
`supabase/migrations/`, not in application code). **Verification-scope
caveat:** `verify_schema` checks tables and columns only, not indexes — the
folder/profile partial unique indexes (`idx_folders_owner_name`,
`idx_profiles_owner_lang_name`, `idx_profiles_global_lang_name`) are created
solely by the DDL path, so an index-only schema change still requires
running `init-db` and gets no startup failure if that step is skipped.
`init-db` assumes additive DDL, under which the previous release keeps
serving while it runs. The terminology concept model is the exception: its
migration renames `terms`, which the previous release reads, so the app is
stopped first (upgrade note in [fly-deployment.md](fly-deployment.md#3-updating)).
A store start that refuses the data (both `terms` and `terms_legacy` exist,
or a row that cannot be converted) makes `init-db` print the message and return 1.

**The Postgres pool** (`PostgresDatabase`, wrapping `psycopg_pool.ConnectionPool`) is
fixed-size, 1–5 connections, with no config knobs: a syntactically malformed DSN is
rejected by `conninfo_to_dict` before the pool is ever constructed, naming only
`FW_DATABASE_URL` (#110) — the pool's own logger would otherwise echo the raw string,
password included. For a well-formed but wrong DSN (bad credentials, unreachable host),
`open=True` alone does not connect eagerly (that would only surface as a `PoolTimeout`
on first checkout), so the constructor also calls `pool.wait(timeout=30.0)` to force one
connection at boot — fail loudly with the pool's own host/port diagnostics (never the password field — though a secret mangled into the host or port field of a valid-syntax DSN can still appear in libpq's connect-time diagnostics; tracked as a follow-up) rather than fail on the first request. `Database.close()` closes the pool; the app lifespan calls
it unconditionally on shutdown (a no-op for `SqliteDatabase`). The fixed 1–5 sizing
sits beneath FastAPI's own ~40-thread pool for synchronous (`def`) route handlers —
under a burst of concurrent requests, threads queue on pool checkout rather than each
opening its own connection; an accepted consequence of not exposing pool-size knobs,
not a bug.

**Dialect translation.** `PostgresConnection.execute()` rewrites qmark placeholders to
psycopg's `%s` textually before executing (safe because the contract forbids a literal
`?` or `%` outside a placeholder in any store's SQL) and maps
`psycopg.errors.UniqueViolation` to the seam's `UniqueViolationError`; every other
error propagates as the driver raised it. Rows come back through a small `_DualRow`
(mapping *and* positional access, mirroring `sqlite3.Row`) built from the cursor's
column names. `executescript()` renders the one DDL construct with no common spelling
— the canonical `INTEGER PRIMARY KEY AUTOINCREMENT` becomes `BIGINT GENERATED BY
DEFAULT AS IDENTITY PRIMARY KEY` (`BY DEFAULT`, not `ALWAYS`, so PR3's import tool can
insert explicit ids) — before executing the same `_SCHEMA` string SQLite runs
unmodified.

**Serialization and isolation.** SQLite's single-writer file gives `reserve_llm_run`
(below) its TOCTOU-safety for free — the `INSERT` takes the write lock before any
`COUNT` runs. Postgres has no such global lock, so on that dialect the reservation
transaction opens with `SELECT pg_advisory_xact_lock(...)` on a fixed 64-bit key
before the insert: without it, two concurrent reservations could each read the
pre-insert counts, both see room under a window budget, and both commit — a classic
write-skew race that Postgres's default READ COMMITTED isolation does not prevent by
itself. `credits_used()` (the `/me` usage payload's source) has the opposite problem:
it is read-only, but sums several windows in a loop, and Postgres's READ COMMITTED
takes a fresh snapshot per statement, so a reservation or settlement committing
mid-loop could mix ledger snapshots across windows. SQLite closes that gap with an
explicit `BEGIN`; Postgres instead runs the loop under `SET TRANSACTION ISOLATION
LEVEL REPEATABLE READ`, pinning every window's sum to one snapshot.

**Accepted latency residual** (spec Decision 5): stores stay synchronous on both
dialects — no async rewrite, no SQLAlchemy. CRUD routes are already threadpooled
`def` handlers, but a handful of `async def` call sites (auth, the LLM gate) call into
a store directly, so in `postgres` mode they block the event loop for the duration of
a pooled same-region query (roughly 1–2 ms). This is a documented, accepted residual,
not an oversight; `anyio.to_thread` is the follow-up lever if hosted latency proves
worse in practice.

**Collation residual** (spec §R2 residual): a plain `ORDER BY name` or `ORDER BY
preferred` clause collates BINARY on SQLite but by the database's locale on
Postgres, so the two backends can order otherwise-tied rows (e.g. differing only
in case) differently; the parametrized store tests avoid asserting cross-case
order through those clauses.

**Local testing against Postgres.** `FW_TEST_DATABASE_URL` (distinct from the app's
own `FW_DATABASE_URL`) points pytest's Postgres-parametrized tests at a disposable
server — the CI service container, or a local `supabase start` stack's Postgres port
(`54322`). Unset, those tests skip, keeping the default `uv run pytest` gate SQLite-
only, Docker- and network-free. Each test that needs one gets its own throwaway schema
(`CREATE SCHEMA "fw_test_<uuid>"`, `search_path` pointed at it via the DSN's `options`
query param, dropped on teardown) rather than sharing a database across tests — real
isolation at the cost of hundreds of create/drop cycles across the parametrized test
files, an accepted trade for tests that can't see each other's rows.

This PR (B15 PR1) also unified three things that used to vary store-by-store:
every `INSERT` that needs the new row's id uses `RETURNING id` instead of a
follow-up `SELECT`/`lastrowid`; every "insert or ignore" write uses
`ON CONFLICT DO NOTHING` instead of `INSERT OR IGNORE`; and every case-insensitive
comparison or index uses `LOWER()` — on both sides of a lookup (`LOWER(email) =
LOWER(?)`) and inside expression indexes (`ON folders(owner_id, LOWER(name))`) —
in place of the `COLLATE NOCASE` column constraint `users.py` used to carry (see the
rationale comments in `app/services/users.py` for why `LOWER()` and `NOCASE` agree
on every existing row).

- **Storage** (`app/services/documents.py`): a single `documents` table — `id`, `owner_id`,
  `name`, `name_source` (`fallback|llm|user`), `text`, `language`, `profile_id`,
  `domain_ids` (JSON list), `llm_provider`/`llm_model`/`llm_tier`/`llm_auto` (the same
  per-document LLM settings the header exposes), `last_findings` (JSON list) and
  `scorecard` (JSON object or `NULL`) — the check-state snapshot travels with the text
  so a reload restores findings without re-checking — `revision`, `created_at`,
  `edited_at`, `checked_at` (nullable), `updated_at`, and `folder_id` (nullable
  `INTEGER`, no `FOREIGN KEY` — see [Folders](#folders) below).

- **The three-timestamp model.** `created_at` never changes after insert. The other two
  split what used to be a single `updated_at`-drives-everything model into two distinct
  questions, because a check-triggered save and an actual edit are not the same event
  for recency purposes:

  | Column | Bumped by | Meaning | Nullable |
  |---|---|---|---|
  | `edited_at` | `update_document` **only when** the `text` or `name` actually changed | "when did the writer last change this document" — **this is what sidebar ordering rides** | no |
  | `checked_at` | `update_document` **only when** the update carries `last_findings` and/or `scorecard` | "when was this document's check state last written" — display/diagnostic only, not an ordering key | yes (`NULL` until the first check-save) |
  | `updated_at` | every `update_document`/`set_name`/`set_folder` write, unconditionally | technical "last row write" bookkeeping timestamp; not used for ordering or display | no |

  `update_document` computes both conditionally in one pass: `text_changed = "text" in
  fields and fields["text"] != current.text`, `name_changed` likewise for `name`;
  `edited_at` becomes `now` if either is true, else it carries the current value forward
  unchanged. `checked_at` becomes `now` if the update includes `last_findings` and/or
  `scorecard` (a "carries check state" write — this is what an autosave triggered purely
  by the fast/LLM check-and-save cycle looks like when the user hasn't typed), else it
  too carries forward unchanged. Both bumps can fire on the same `PUT` (a save that both
  changed the text and carries fresh findings bumps both) — they are independent
  conditions on the same write, not mutually exclusive branches. `set_name(id, name,
  name_source)` and `set_folder(id, folder_id)` **never bump `edited_at` or
  `checked_at`** — like their pre-existing `revision`-skipping behavior (below), a
  server-side rename or a sidebar move is not the writer editing the document's content,
  so neither should touch the timestamp that drives "most recently edited." They still
  bump `updated_at` unconditionally, since a row write happened.

  **Practical effect**: a background check-and-save (autosave firing after the fast
  check's findings/scorecard land, with the writer not having typed anything else)
  bumps `revision` and `checked_at` but leaves `edited_at` untouched — so it does **not**
  reorder the sidebar and does **not** change the relative time shown next to the
  document. Only the writer actually changing the text (or an explicit rename) moves a
  document to the top.

- **`DocumentStore`** (same module) is the optimistic-locking guard: `update_document(id,
  base_revision, **fields)` applies a `WHERE id = ? AND revision = ?` conditional update
  that also bumps `revision`, `updated_at`, and (conditionally, per the table above)
  `edited_at`/`checked_at`; a `rowcount == 0` means the document either moved past
  `base_revision` (raises `RevisionConflictError(current_revision)`, → HTTP 409) or no
  longer exists (`None`, → 404). `set_name(id, name, name_source)` is the one deliberate
  exception: it updates `name`/`name_source`/`updated_at` **without** touching
  `revision` (and, per the three-timestamp model above, without touching `edited_at` or
  `checked_at` either), so a server-side rename (auto-titling, see below) can never
  invalidate a client's in-flight autosave by moving the revision out from under it.
  `list_documents()` returns the lighter `DocumentSummary` (`id`, `name`, `language`,
  `folder_id`, `created_at`, `edited_at`, `checked_at`, `updated_at` — no `revision`, no
  content) ordered **`edited_at DESC, id DESC`** (most-recently-*edited* first, ties
  broken by highest id first — id-descending as a stable, deterministic tiebreak when
  two documents share a same-second `edited_at`), for the sidebar; the full `Document`
  (content, settings, `revision`) is only fetched per-document via `GET
  /api/documents/{id}`.

- **Migration seeding**: `edited_at`/`checked_at` are added to existing on-disk databases
  the same idempotent way as other phased-in columns (`folder_id`, `profiles.packs_on`/
  `llm_tier` — see [Checking profiles](#checking-profiles)): a startup `PRAGMA
  table_info(documents)` check plus `ALTER TABLE ... ADD COLUMN` when missing. On first
  add, existing rows are backfilled with `UPDATE documents SET edited_at = updated_at`
  and `UPDATE documents SET checked_at = updated_at` — so pre-migration documents keep
  their prior `updated_at`-based ordering as a reasonable starting point (a document that
  hasn't been touched since the migration doesn't jump to "never checked"), and every
  subsequent write then follows the new conditional-bump rules above.
- **API** (`app/api/documents.py`, `/api/documents` prefix):

  | Endpoint | Purpose |
  |---|---|
  | `GET /api/documents` | list summaries (sidebar) |
  | `POST /api/documents` | create (`name`, `language`, optional seed `text`/settings/findings/scorecard); `name_source` defaults to `fallback`, `llm` is server-assigned only — a client cannot claim it |
  | `GET /api/documents/{id}` | full document incl. `revision` |
  | `PUT /api/documents/{id}` | revision-guarded update of any of `name`/`content` (`text`+`findings`+`scorecard`, always written together so findings can never describe different text than they were computed against)/`settings`; a body `name` also stamps `name_source="user"` |
  | `DELETE /api/documents/{id}` | remove |
  | `POST /api/documents/{id}/generate-name` | auto-title (below) |

  `PUT` requires `revision` in the body and maps a `RevisionConflictError` to 409 with the
  current server revision in the message, so the client can decide how to reconcile
  (see the frontend's recovered-copy flow in `docs/frontend-architecture.md`).
- **Auto-naming** (`generate_name` in `app/api/documents.py` + `app/services/naming.py`):
  a no-op once a document has ever been titled or user-renamed (`name_source != "fallback"`
  short-circuits immediately — "Untitled" documents are the only ones eligible). Otherwise
  it resolves the **cheap tier** for the document's language from
  `settings.routing.languages[language]["cheap"]`, builds a title prompt
  (`build_title_prompt`), and asks that provider for one line. Any failure (missing tier
  entry, empty text, provider error) is swallowed silently and falls through to the
  fallback — auto-titling must never surface an error to the user. A usable LLM reply is
  cleaned by `clean_title()` (first line, whitespace-collapsed, surrounding
  quotes/guillemets/corner-brackets and trailing punctuation stripped, capped at 80 chars)
  and saved via `set_name(..., "llm")`. If the LLM path produced nothing (or text is
  empty), `fallback_name()` takes the first six words of the text (capped at 40 characters
  to bound spaceless CJK) and saves that via `set_name(..., "fallback")`; empty text keeps
  the localized "Untitled" name entirely (no `set_name` call). Either path uses `set_name`,
  never `update_document`, so auto-titling never bumps `revision` or risks a 409 against a
  concurrent autosave.

## Folders

Folders group documents for organization and, as of phase 3, carry optional per-folder
defaults applied when a document is created inside them. Deleting a folder never
deletes what it contains.

- **Storage** (`app/services/folders.py`): a single `folders` table — `id`, `owner_id`
  (`INTEGER NOT NULL`, the caller's `users.id`), `name`, `created_at`, plus seven nullable
  defaults columns added by phase 3 (below). `FolderStore` is deliberately simpler than
  `DocumentStore`: no revision, no optimistic locking — a folder is just a named bucket,
  scoped by owner, so the only invariant worth enforcing is **unique names per owner**,
  case-insensitively (a `sqlite3.IntegrityError` from the unique index on
  `create_folder`/`rename_folder` is caught and re-raised as `ValueError`, which the API
  layer maps to 409). `list_folders()` orders case-insensitively by name (`COLLATE
  NOCASE`) then `id`, so the sidebar's alphabetical folder list needs no client-side sort
  for the initial fetch (the frontend still re-sorts locally after mutations — see
  `docs/frontend-architecture.md`).

  **M3's guarded rebuild.** The pre-M3 table carried an inline `UNIQUE` on `name`
  (case-sensitive, so `"Blog"` and `"blog"` could already coexist as two folders) and
  `owner_id INTEGER NOT NULL DEFAULT 1` — both wrong once folders are per-user: global
  uniqueness on `name` would block two different owners from both naming a folder
  "Notes", and a silent `DEFAULT 1` would let an `INSERT` that forgot `owner_id` file
  under the admin instead of failing loudly. SQLite cannot drop an inline `UNIQUE` or a
  column default without rebuilding the table, so `_migrate()` detects either
  (`"UNIQUE" in sql.upper() or "DEFAULT 1" in sql` against `sqlite_master`'s stored DDL)
  and, if present, creates a `folders_new` table from the current `_SCHEMA` (which has
  neither), copies every row across explicitly by column list, drops the old table, and
  renames the new one into place — the same
  create-copy-drop-rename shape [Checking profiles](#checking-profiles) above uses for
  the analogous `profiles` rebuild. Row count and content are preserved exactly; only the
  DDL changes. After the rebuild (or immediately, on a database that already lacks both),
  `_migrate()` creates `idx_folders_owner_name` — `UNIQUE(owner_id, name COLLATE
  NOCASE)` — replacing the old global `UNIQUE(name)` with a per-owner, case-insensitive
  one. As with the profiles indexes above, a duplicate pre-scan
  (`GROUP BY owner_id, lower(name) HAVING count(*) > 1`) guards the `CREATE UNIQUE INDEX`:
  if any owner already has case-duplicate folder names (impossible on a fresh migration
  from a single-owner DB, since the old index was already unique-per-name globally, but
  guarded defensively the same way domains/profiles are), the index is skipped and a
  warning logged instead of crashing startup.
- **Lossless delete** (`delete_folder`): removing a folder and detaching its documents
  happen in the same transaction — `UPDATE documents SET folder_id = NULL WHERE folder_id
  = ?` runs before the `DELETE FROM folders`, both under the store's single `_connect()`
  context manager (commit-or-rollback as one unit). A folder's documents are never
  cascade-deleted; they always survive as ungrouped. `delete_folder` returns whether a row
  was actually removed, so the API can 404 a repeat delete of the same id.
- **API** (`app/api/folders.py`, `/api/folders` prefix):

  | Endpoint | Purpose |
  |---|---|
  | `GET /api/folders` | list all folders, name-sorted, defaults pruned at read time (below) |
  | `POST /api/folders` | create (`name`); 422 on empty/oversized (>100 chars) name, 409 on a name collision; new folders start with all seven defaults `NULL` |
  | `PUT /api/folders/{id}` | rename; same 422/409 validation, 404 if the folder doesn't exist |
  | `PUT /api/folders/{id}/defaults` | full-replace the seven defaults (below); 422 validation matrix, 404 if the folder doesn't exist |
  | `DELETE /api/folders/{id}` | delete (204); members drop to ungrouped in the same transaction; 404 if already gone |

  Name validation (`_validated_name`: strip, then reject empty or >100 chars) is shared
  by create and rename so both endpoints reject the same inputs the same way.
  `rename_folder` and `set_folder_defaults` now route their responses through the same
  `_pruned` read-time helper `list_folders` already used (below), so a renamed folder or
  a folder whose defaults were just updated never echoes back a dangling
  `default_profile_id`/`default_domain_ids` reference either — the three folder-mutating
  endpoints and the list endpoint all show the identical pruned view.

`app/api/validation.py`'s `validate_name(raw, *, message, max_len=None)` is the one
shared name guard behind all of this: strip, reject empty with the caller-supplied
per-entity message (so existing 422 texts like "Document name must not be empty" /
"Profile name must not be empty" / "Folder name must not be empty" stay
byte-identical), and optionally enforce a max
length (folders' 100-char cap; documents and profiles pass no `max_len`). It backs name
validation in `app/api/documents.py`, `app/api/profiles.py`, `app/api/folders.py`
(`_validated_name`, above) — one validator instead of three near-duplicate
strip-and-check blocks.

### Per-folder defaults

Phase 3 gives each folder optional default settings — language, profile, domains, LLM
provider/model/tier, and the auto-flag — applied to documents created inside it, mirroring
the same fields `documents` itself stores (typed nullable columns, not a JSON blob).

- **Schema and migration**: `FolderStore._migrate()` is the idempotent hook phase 2
  reserved for this — the same `PRAGMA table_info(folders)`-then-`ALTER TABLE ... ADD
  COLUMN` guard used for `documents.folder_id` and `profiles.packs_on`/`llm_tier` (see
  [Documents](#documents) and [Checking profiles](#checking-profiles)), so it's safe to
  run against a pre-phase-3 database and a no-op on repeated startup. It adds
  `default_language TEXT`, `default_profile_id INTEGER`, `default_domain_ids TEXT` (JSON
  array or `NULL`), `default_llm_provider TEXT`, `default_llm_model TEXT`,
  `default_llm_tier TEXT`, `default_llm_auto INTEGER` (tri-state: `NULL`/`0`/`1`). `NULL`
  means "no default for this field" on every column; `default_domain_ids` additionally
  distinguishes `NULL` (unset) from the JSON-encoded `[]` (a *set* default of "no
  domains") — the same NULL-vs-empty-list distinction matters throughout the apply and
  pruning logic below.
- **Models**: `FolderDefaults` (a `BaseModel` with all seven fields, each optional) holds
  just the defaults; `Folder(FolderDefaults)` inherits from it and adds `id`, `owner_id`,
  `name`, `created_at` — so every `Folder` response already carries the defaults fields
  with no separate nested object, and `set_defaults` can accept a bare `FolderDefaults`
  without the row's identity fields.
- **`set_defaults(folder_id, defaults)`** is a **full replace, not a merge**: the `UPDATE`
  statement writes all seven columns from the given `FolderDefaults` unconditionally
  (encoding the language as its `.value`, domain ids via `json.dumps`, the auto-flag via
  `int()`/`None`), so clearing a single field means the caller must resend the rest of the
  current state unchanged — same contract as `documents`' settings update, not a partial
  PATCH. Returns `None` for an unknown `folder_id` (checked via `get_folder` first) so the
  API can 404.
- **`PUT /api/folders/{id}/defaults`** (`FolderDefaultsPayload`, mirroring
  `FolderDefaults` field-for-field) validates before writing, 422 with a detail message
  on any of:
  - `default_profile_id` set while `default_language` is `None` — the invariant *profile
    default ⇒ language default* is enforced here as well as by the UI (the dialog disables
    the profile selector until a language is chosen, but the API doesn't trust that alone);
  - `default_profile_id` set to an id that doesn't resolve via `profile_store.get_profile`;
  - that profile resolving but belonging to a different language than `default_language`
    (a profile default must be usable the moment the folder's language default is
    applied);
  - any id in `default_domain_ids` not present in `terminology_store.list_domains()`.

  404 if the folder itself doesn't exist (checked by `set_defaults` returning `None`).
  Folder create/rename/delete are otherwise untouched by phase 3 — `create_folder` still
  starts every new folder with all seven defaults `NULL`.
- **Read-time pruning** (`_pruned`, `app/api/folders.py`): `GET /api/folders` maps every
  folder through the same dead-reference philosophy as the documents `GET` pruning (see
  [Documents](#documents)) — if `default_profile_id` no longer resolves to an existing
  profile, it's omitted from the *response* (`model_copy(update=...)`), while the language
  default is left in place; any ids in `default_domain_ids` that no longer resolve to a
  known domain are dropped from the returned list. Critically, **the database row is never
  written** by pruning — only the read-time view changes, so a profile or domain restored
  under the same id later would make the original default reappear (this is deliberate:
  pruning is a display/apply-time filter, not a destructive edit the user never asked for).
  Because pruning happens in `GET /api/folders`, the frontend's document-creation overlay
  (`applyFolderDefaults`, see `docs/frontend-architecture.md#documents`) never has to
  re-derive or duplicate this logic — it only ever sees already-pruned folder objects.

### Documents carry a folder

`documents.folder_id` (nullable `INTEGER`, added via the same idempotent
`ALTER TABLE ... ADD COLUMN` pattern used for other phased-in columns — see
[Checking profiles](#checking-profiles) for the precedent) is the only schema change
folders made to the documents table. `POST /api/documents` accepts an optional
`folder_id`, validated against the folder store (422 `"Unknown folder"` if it doesn't
resolve) before the document is created directly inside that folder — this is what
lets the sidebar's "New document here" skip a separate move call.

**`POST /api/documents/{id}/move`** (`MoveRequest{folder_id: int | None}`) is the
one dedicated mutation: it re-validates the target folder (same 422 as create) and
calls `DocumentStore.set_folder(id, folder_id)`, then 404s if the document itself
doesn't exist. `set_folder` updates `folder_id` and `updated_at` only — **it never
touches `revision`**, for exactly the reason `set_name` doesn't (see
[Documents](#documents) above): moving a document between folders is a sidebar
action wholly outside the editor's autosave lifecycle, and bumping `revision` would
risk 409-ing an in-flight `PUT` from a client mid-edit over content that the move
never touched. Last move wins (no optimistic lock) — the same trade-off `set_name`
already makes, since a folder assignment race is much lower-stakes than a lost edit.

**Phase 3**: the per-folder defaults described above land exactly the way this section
predicted — additive nullable columns via `_migrate`, `Folder` still the same response
shape (never a bare dict, never a nested sub-object beyond `FolderDefaults` inheritance).
Applying those defaults on creation is entirely a frontend concern (`applyFolderDefaults`
in `src/documents/documents.ts`, see `docs/frontend-architecture.md#documents`) —
`POST /api/documents` itself is unchanged by phase 3; it still just accepts whatever
settings the client sends in the create payload, same as before defaults existed.

## Authentication and user accounts

Milestone 1 of the multi-user work added user accounts, local email/password
login, an admin user-management API, and an operator CLI, without
authenticating any existing endpoint. Milestone 2 closed that gap:
`documents`, `folders`, `checks`, `profiles`, `terminology`, `rules`,
`providers`, `routing`, `suggestions`, and `languages` all require a
logged-in caller, and the frontend ships with the login gate, the bearer
transport, and the account menu needed to satisfy it (see
[frontend-architecture.md](frontend-architecture.md)). M2 answered *who can
call the API at all*, not *whose rows a given caller can see* — every
document, folder, profile, and terminology domain was still shared across
every account. **Milestone 3 (this one) is what scopes data to the caller
who created it** — see [Ownership](#ownership) below.

### Enforcement: router-level auth

`app/main.py#create_app` attaches `Depends(get_current_user)` at
**router-level inclusion**, not on individual endpoints:

```python
protected = [
    terminology_router, checks_router, languages_router, rules_router,
    providers_router, suggestions_router, documents_router,
    folders_router, profiles_router, routing_router,
]
for router in protected:
    app.include_router(router, dependencies=[Depends(get_current_user)])
app.include_router(auth_router)
app.include_router(admin_router)
```

`auth_router` is excluded from that loop because `POST /api/auth/login` must
stay public; its own two other endpoints (`GET /api/auth/me`, `POST
/api/auth/password`) declare `get_current_user` individually instead.
`admin_router` is excluded too — it already carries the strictly stronger
`require_admin` on itself (see below). Attaching the dependency at inclusion
rather than editing it into each of the ten router files means a router
added to `protected` later inherits enforcement by construction, and one
*not* added is a one-line diff to catch in review, rather than a
per-endpoint omission that has to be individually noticed.

`backend/tests/test_auth_enforcement.py` is the check that keeps this true:
it walks the app's actual route tree (`app.routes`, recursing through
FastAPI's internal `_IncludedRouter` wrapper) rather than a hand-maintained
endpoint list or the OpenAPI schema alone — the schema silently omits any
`include_in_schema=False` route, which is exactly the flag an
internal/ops/debug endpoint would carry if someone forgot to wire it up. The
test asserts every discovered `(path, method)` pair requires auth except a
`PUBLIC` allowlist of exactly `{("/api/health", "GET"), ("/api/auth/login",
"POST")}`, and separately asserts those two are actually reachable
anonymously (not just registered unauthenticated by omission).

### Users and the audit trail

`app/services/users.py` adds two SQLite tables via the same idempotent
`CREATE TABLE IF NOT EXISTS` pattern every other store uses: `users` (`id`,
`external_id` — the Supabase subject UUID in supabase mode, `UNIQUE`, `NULL`
in local mode — `email
UNIQUE COLLATE NOCASE`, `display_name`, `password_hash`, `tier` (a free-form
string, validated at the API layer rather than a DB `CHECK` — SQLite cannot
alter a `CHECK` without rebuilding the table, so a constraint would turn
"add a tier" into a migration), `is_admin`, `is_active`, `created_at`) and
`admin_audit` (`id`, `actor_id` nullable, `target_id`, `field`, `old_value`,
`new_value`, `created_at`) — one row per changed field, with `actor_id NULL`
marking an action taken by the operator CLI rather than through a web
session. `tier` is **not** a code-level `Literal`: as of M4, valid tier
names are whatever the deployment's `tiers:` config defines (see [Tiers and
LLM policy](#tiers-and-llm-policy) below) — `basic`/`premium` are only the
fallback names `app/api/admin.py#_known_tiers` accepts when no
`tiers:` block is configured at all, not a fixed enum baked into the schema
or the model.

`User` (the pydantic model every caller sees) never carries
`password_hash`, so no code path can leak it into an API response by
accident. Email lookups (`get_by_email`, `verify_credentials`) use `COLLATE
NOCASE`, and the `UNIQUE` constraint is declared the same way, so
`Alice@example.com` and `alice@example.com` are one account both at lookup
time and at the database's own duplicate check.

`verify_credentials` is where the timing-equalisation defense actually
meets the database: `check_password` (below) runs unconditionally, even
when no row matched, so an unknown email spends the same bcrypt time as a
wrong password on a real account. The method's own comment warns against
adding an early `if row is None: return None` — that would skip bcrypt for
unknown emails and reopen the account-enumeration timing oracle the generic
401 (below) is meant to close.

### `app/core/auth.py` — secrets, passwords, tokens

**Secret resolution** (`resolve_auth_secret`) is fail-closed: `FW_AUTH_SECRET`
must be at least 32 characters or startup raises `AuthConfigError`. The one
escape hatch is `auth.ephemeral_secret: true` (config-only, never an env
var), which generates a random per-process secret and logs a warning — every
token issued before a restart is worthless after it, so this is explicitly
"never outside development."

**Password hashing** (`hash_password`/`check_password`) wraps bcrypt with a
72-byte ceiling — bcrypt's own hard input limit, not a policy choice. The
write path (`hash_password`) raises on an over-long password; every caller
validates first via `validate_password`, so silently truncating here would
weaken a credential without telling anyone. The read path (`check_password`)
never raises: an over-long candidate is truncated only far enough to keep
`bcrypt.checkpw` from throwing, which still runs (to preserve timing) before
the function unconditionally returns `False` — no over-long password could
ever have been *stored*, once `hash_password` started rejecting them, so no
over-long candidate can ever legitimately match. A module-level
`_dummy_hash()` (`lru_cache(maxsize=1)`) supplies a real hash to check
against when no account matches at all, which is what makes
`verify_credentials`'s unconditional bcrypt call meaningful.

**Tokens** (`issue_token`/`LocalTokenVerifier`) are HS256 JWTs with a
24-hour TTL and no refresh tokens. `LocalTokenVerifier.verify()` pins
exactly one algorithm (`algorithms=["HS256"]` — never `none`, never an
asymmetric algorithm an attacker could supply a public key for) and requires
`exp`, `iss`, `aud`, and `iat` to all be present, with `iss`/`aud` both the
literal string `fabulous-writing`. `iat` gets hand-rolled handling: PyJWT's
own `verify_iat` is disabled and the 60-second future-leeway check is done
explicitly, so the tolerance doesn't depend on PyJWT's version-specific
interpretation of a future issue time — disabling that flag also disables
PyJWT's own type check on `iat`, so `LocalTokenVerifier` re-validates that
the claim is actually numeric before comparing it.

**`TokenVerifier` is a `Protocol`, and every implementation returns the
local `users.id`** — never an external subject id. That return value is the
seam that let Supabase Auth (`auth.mode: supabase`, below) arrive without
touching the request path: `SupabaseTokenVerifier` resolves a Supabase
subject UUID to `users.external_id` internally and fails closed if
unlinked, so nothing downstream — `get_current_user`, any handler reading
`CurrentUser.id` — changes shape between the two modes.

### `app/api/deps.py` — per-request identity

`get_current_user` reads the `Authorization: Bearer <token>` header, verifies
it via `app.state.token_verifier`, and then **re-reads the user row from the
database on every request** rather than trusting the token's claims. That
re-read is what makes deactivation and de-admin take effect immediately: the
alternative (trusting `is_admin`/`is_active` baked into the token) would need
token-revocation machinery to get the same guarantee. Every authentication
failure — missing header, malformed/expired token, unknown or inactive user —
collapses to the same `401 "Not authenticated"`, so a caller cannot
distinguish "no such account" from "token expired" from "account
deactivated." `require_admin` layers a `403` on top for a non-admin caller.

**`password_changed_at` is the second revocation lever**, alongside
deactivation above. A password change updates `users.password_changed_at` to
the current UTC time (second granularity, via `_utcnow()`); `get_current_user`
compares it against the token's own `iat` and rejects (401) any token issued
strictly before that timestamp. Nothing needs to track individual token
identifiers or maintain a blocklist — every outstanding token for that user,
regardless of how many are in flight, becomes unusable the instant the
column is written, without touching `LocalTokenVerifier` or the JWT itself.

**`password_changed_at`'s same-second residual, closed by M3's token
epoch.** Both sides of the comparison above are second-granularity (`iat`
from `fromtimestamp(..., UTC)`, `password_changed_at` from `_utcnow()`), and
the check is a strict `<` — so a token issued in the *same* wall-clock
second as the password change was not revoked; it survived for the
remainder of its normal 24-hour lifetime. M3 closes this exactly, with a
per-user `token_epoch` counter (`users.token_epoch`, `INTEGER NOT NULL
DEFAULT 0`) rather than a wall-clock comparison: `set_password`
(`app/services/users.py`) bumps it in the same `UPDATE` that sets
`password_changed_at`, `issue_token` (`app/core/auth.py`) gained a
keyword-only `epoch: int` parameter baked into the JWT as an `epoch` claim
(required, validated as a non-bool `int` — `bool` is an `int` subclass, so
an unguarded `isinstance` check would silently accept `True` as epoch `1`),
and `VerifiedToken` grew a third field, `epoch: int | None`.
`get_current_user` (`app/api/deps.py`) checks epoch **first**, by equality
(not ordering) against the current `users.token_epoch`: any mismatch is 401,
regardless of timestamps. This is exact where the old wall-clock comparison
was not: the replacement token a password change mints (in the very same
instant as the old token's `iat`, in the pathological same-second case) is
freshly issued *after* `set_password` has already bumped `token_epoch`, so
it always carries the new epoch and is correctly accepted, while every
other outstanding token — including one from that same wall-clock second —
still carries the old epoch and is rejected. `epoch is None` is the fallback
path for a verifier with no epoch concept at all — `SupabaseTokenVerifier`
always returns `epoch=None` (below): only then does `get_current_user` fall
back to the `password_changed_at` comparison described above, same-second
residual and all. A pre-M3 database's `users` rows are backfilled to
`token_epoch = 0` by
the same idempotent `migrate_columns` pattern every other store uses — see
[Ownership](#ownership) below for the deploy-time consequence (every
existing session signs out once, since a pre-M3 token carries no `epoch`
claim at all and the JWT's own `required` claims list now rejects it
outright).

### `app/api/auth.py` — login, me, password change, and (supabase mode) refresh/logout/reset

Three routes serve **both** auth modes behind one URL, dispatching on
`settings.auth.mode` inside the handler: `POST /api/auth/login`, `POST
/api/auth/password`, and (Task 5) `POST /api/admin/users`. Each has a
`_local` implementation and a `_supabase` implementation; the local branch
runs `store.verify_credentials`/bcrypt, so it is dispatched through
`run_in_threadpool` to keep bcrypt (~173 ms in production) off the event
loop — the supabase branch is `async def` end to end and never touches
bcrypt, so it runs inline. Every other route in this file —
`/api/auth/refresh`, `/api/auth/logout`, `/api/auth/reset-request`,
`/api/auth/reset-confirm` — exists **only** in supabase mode: there is no
Supabase session to refresh, revoke, or reset a password against in local
mode, so `_require_supabase_mode` 404s them there. `/api/auth/me` is the one
route that needs no dispatch at all — it just re-reads the local user row,
identically in both modes. Login failures are uniformly `401 "Invalid email
or password"` in both modes: unknown email, wrong password, deactivated
account, and (supabase mode) a verified Supabase session that
`resolve_supabase_user` cannot map to a local row are all indistinguishable
to the caller.

`LoginThrottle` is exponential backoff keyed on `(email, client IP)` —
`client_ip` is `request.client.host`; `X-Forwarded-For`/`Forwarded` are
deliberately ignored, since trusting them unverified would let an attacker
mint a fresh spoofed IP per request and bypass the throttle entirely. **One**
`LoginThrottle` instance (`app.state.login_throttle`) guards `/auth/login`
in both modes — a failed Supabase sign-in records a throttle failure exactly
like a failed local `verify_credentials` call, so a Supabase-mode deployment
is not relying on Supabase's own rate limiting to protect this endpoint. A
**second, separate** instance (`app.state.reset_throttle`) guards only
`/auth/reset-request`, with a smaller `threshold` (3) and a longer
`base_delay`/`max_delay` (60s / 900s): sharing one table between the two
routes would let five free reset-request POSTs block a legitimate login for
the same `(email, ip)`, and would break the throttle's own
bcrypt-cost argument for why its exempt-entry set stays bounded (reset
requests pay no bcrypt at all — `record_failure` runs unconditionally on
every non-blocked attempt). Both instances are in-process state, correct
for this single-process deployment, and thread-safe because FastAPI runs
sync (`def`) handlers in a threadpool — one `threading.Lock` guards every
read/write of the attempts table. Its size cap (`max_entries=4096`) is a
**soft** ceiling: an entry whose block is currently active is exempt from
eviction via an explicit check in `_evict_to_cap_locked`, so the table can
briefly exceed the cap. It is also, in effect, exempt from the TTL sweep,
but not via any explicit check — `_prune_locked` never inspects
`blocked_until`. That exemption instead falls out of the invariant
`max_delay <= entry_ttl` enforced in `__post_init__`: while an entry stays
blocked, its `last_seen` can never age past `entry_ttl`, so the sweep never
reaches it. That exemption closes a bypass rather than opening one — without it, an
attacker who already triggered a block on a victim key could spray
disposable throwaway emails from the same IP to evict the victim's entry and
reset its accumulated backoff. What actually bounds the exempt set's growth
is bcrypt cost, not the cap for `login_throttle` — reaching a blocked state
costs `threshold` (5) failed logins per entry, each paying full bcrypt time
— and `entry_ttl` for `reset_throttle`, which pays no such cost. See the
class docstring for the complete argument.

`POST /api/auth/refresh` deliberately carries **no** throttle: a refresh
token is 256-bit random (not guessable the way a password is), GoTrue
applies its own server-side rate limiting, and an IP-keyed throttle here
would let one NAT (many callers behind one address) starve every legitimate
refresh behind it — a denial of service the login throttle doesn't risk,
since it's keyed on `(email, ip)` rather than `ip` alone.

### `app/core/supabase_auth.py` — the Supabase verifier

`resolve_supabase_credentials` is the fail-closed startup gate for supabase
mode: it requires `auth.supabase.url` in config plus both
`FW_SUPABASE_PUBLISHABLE_KEY` and `FW_SUPABASE_SECRET_KEY` in the
environment, and its error messages name the missing variable, never a
value — a config-error log line must never become a credential at rest.

`SupabaseTokenVerifier.verify()` fetches the project's JWKS **lazily**, on
first use (`jwt.PyJWKClient`, document cache lifespan 600 seconds —
Supabase's own edge-cache guidance), rather than prefetching it at startup:
a misconfigured URL or a transient Supabase outage then surfaces as a 401 on
the first login attempt, in the server log, instead of wedging every
container restart. Requests fail closed until the key set is reachable.
`cache_keys=False` is passed deliberately: PyJWT's per-kid key cache has no
TTL of its own, so leaving it enabled would let a key revoked in the
dashboard keep verifying in this process until restart. With it disabled,
a revoked key stops verifying within the 600-second document-cache window
above — no cache in this verifier outlives that lifespan. Verification pins
`algorithms=["ES256", "RS256"]` — asymmetric only, never `HS256` — checks
`iss`/`aud` against the project's `/auth/v1` issuer and the fixed audience
`"authenticated"`, and requires `sub`/`exp`/`iat`/`iss`/`aud` to be present.
Two claims checks exist specifically because the dashboard toggles in
[the setup guide](supabase-auth-setup.md) are not the actual control: a
token with `is_anonymous: true`, or any `role` other than `"authenticated"`,
is rejected regardless of what "allow anonymous sign-ins" is set to in the
Supabase dashboard — a drive-by anonymous session must never be able to
reach `resolve_supabase_user` and provision a local row. `iat` gets the same
hand-rolled leeway check as `LocalTokenVerifier` (`IAT_LEEWAY_SECONDS`,
shared between both verifiers).

**The `amr` guard (B30, #100) closes the between-restarts window the
first-provider checks above cannot see.** `app_metadata.provider` (checked
above) and `create_app`'s startup provider-policy gate
([Startup bootstrap](#startup-bootstrap), below) both pin the identity's
**first** provider — the provider that originally created the account —
which is a config-level guarantee, correct as of the last restart. Neither
one inspects the **session's own** authentication method, so an identity
that started out email/password but is later reachable through a
since-enabled OAuth/SSO/magiclink provider would mint a session those two
checks cannot distinguish from an ordinary email/password login, for as
long as the process keeps running. `verify()` adds a third, per-request
check on top: GoTrue's `amr` claim (`[{"method": "password"|"otp", ...}, ...]`,
minted fresh for every session this app's own flows produce — the
password grant and the recovery/invite `verify_otp` call — and carried
through unchanged by a refresh) must be present and every method in it must
be one of `{"password", "otp"}`; anything else (oauth, sso/saml, or a
token with no `amr` at all — a session no flow of this app could have
minted) is rejected, `InvalidToken("session method is not an email flow")`,
regardless of `app_metadata.provider`. This is the check that actually
covers the gap between one restart and the next; the first-provider checks
remain in place as the reason a brand-new OAuth-origin identity can never
reach `resolve_supabase_user` in the first place. One honest boundary
note (PR #105 review): passwordless email sign-in (magic link / email
OTP) is **not** excluded by this guard — GoTrue's email `/verify` flow
mints method `otp` for it, indistinguishable from a recovery or invite
confirm. That is a deliberate trust-anchor equivalence, not a gap:
whoever controls the mailbox could equally run the recovery flow to set
a password and log in. The literal `magiclink` amr string remains in the
reject set purely as defense against GoTrue variants that mint it
verbatim.
`VerifiedToken.methods` (a `frozenset[str]`, new in B30) carries the
verified session's own `amr` methods forward past `verify()` — it is what
lets `reset_confirm`'s retry leg (below) additionally require
`methods == frozenset({"otp"})`, on top of this guard, before accepting a
token as a rotation credential.

`resolve_supabase_user(store, *, subject, email)` maps a verified Supabase
subject UUID to the local `users` row, in a fixed order that matters:
**external_id first** (the common case — an already-linked account),
**then adopt-by-email** (a pre-Supabase local account signing in through
Supabase for the first time links by matching email), **then JIT-create**
(an invited user's first successful login creates the local row on the
spot). An email already owned by a row linked to a *different* subject
fails closed (`InvalidToken`) rather than silently re-linking — one local
account never serves two Supabase identities. `SupabaseTokenVerifier.verify`
always returns `VerifiedToken(..., epoch=None)` — it has no epoch concept at
all, which is what routes `get_current_user` (`app/api/deps.py`, above) to
its `password_changed_at` fallback instead of the epoch-equality check
local tokens use.

### `app/services/supabase_gateway.py` — the Supabase gateway

`SupabaseAuthGateway` wraps the `supabase_auth` (GoTrue) client library and
is the only code in this backend that talks to Supabase over the network.
Every method builds its **own** short-lived `httpx.AsyncClient` and GoTrue
client around it, rather than holding one pooled client on `app.state`: auth
operations are rare enough that the per-call handshake cost is irrelevant
next to bcrypt, and `seed_admin` drives the gateway from its own
`asyncio.run()` event loop at startup (before uvicorn's loop exists), so no
connection pool may outlive a single operation or get reused across loops.
Two client kinds, built by two private context managers:

- `_user_client()` — authenticates with the **publishable** key, for
  operations a signed-in (or signing-in) user performs themselves:
  `sign_in`, `refresh`, `send_reset_email`, `verify_token_hash`.
  `verify_token_hash` is deliberately **only** the `verify_otp` half of
  confirmation — it burns the one-time link and returns the verified
  session, nothing more. B29 (#97) split what used to be a single
  confirm-and-update call in two: the password update is the caller's own,
  separately retryable step (`app/api/auth.py#reset_confirm`, below), so a
  failure updating the password never stands a chance of stranding an
  already-confirmed identity behind a link that is by then already spent.
- `_admin_client()` — authenticates with the **secret** key, for operations
  only an admin session or the backend itself may perform: `sign_out`,
  `global_sign_out`, `change_password`, `create_user`, `invite_user`,
  `get_user_id_by_email`.

`sign_out` and `global_sign_out` are the same GoTrue call
(`admin.sign_out(access_token, scope)`) with a different `scope` string —
`"local"` revokes only the session tied to that one access token (ordinary
logout); `"global"` revokes every session for that user, which is what a
password change (`_change_password_supabase`, `reset_confirm`) calls after
updating the credential, as the second eviction layer alongside the local
`password_changed_at` backdate (see the table below). Every GoTrue error is
mapped to exactly two backend-facing exception types, in an order that
matters (`AuthRetryableError` is itself an `AuthError`, so it must be caught
first): `SupabaseAuthError` (bad credentials, expired/invalid link — a
`401`/`422` to the caller) and `SupabaseUnavailableError` (network failure,
5xx, timeout, or a retryable GoTrue error — a `503`).

### Two-leg reset-confirm (`app/api/auth.py#reset_confirm`, B29 #97 + B30 #100)

`POST /api/auth/reset-confirm` serves both password-reset and invite
acceptance (`ResetConfirm`'s `type: "recovery" | "invite"`), and accepts
**exactly one** of two request shapes — enforced by a pydantic
`model_validator`, not left to the handler to sort out:

- **The link leg** — `token_hash` + `type`, straight from the emailed URL
  fragment. `gateway.verify_token_hash` burns the one-time link (GoTrue's
  `verify_otp`) and returns the verified session; the route then routes
  that session's access token through `token_verifier.verify()` (the same
  claim guards login/refresh apply — never resolved directly), for the
  invite case this is the actual JIT-materialization point for the local
  row.
- **The retry leg** — `retry_token` alone, no `token_hash`/`type`. Reached
  only after the link leg (or an earlier retry) already burned its link and
  handed back a `retry_token` in a failure envelope (below). The route
  verifies the retry token through `token_verifier.verify()` too, but with
  one **additional** guard beyond the ordinary `amr` check: it requires
  `verified.methods == frozenset({"otp"})` exactly — a password-grant
  session (even a perfectly valid, current one) is rejected here, because
  accepting it would let a stolen ordinary bearer token rotate a password
  with no current-password proof at all, the exact check
  `_change_password_supabase` performs by re-`sign_in`-ing. Only a session
  this app's own confirm flow minted may drive this leg.

Once identity is settled (either leg), the actual password write goes
through one shared helper, `_update_password_or_retry_envelope`, and **any**
failure there — weak/breached password, or a transient GoTrue/network
error — hands back a **retry envelope** instead of a bare error, because by
this point the one-time link is already spent and retrying is the only
useful direction left:

| Failure | Status | Envelope |
|---|---|---|
| `SupabaseWeakPasswordError` | 422 | `{"code": "password_weak", "reasons": [...], "retry_token": <token>}` |
| `SupabaseAuthError` / `SupabaseUnavailableError` | 503 | `{"code": "update_failed", "retry_token": <token>}` |

The `retry_token` in both envelopes is the **access token of the session
that just proved identity** — the link leg's freshly `verify_otp`-minted
session, or (on a second failed retry) the same retry token handed back
again. The frontend's `ResetPasswordForm` (`docs/frontend-architecture.md`)
stores it and resubmits through the retry leg rather than re-showing the
original link, which the server no longer accepts a second time.

**The retry-token lifecycle, stated honestly — this is the B14 residual,
not new exposure.** A retry token is a live otp-session bearer from the
moment it is minted until its own **natural TTL** (the Supabase
access-token lifetime, §9 of the setup guide, default 1 hour) — nothing
about the retry flow shortens that. `_finish_confirmed_rotation` runs after
every **successful** rotation and backdates `password_changed_at` by
`IAT_LEEWAY_SECONDS` (60s), same as every other password change in this
app, but a retry token minted inside that 60-second leeway window is, by
construction, *inside* the window the backdate is built to spare — see
[Revocation and eviction](#revocation-and-eviction-across-auth-modes)
below for why that's deliberate, not a gap. So: replaying a **successful**
retry token rotates the password again, and keeps succeeding, for as long
as the token itself remains valid — the stateless JWT verifier has no way
to revoke one specific token early, only to reject everything issued before
a given instant. That is bounded exposure, not unbounded: reachable only by
whoever already holds a session this app's own confirm flow minted (never
by a stolen ordinary password-grant bearer — the `methods ==
{"otp"}` guard above is exactly what rules that out), and dead the moment
its natural TTL passes. What rotation **does** kill outright, on every
successful confirm, is the session's **refresh** token, via
`global_sign_out` — so even a replayed retry token can never be *extended*
past its original TTL by minting a fresh one from a refresh call. Put
together, the route's guarantees are: **the route itself never returns a
session** to the caller (no auto-login — see the frontend doc for why),
and **only an otp-minted session** — never an ordinary bearer, stolen or
otherwise — can ever drive the retry leg at all.

**Deactivated users (B32, #106).** `reset-request` consults the local
store and silently skips the gateway call for an inactive account (same
`204`, throttle slot still spent — the surface stays unenumerable). For a
mailable address (active or unknown), the gateway send runs as a
post-response `BackgroundTask` rather than being awaited inline — a
Copilot finding on PR #107: awaiting it would leave the inactive branch
answering after only local work while the active/unknown branches also
awaited a network round trip, making the identical `204` distinguishable
by response timing. Every branch now answers after local work only (the
throttle write plus the store lookup), so timing stays uniform across
inactive, active and unknown addresses alike. On `reset-confirm`, both
legs resolve the local row *before* any remote
rotation — the link still burns, but an inactive account's Supabase
credential is never rotated by this app, and the response is an honest `422
account_inactive` (post-mailbox-proof, so nothing is enumerable).
Deliberate residual: because the guard fires before rotation, the burned
link's `verify_otp` session is never globally signed out — its GoTrue
refresh token lives to natural expiry, fail-closed at our layer (every
local surface rejects inactive rows). `resend-invite` rejects inactive
targets with `422 user_inactive` before calling GoTrue.

### Admin invites (`app/api/admin.py`, supabase mode)

`POST /api/admin/users` with no `password` field only makes sense in
supabase mode — local mode has no way to authenticate an account with no
credential, so it 422s (`password_required`) there instead. In supabase
mode, an admin creating a user with no password calls
`gateway.invite_user(email)` (GoTrue's `invite_user_by_email`), links the
returned Supabase subject UUID to a new local row via `external_id`, and
returns `AdminUserCreated(..., invited=True)` — `invited` is an event of
that one API call, never durable user state, so it is a response-only field
that never appears on `User` itself or leaks into `GET /api/admin/users`.
The invited user's local row exists from that moment (with no password of
its own — Supabase owns the credential), but the account only becomes
usable once the invite email's link is followed: `POST
/api/auth/reset-confirm` with `type: "invite"` is the invite-acceptance
step, and it is the point where `resolve_supabase_user`'s JIT path would
also apply, though in the invite case the local row already exists from the
`invite_user` call above, so it resolves by `external_id` on the first hit
instead of creating a fresh row.

**Resending an invitation** (`POST /api/admin/users/{id}/resend-invite`, B28
#96) re-issues one already-linked (`external_id is not None`) user's invite
through the very same `gateway.invite_user` call the create route uses —
there is no local "pending" tracking at all; **GoTrue is the sole authority**
on whether an identity is still pending. Before any of that, a deactivated
target short-circuits both the pending-check and the gateway call entirely:
`422 user_inactive` (B32, #106) fires ahead of the `external_id`-linked
precondition, so a deactivated invitee is never re-invited into a dead end.
Calling `invite_user_by_email`
again on a pending identity re-sends the mail and invalidates whatever link
was previously outstanding (a Supabase behavior, not something this backend
implements); calling it on an identity that has already accepted its
invite is the **one** GoTrue rejection this route maps to
`422 already_active` — `SupabaseEmailExistsError`, the sole error code that
honestly means "this account is no longer pending." Every other
`SupabaseAuthError` (a rate limit, a malformed address, a misconfigured
project) maps to a generic `503`, deliberately never to `already_active`:
conflating a real GoTrue rejection with "already accepted" would tell the
admin something false about the invitee's own state, not about the
request. The route is admin-gated (`require_admin` on the router) and
mode-guarded the same way every other supabase-only auth route is
(`404` outside `auth.mode: supabase`); it costs an `EmailLocks` slot (below)
just like the create route, to keep a resend from interleaving with a
concurrent create/reconcile on the same email.

### Admin password reset (`app/api/admin.py`, supabase mode)

`PATCH /api/admin/users/{id}` with a `password` field mode-dispatches the
same way `create_user` already did: in local mode it stays the
threadpooled `set_password` bcrypt write it always was; in supabase mode it
calls `gateway.change_password(existing.external_id, body.password)` (the
same admin API call `_change_password_supabase` uses) followed by
`store.mark_password_changed(user_id)` — **never** `store.set_password`,
same invariant as `create_user`'s supabase branch: Supabase owns the
credential, so no local hash is ever written for a supabase-mode row.
`SupabaseAuthError`/`SupabaseUnavailableError` map to `422`/`503`, matching
`create_user`'s error mapping. Unlike the self-service change-password
route, there is no separate `global_sign_out` call here: an admin
resetting someone else's password has no bearer token for that target to
hand `/logout`, and none is needed — `change_password` already revokes
every outstanding session/refresh token for that user server-side as part
of the same admin API call (see the eviction table below).

### `app/core/email_locks.py` — serializing admin user-creation flows (B31, #101)

Both admin routes that touch a Supabase identity by email (`create_user`'s
invite/create-with-password branches, `resend_invite`) run a
**pre-check → remote call (create/invite/reconcile, plus a possible
credential rotation) → local link** sequence. Two concurrent admin requests
for the **same email** can interleave those steps — the sharpest case: one
request's `201` response reports a password the other request's rotation
has already overwritten remotely — so each route wraps the contended part
in `EmailLocks.acquire(email)`, an async context manager handing out one
`asyncio.Lock` per **normalized** (`.strip().lower()`) email. `create_user`
holds it across the whole pre-check → remote call → local-link sequence;
`resend_invite` wraps only its remote call (`gateway.invite_user`) — the
lookup, guard checks, and audit write sit outside the lock, since none of
them touch shared remote state.

Two bounded-map hygiene rules, and one exception to the second: entries
expire after 900s (`_ENTRY_TTL_SECONDS`) and the table caps at 1024
(`_MAX_ENTRIES`), mirroring `LoginThrottle`'s own TTL/cap shape —
`_prune` skips any `lock.locked()` entry in both the TTL sweep and the
cap eviction, so a lock genuinely held while `_prune` runs survives. That
check is a snapshot, not a guarantee: in the release-to-reacquire window
(`lock.locked()` momentarily False while a queued waiter has not yet
resumed), a cap-pressure prune (>1024 live entries) can still delete the
entry out from under that waiter, and a third request then mints a fresh
`Lock` for the same email, running unserialized with the waiter. This
residual is reachable only above the cap; the practical bound is the
number of requests actually in flight for that one email, which is small.

**Two stacked scope assumptions, not one.** Like `LoginThrottle`, this is
in-process state — a **single-process** deployment assumption, out of scope
to change (spec §4). On top of that, `asyncio.Lock` itself binds to the
event loop that first contends it and raises `RuntimeError` if a later
contender comes from a **different** loop — a **single-event-loop**
assumption `LoginThrottle`'s plain `threading.Lock` never had to make.
Production uvicorn runs exactly one loop, so this holds in deployment by
construction; it is the reason any test exercising real contention between
two requests must drive both from inside **one** loop (`httpx.AsyncClient`
+ `ASGITransport`, or a shared `TestClient` portal) rather than, say, two
separate `asyncio.run()` calls, which would each get their own loop and
trip the `RuntimeError` the moment the second one touches a lock the first
already holds.

### Revocation and eviction across auth modes

Both modes end up needing to invalidate outstanding tokens without a
blocklist, but the mechanism differs because a local mode token carries a
server-issued `epoch` claim and a Supabase token does not:

| Trigger | Local mode | Supabase mode |
|---|---|---|
| Deactivation / de-admin | `get_current_user` re-reads the user row every request; takes effect immediately, no token action needed | same |
| Password change (self-service or admin reset) | `set_password` bumps `users.token_epoch`; every outstanding token carries the old epoch and fails `get_current_user`'s equality check | `mark_password_changed` backdates `users.password_changed_at` by `IAT_LEEWAY_SECONDS` (below) **and** `token_epoch += 1`; `get_current_user` falls back to the `password_changed_at` comparison since `epoch=None`; the gateway's `change_password` (self-service and admin reset both call it) revokes the target's refresh tokens/sessions at Supabase's layer as part of the same admin API call — access tokens are not affected (see below) |
| Comparison used | Exact equality (`epoch == token_epoch`) — no clock coupling | `issued_at < password_changed_at` — clock-coupled, second granularity |

The `IAT_LEEWAY_SECONDS` backdate on `mark_password_changed` is not
cosmetic: `password_changed_at` is compared against `iat` values from
**Supabase's** clock, not this server's, so without the allowance a
trailing Supabase clock would reject the fresh session minted moments after
the change — specifically the frontend's own silent re-login
(`docs/frontend-architecture.md`'s reset/invite flow). `global_sign_out`
does **not** close the residual gap this backdate leaves open: GoTrue's
`/logout?scope=global` revokes sessions and refresh tokens, but access
tokens are stateless JWTs this backend verifies locally against JWKS —
Supabase is never consulted per request, so it cannot revoke one already
issued. The honest residual is narrower than "revoked, immediately" but
real: a token issued in the final `IAT_LEEWAY_SECONDS` window before the
change stays valid at this backend's own layer for the rest of its natural
lifetime, bounded by the Supabase access-token TTL (§9 of the setup guide,
default 1 hour) — with no way to mint a replacement, since its refresh
token is already dead.

### Startup bootstrap

`app/services/seed_admin.py#seed_admin` creates the first admin from
`FW_ADMIN_EMAIL`/`FW_ADMIN_PASSWORD` **only while `users` is empty**
(`store.count() > 0` short-circuits). There is deliberately no API endpoint
for this — an unauthenticated bootstrap endpoint either stays open forever
or depends on someone remembering to close it — so once any user exists, the
two env vars are inert: they can never serve as a standing password reset.
In supabase mode, `seed_admin` is passed a `SupabaseAuthGateway` and creates
the admin **in Supabase** (`gateway.create_user`, falling back to
`get_user_by_email` if the email is already registered — a re-run against
an existing project links instead of failing, but only if that identity's
`app_metadata.provider` is `"email"`; an OAuth-origin identity at the
bootstrap email fails closed instead of minting an admin row that could
never authenticate) before writing the local row with that `external_id`;
in local mode it writes the password hash locally, unchanged from before
this milestone.

`create_app()` (`app/main.py`) wires all of this by dispatching once on
`settings.auth.mode`: for `"supabase"`, it calls
`resolve_supabase_credentials` (fail-closed on missing config/env, above),
builds the `SupabaseAuthGateway` and `SupabaseTokenVerifier`; for `"local"`
(the default), it resolves the signing secret (`resolve_auth_secret`,
fail-closed as before) and builds the `LocalTokenVerifier`. Both branches
build a `UserStore` and, in either case, only then does `seed_admin` run —
migrations before bootstrap, in both modes. Between building the gateway
and the `UserStore`, the supabase branch also calls
`_enforce_email_only_providers`, which reads GoTrue's own provider
configuration and fails startup closed if anything other than `"email"` is
enabled there (logging a warning and continuing instead on a transient
`SupabaseUnavailableError`, so a Supabase outage cannot brick every
restart). **`auth.mode: supabase` no longer raises `AuthConfigError` by
itself** — it only does so when the supabase config or secrets are actually
missing (`resolve_supabase_credentials`), the same fail-closed shape local
mode has always had for a missing `FW_AUTH_SECRET`. Startup fails closed on
any of: a missing/short `FW_AUTH_SECRET` in local mode (unless
`ephemeral_secret` is on), a missing `auth.supabase.url`/
`FW_SUPABASE_PUBLISHABLE_KEY`/`FW_SUPABASE_SECRET_KEY` in supabase mode, an
OAuth/SSO or phone provider enabled in the Supabase project, a
missing/short bootstrap email/password while `users` is empty, or
(supabase mode only) a bootstrap call to Supabase itself failing.

One deviation from the eager-singleton pattern the rest of `main.py` uses:
the module-level `app` that `uvicorn app.main:app` needs used to be built
eagerly (`app = create_app()` at import time), but that ran `create_app()` —
and its fail-closed auth/admin bootstrap — as a side effect of merely
*importing* `app.main`, including via `from app.main import create_app` in
test files, which fired during pytest collection before test fixtures had
set a test secret and bootstrap credentials. `app.main` now defines a PEP
562 module-level `__getattr__` that builds and caches the app lazily, on
first access to the `app` attribute — `uvicorn app.main:app` is unaffected
(uvicorn accesses that attribute to obtain the ASGI app); only a bare
`import app.main` no longer has the side effect.

### `app/manage.py` — operator CLI

`python -m app.manage <command>` handles password and access recovery
without a working web session: `list-users`, `set-password`, `make-admin`,
`revoke-admin`, `deactivate`, `activate`. It requires shell access to the
host, which already implies control of the database, so it adds no new
attack surface. Passwords are **never** accepted as `argv` arguments —
always prompted (`getpass`) or read from stdin — since an argv value is
visible in shell history and to every other process via `ps`. A custom
`_SilentArgumentParser` overrides argparse's `error()` so a mistyped
subcommand or a stray extra token never echoes the offending value back
(argparse's default messages interpolate the bad token directly, which could
put a mistyped password on stderr). Every mutation is audited with
`actor_id=None`, marking it as taken out-of-band rather than through the web
API. `revoke-admin`/`deactivate` warn — but don't refuse — if the action
would leave no active admin: freezing all admin access during an incident
and minting a fresh one afterward is exactly what this tool is for.

**`import-to-postgres`** (`app/manage_import.py`, B15 PR3) is a one-time,
one-shot copy of an existing SQLite database into the Postgres target named
by `FW_DATABASE_URL`, for operators cutting an existing deployment over to
`database.backend: postgres`. Constructing its stores on both sides runs
the normal schema init and idempotent migrations, so the source is
normalized and the target schema exists before anything is copied; a
pre-check refuses a source carrying a column the current schema has since
dropped, and a second refuses source `users` rows whose emails are distinct
under SQLite's ASCII-only `LOWER()` but collide under Postgres' full-Unicode
case folding. The copy itself walks every table in foreign-key order with
the source's own ids, resets each identity sequence past the imported
values with the transactional `ALTER TABLE … ALTER COLUMN id RESTART
WITH …` (not `setval`, which is non-transactional and would survive a
later rollback), and verifies matching per-table row counts — all inside
one transaction, committed only once every count checks out. See
[`docs/postgres-setup.md`](postgres-setup.md) for the full operator
walkthrough.

## Ownership

Milestone 3 scopes every per-user resource to the caller who created it. Two shapes
cover everything:

- **Owner-scoped, no global rows** (`documents`, `folders`, and the in-memory
  `jobs` registry — see [The check flow](#the-check-flow) above for jobs):
  `owner_id` is `NOT NULL`; every store method takes `owner_id` and every query filters
  by it (`WHERE owner_id = ?`, or for `JobManager`, an equality check after an in-memory
  lookup). A foreign id — another owner's document, folder, or job — is indistinguishable
  from a nonexistent one: **404, never 403**. This matters for the same reason it always
  does in multi-tenant systems: a 403 on a foreign id would confirm the id *exists*,
  leaking that some other account owns something at that address; a uniform 404 reveals
  nothing about ids you can't see.
- **Owner-scoped with global rows** (`profiles`, `domains`): `owner_id` is nullable.
  `NULL` means **global** — seeded built-ins (the Standard profile per language, the
  example Marketing/Technical Documentation/Blog profiles, the "Product docs" example
  terminology domain), plus terminology domains an admin creates with `shared: true`.
  The profile create endpoint always writes `owner_id=user.id`, even for an admin
  caller, so for profiles a startup seeder is the only path to a global row. A global row
  is visible to every caller (`WHERE owner_id IS NULL OR owner_id = ?`) but mutable only
  by an admin: any store's `update_*`/`delete_*` (and, for terminology, every write to a
  global domain or concept) raises `GlobalReadOnlyError` (`app/services/ownership.py`) when
  a non-admin caller reaches a row with `owner_id IS NULL`. Every API router maps that one
  exception to **403** ("Only admins can change built-in items") — the single shared
  error shape for "you may see this, but not touch it," independent of *which* store or
  endpoint raised it. `Profile.is_global`/`Domain.is_global` are `computed_field`
  properties (`owner_id is None`) — the frontend never sees the raw `owner_id`, only the
  derived boolean it actually needs (see `docs/frontend-architecture.md`'s `is_global`
  affordances).

  The Standard profile additionally carries a **second**, narrower rule on top of the
  general global-row guard: it can never be renamed, deleted, or (for anything but
  itself) reset, regardless of caller. Because that Standard-specific 409 and the
  general non-admin 403 can both apply to the same request, the router checks the 403
  first (see [Checking profiles](#checking-profiles) above) — an authorization refusal
  must never be shaped by a business rule the caller was never going to reach anyway.

**The shared checks** live in `app/services/ownership.py`. The terminology store uses only
these; the profiles store and API still have their own inline checks of the same rule:

- `visible_clause(column="owner_id")` returns the SQL condition `(column IS NULL OR column
  = ?)` with one placeholder, for queries (`visible_clause("c.owner_id")` for a joined
  table);
- `is_visible(row_owner_id, user_id=…)` is the same test on a value already loaded;
- `require_writable(row_owner_id, is_admin=…)` raises `GlobalReadOnlyError` for a global
  row and a non-admin.

A store checks visibility first (an invisible row is a miss, so 404 or `None`) and only
then writability, so a caller who cannot see a row never learns that it is global.
Terminology concepts have their own `owner_id`, taken from the domain they are created in,
rather than reading the domain's: a concept can be in several domains, so the check on a
write must not depend on which domain the caller came through (see
[Terminology](#terminology)).

**Two guarded table rebuilds** were needed because SQLite cannot drop an inline
`UNIQUE`/`DEFAULT` constraint without recreating the table: `profiles` (dropping the
legacy `UNIQUE(language, name)`, wrong once names are meaningful per-owner) and
`folders` (dropping both the legacy `UNIQUE(name)` and `owner_id`'s `DEFAULT 1`). Both
follow the same shape — detect the stale DDL via `sqlite_master`, create a
`<table>_new` from the current `_SCHEMA`, copy every row across by an explicit column
list, drop the old table, rename the new one in — but the replacement index differs by
table, because only `profiles` (and `domains`, below) has global rows. `profiles`
replaces its dropped constraint with **two partial unique indexes** (one `WHERE
owner_id IS NOT NULL`, scoped per-owner; one `WHERE owner_id IS NULL`, scoped
globally) rather than one composite index, because SQLite treats every `NULL` as
distinct from every other `NULL` — a single index spanning both partitions would never
actually enforce global-name uniqueness. `folders`' `owner_id` is `NOT NULL` (folders
have no global concept), so it replaces its dropped constraint with a single composite
index instead, `idx_folders_owner_name` on `(owner_id, name COLLATE NOCASE)`. `domains`
needed no table rebuild (it never had a `UNIQUE` constraint to drop) but gained the same
two-partial-index pair as `profiles`. All three tables' index creation is preceded by a
duplicate pre-scan of its own scope; a scope with a pre-existing case-insensitive
collision has its index **skipped**, with a warning logged, rather than crashing
startup — a live legacy database is not guaranteed to be collision-free, and refusing to
start is a worse failure mode than temporarily running without that one uniqueness
guarantee. [Terminology](#terminology) above documents why `domains` — never
uniqueness-constrained pre-M3 — is the table most likely to actually need a skip on real
data, even though this repo's own live-DB rehearsal needed none.

**One-shot ownership backfills**, each run exactly once (guarded by the same
`"owner_id" not in columns` check that adds the column) when a pre-M3 database is first
opened: `documents.owner_id` already existed pre-M3 (see [Documents](#documents)) and
needed no backfill logic — every existing row was already `1`. For `folders`, the
existing `DEFAULT 1` already meant every row's `owner_id` was already `1`, so nothing
extra ran either — only the DDL rebuild above. For `profiles`, every `is_standard=1` row
and every seed-example-named row (matched against `SEED_EXAMPLE_NAMES` and a
`profile_seed_markers` entry for its language, since there is no per-row seed marker)
keeps `owner_id NULL`; every other row becomes `owner_id = 1`. For `domains`, the single
row matching the seed domain's name keeps `owner_id NULL`; every other row becomes
`owner_id = 1`. In every case, "every other row" means **the pre-existing single-owner
data becomes user id 1's** — not, as an earlier draft of this doc claimed, because
`create_app()`'s wiring guarantees an already-bootstrapped admin by backfill time: the
store constructors that run these backfills (`app/main.py:110-128`) execute *before*
`seed_admin()`, not after. The decision instead relies on the historical id-1
convention — a pre-M3, single-user database's sole real user was always id 1 — and
`seed_admin()` separately assigning the admin role to id 1 is what makes "becomes id
1's" read as "becomes the admin's" in practice.

**Seeders write global rows, not admin rows.** `seed_terminology`/`seed_profiles`
(`app/services/seed.py`, `app/services/seed_profiles.py`) call `create_domain`/
`create_profile` with `owner_id=None` — a fresh installation's example content is global
from the start, visible to every account that ever signs up, not owned by whichever
account happens to trigger the first `create_app()` run. `seed_terminology`'s
`has_global_domains()` check (rather than "any domain exists") is what makes this
correct on a legacy migration too: a database with only a user's own private domains
(no global one yet, because the old schema had no concept of global) legitimately gets
the global example domain seeded on top, rather than the presence of *any* domain
suppressing it forever (spec §5.2's global-only presence check — this is a deliberate
reversal from pre-M3 behavior, not an oversight, and is exactly the shape of "legitimate
bootstrap addition" a migration rehearsal must classify rather than treat as row-count
drift).

**Deploy-time consequence**: pre-M3 tokens carry no `epoch` claim (see
[`app/core/auth.py`](#appcoreauthpy--secrets-passwords-tokens) above), and
`LocalTokenVerifier.verify`'s `required` claims list now includes `epoch` — so every
session outstanding at the moment of an upgrade is signed out exactly once. Users simply
log in again; the 24-hour token TTL means this is a one-time event per session, not a
recurring one.

## Tiers and LLM policy

Milestone 4 adds a **user-tier** access model on top of the four **quality
tiers** (`quality|balanced|cheap|local`, `TIERS` in `app/core/config.py`)
that already governed check routing. The two are different vocabularies:
a quality tier is *what a check can run with*; a user tier (config key
under `tiers:`, e.g. `basic`/`premium`) is *what an account is allowed to
select* — a per-deployment policy name, not a fixed enum. With no `tiers:`
block configured, M4 is inert by design: every caller gets the unrestricted
policy and behavior is byte-identical to pre-M4.

### `tiers:` config

`Settings.tiers: dict[str, TierSettings]` (`app/core/config.py`) maps a user
tier name to its policy. Every model on this path sets `extra="forbid"`
(`TierSettings`, `TierLLMSettings`, `TierLimitsSettings`, and `Settings`
itself) — a misspelled key is a config-load error, not a silently-ignored
extra, because access policy must not fail open on a typo:

- **`llm`** (`TierLLMSettings`): `tiers`, `providers`, and `models` each
  default to the literal string `"all"` (unrestricted for that dimension);
  when overridden, `tiers` is checked against the fixed quality-tier ladder
  and `providers`/`models` are checked against `known_provider_names()`
  (the five built-ins plus configured `extra_providers`) by a
  `Settings`-level `model_validator`, since only `Settings` knows the
  configured extras.
- **`limits`** (`TierLimitsSettings`, **required** on every configured tier
  as of M5): `max_llm_document_chars`, `concurrent_llm_runs`, each a
  required positive field, plus the four optional per-tier credit-window
  budgets `credits_per_hour`/`credits_per_day`/`credits_per_week`/
  `credits_per_month` (B6: `llm_checks_per_day` was replaced by these — at
  least one is required — see
  [LLM usage metering](#llm-usage-metering) below). `TierSettings.limits`
  carries no default, so a `tiers:` entry with a missing or incomplete
  `limits:` block fails `Settings` validation and aborts startup: a
  `limits:` block still carrying `llm_checks_per_day` trips
  `TierLimitsSettings`'s `extra="forbid"`, and a `limits:` block configuring
  none of the four `credits_per_*` windows trips `_at_least_one_window` —
  a partially-specified or missing block can no longer be allowed to fail
  open now that M5's `reserve_llm_run` (below) enforces these numbers for
  real.
- **`features`** (`list[str]`, default `[]`): must be a subset of
  `KNOWN_FEATURES` (`app/core/config.py`, currently `("custom_profiles",
  "custom_domains")`) — a closed set, so a typo cannot silently withhold or
  silently grant a capability.

### `app/core/permissions.py` — policy vocabulary and resolution

Pure module, no I/O: `LLMPolicy` (`tiers`, `providers`, `models`, each
`None` meaning unrestricted) is what `policy_for(tier, is_admin, settings)`
builds from a `TierSettings.llm` block; `features_for(tier, is_admin,
settings)` does the same for the feature set. Both share `_tier_config`,
which looks the caller's tier name up in `settings.tiers` and, on a miss,
**warns once per unknown tier name** (not once per request — policy
resolution runs on every check) before falling back to the fail-closed
`NO_LLM_POLICY` (`tiers=(), providers=(), models=None` — the §6.2 floor).
Two bypass cases return `FULL_POLICY` (every dimension `None`): an admin
caller, and a deployment with `settings.tiers` empty (no config at all).

`resolve_llm_selection(policy, requested, language, *, settings) ->
EffectiveSelection` (`RequestedLLM` in, `EffectiveSelection` out — both
frozen dataclasses) is the graceful-degradation ladder (spec §6.2):

1. A tier-mode request (`requested.tier` set) whose tier is in
   `policy.tiers` (or `policy.tiers is None`) resolves as-is.
2. Otherwise it walks the fixed `TIERS` ladder **down** first (cheaper
   quality tiers), then, if none of those are allowed, **up** from the
   original tier — always the *nearest* allowed tier in that search order,
   never an arbitrary allowed one.
3. A direct-mode request (`requested.provider` set, tier `None`) whose
   provider is off-policy falls back to tier routing at the best (highest
   quality) allowed quality tier, if the policy's tier list isn't empty.
4. An empty `policy.tiers` (direct-only policy) resolves through
   `_direct_fallback`: the policy's first allowed provider (config order —
   `providers` keeps the list order specifically so the first entry can
   serve as the degradation substitute) with its first allowlisted or
   default model; both `providers` and `tiers` empty is the floor —
   `EffectiveSelection(provider=None, skipped="llm_unavailable")`.
5. A granted tier with no routing-table entry for the caller's language
   still resolves to `skipped="llm_unavailable"` rather than being silently
   rerouted — a granted-but-unconfigured tier behaves exactly like today's
   pre-M4 missing-routing-entry case.

**Fail-closed unknown-tier rule**: a user row whose `tier` doesn't match
any configured `tiers:` key (a typo, a renamed tier, or simply no `tiers:`
block with a non-empty `tier` column value) gets `NO_LLM_POLICY` — the LLM
phase is skipped with a visible degradation note, never a 500 and never
silently unrestricted.

`EffectiveSelection.degraded` is `True` whenever the caller got something
other than exactly what they asked for; `skipped` (`"llm_unavailable"` from
M4; `"document_too_large"` and `"quota_exhausted"` added by M5 — see [LLM
usage metering](#llm-usage-metering) below) means the LLM phase does not run
at all. Degradation is always visible to the caller (spec §6.2) — see
`effective_llm` below.

### The single gate: `app/api/llm_gate.py`

`get_effective_provider(app, user, requested, language)` is the **only**
place any endpoint may turn a caller's LLM request into a constructed
`LLMProvider`. It 422s only for an unknown *direct* provider name (a
tier-mode request's `provider`/`model` fields are ignored by contract, so
they must never 422); otherwise it resolves the policy via `policy_for` +
`resolve_llm_selection` and constructs the provider through
`app.state.provider_factory`. A `ValueError` from the factory (the routing
table can reference an optional extra provider this server hasn't
configured — that's "not configured," not a server error) downgrades the
selection to `skipped="llm_unavailable"` rather than raising. **No route
touches `app.state.provider_factory` directly** — checks, suggestions, and
document auto-naming all resolve through this one gate, so tier policy
cannot be bypassed by a new call site forgetting to check it. M5 extended
this same gate with the size cap and the quota/concurrency reservation; the
full order is **422 (unknown direct provider) → size cap
(`"document_too_large"`) → `resolve_llm_selection` → provider construction →
reservation** (see [LLM usage metering](#llm-usage-metering) below) — never
reorder, since a run that cannot even be constructed must never consume
quota.

`effective_llm_report(requested, effective)` builds the wire shape
(`EffectiveLlmReport`/`LlmSelectionInfo`, `app/core/models.py`): requested
vs. effective tier/provider/model, `degraded`, `skipped`.

### `effective_llm` on checks

`POST /api/checks`'s response, `GET /api/checks/{id}`, and the SSE stream
all carry `effective_llm: EffectiveLlmReport | None` (`CheckJob.effective_llm`
in `app/services/jobs.py`) — set once the LLM phase's selection is resolved,
and emitted as its own SSE event (`effective_llm`) so a streaming client
learns about degradation without waiting for `done`. `POST
/api/suggestions` reports the same shape inline (`skipped` on the response)
rather than as an event, since it has no stream. Document auto-naming
(`generate_name`, see [Documents](#documents)) hard-selects the `cheap`
quality tier and runs through the same gate, but — matching its existing
silent-fallback contract — never surfaces `effective_llm` to the caller; a
skip there just falls through to the fallback name.

### The `/me` policy payload

`GET /api/auth/me` (`MeResponse.policy: PolicyPayload`, `app/api/auth.py`)
carries `llm: LlmPolicyPayload` (`tiers`/`providers`/`models`, each `null`
meaning unrestricted — the wire encoding of `LLMPolicy`'s `None`) and
`features: list[str]` (a `KNOWN_FEATURES`-ordered subset, so the payload is
deterministic). This is the M4 half of `/api/auth/me`'s cross-milestone
promise (M1: identity; M4: this; M5: `usage`/`limits`, see [LLM usage
metering](#llm-usage-metering) below) — see the roadmap's Cross-milestone
interfaces. The frontend's single gating
source, `auth/policy.ts`, is built entirely on top of this payload (see
`docs/frontend-architecture.md`).

### `allowed` flag semantics (spec §7.2)

Both `GET /api/routing` and `GET /api/providers` annotate their entries
with a per-entry `allowed: boolean`, and the two mean **different things**:

- **`/api/routing`**'s `allowed` (`app/api/routing.py`) is per
  *quality tier*: `policy.tiers is None or tier in policy.tiers` — can this
  caller select this quality tier at all, whether directly or as a check's
  routed choice.
- **`/api/providers`**'s `allowed` (`app/api/providers.py`) is per
  *provider*, and means allowed for **direct selection** specifically:
  `policy.providers is None or entry.name in policy.providers`. A provider
  outside `policy.providers` can still serve a routed quality-tier run
  (§6.2 rule 3) — direct pinning and tier routing are independent axes of
  the same policy, so a provider being off-limits to pin directly does not
  make it unreachable through tier routing, and vice versa.

Both flags are advisory for the UI only — `resolve_llm_selection` is what
actually enforces the policy server-side regardless of what a client sends.

### Feature gates are creation-only

`custom_profiles`/`custom_domains` (checked via `features_for`) gate
**creating** a private profile or domain — `POST /api/profiles`
(`app/api/profiles.py`), `POST /api/domains`, `POST
/api/domains/{id}/concepts` and a move to a new concept (`POST /api/terms/{id}/move` with
`target_id: null`) (`app/api/terminology.py`). They do **not** gate
reading, editing, or deleting anything a caller already owns or any global
row: a tier that loses `custom_profiles` after a user has already created
private profiles does not retroactively lock them out of those profiles —
only new creation is refused (403, the same shape as every other
feature/ownership refusal). This mirrors the frontend's create-affordance
gating (`docs/frontend-architecture.md`): hiding the "+" button, never
disabling existing rows.

### Admin tier-name validation source

`app/api/admin.py#_validate_tier_name` validates a tier name assigned via
`POST`/`PATCH /api/admin/users` against the set `_known_tiers` returns:
`tuple(request.app.state.settings.tiers) or ("basic", "premium")` — the
configured `tiers:` keys when any exist, falling back to the two names spec
§5.1 reserves as defaults only when no `tiers:` block is configured at all
(a state where policy is unrestricted for everyone regardless of the name
assigned, so the fallback names are inert placeholders, not a hardcoded
enum). `GET /api/admin/tiers` exposes the same set to the admin UI as its
select options. An unrecognized name 422s with the actual known set in the
message.

## LLM usage metering

Milestone 5 turns the M4 gate into an enforcement point: every LLM-invoking
run is recorded, and a caller's daily quota and concurrency are checked
before a provider ever runs. With the shipped defaults (below) this is
inert for existing usage — M5's job is to make the ceiling real, not to
lower it.

### The `llm_usage` ledger (`app/services/usage.py`)

One SQLite table, one row per LLM-invoking run (the same three call sites
the M4 gate already served: `checks.py`'s `_run_llm`, suggestions, document
naming):

```sql
CREATE TABLE llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL, day TEXT NOT NULL, created_at TEXT NOT NULL,
    status TEXT NOT NULL,               -- started|completed|failed|cancelled|abandoned (CHECK)
    llm_tier, provider, model,           -- effective selection
    requested_tier, requested_provider, requested_model,
    text_chars INTEGER NOT NULL, input_tokens, output_tokens,
    credits INTEGER,                    -- admission estimate while 'started'; settled at 'finish'
    source TEXT NOT NULL, run_id TEXT NOT NULL,
    fail_stage TEXT, fail_detail TEXT    -- failed-path only (CHECK); see below
);
```

Three indexes: `idx_llm_usage_user_day (user_id, day)` backs per-day credit
sums; `idx_llm_usage_inflight` is a **partial** index on `(status, created_at)
WHERE status = 'started'` — without it the server-wide in-flight count would
degrade to a full table scan inside the transaction that serializes every
reservation; `idx_llm_usage_user_created (user_id, created_at)` backs the
per-window credit-window queries that enforce calendar-aligned UTC budgets
(hour→day→week→month, see [Credit windows](#credit-windows) below).

`input_tokens`/`output_tokens` carry the provider's own reported counts
(`TokenUsage`, below) whenever the provider returned them; `NULL` means "not
reported," not zero. The checks path (`_run_llm`) additionally falls back to
the SSE progress approximation for `output_tokens` when the provider
reported none — suggestions and naming have no such fallback since they
never stream progress.

**`credits` (B6)** — integer cost of the run, settled at `finish_run` via
`services/credits.py`. While `status = 'started'` (admission phase), credits
hold the **admission estimate**: `ceil(source_weight × factor ×
(estimated_input + output_weight × estimated_output))` where estimates come
from `text_chars` divided by 4, then output = input / 4. When the run
completes (`status = 'completed'`), credits are **settled** to the actual cost:
`ceil(source_weight × factor × (input_tokens + output_weight × output_tokens))`,
or the estimate stands if no tokens were reported. On `'failed'` status,
credits are settled to actual cost if any tokens were reported; if **both**
`input_tokens` and `output_tokens` are `NULL` (request-stage failures never
reached the provider), credits are settled to **0** (no actual cost). On
`'cancelled'` and `'abandoned'`, the estimate stands unchanged. Pre-B6 rows are
`NULL` and count as 0 in quota calculations. The factor/weight lookup chain
(`services/credits.py#run_cost`) is: exact model in provider block → provider
default factor → global default factor; output weight is similarly per-provider
or global default.

`fail_stage`/`fail_detail` are written only on the `'failed'` path — every
other terminal status (`completed`, `cancelled`, `abandoned`) leaves both
`NULL` (`UsageStore.finish_run` nulls them in code even if a caller passes
values, since only a `'failed'` row's classification is meaningful).
`fail_stage` is one of `request` (never reached the provider: missing API
key, connection/timeout, 401/403), `provider` (an in-flight run raised —
the default for anything unrecognized), or `response` (the provider replied
but the payload was unusable). An exception raised anywhere in the pipeline
is mapped to `(fail_stage, fail_detail)` by `classify_failure`
(`app/api/llm_gate.py`), which recognizes `UnparseableResponseError`,
`TruncatedResponseError` (generation stopped at the `max_tokens` cap) and
`json.JSONDecodeError` as `response`-stage; suggestions' "no JSON array" and
naming's "no usable title" are not exceptions at all — a value the caller
recognizes as unusable without the provider raising — so those two set
`fail_stage = "response"` directly instead of going through
`classify_failure`.
`fail_detail` is metadata only — exception class name, HTTP status if
available, and up to 200 whitespace-collapsed characters of the message
(`_fail_detail`) — **never** the document text or the response body; an
`UnparseableResponseError`'s message in particular carries only the
response's character count, not its content. Migrated (pre-M5/pre-B5)
databases gain both columns via `migrate_columns` at startup with no
`CHECK`; `finish_run` re-enforces the `fail_stage` enum in code for exactly
that reason — a typo'd stage on a migrated table would otherwise pass
silently.

### Activity aggregation (B40)

`UsageStore.activity_series(user_id, *, days, end=None)` buckets settled rows
(`status != 'started'`) by `day` into zero-filled daily series over a
`[end - days + 1, end]` range (`end` defaults to today, UTC): run counts split
into `check`/`suggestion`/`name` (completed-only) and a combined `failed`
bucket (`failed`/`cancelled`/`abandoned`), plus `input_tokens`/
`output_tokens`/`credits` sums per day. `user_id=None` aggregates across all
users. `UsageStore.activity_user_totals(*, days, end=None)` collapses the same
WHERE clause per user instead of per day, ordered by `credits` DESC. Both read
`llm_usage` directly with no new table.

`app/api/usage_activity.py` exposes this as three GETs under
`/api/usage/activity`: the bare path returns the caller's own series (any
authenticated user, via a plain `activity_series` call); `/all` (admin-only)
returns the server-wide series plus a `per_user` breakdown joined against
`UserStore.list_users()` for email/display_name; `/{user_id}` (admin-only)
returns one other user's series via its own single `activity_series` call,
404 if unknown. `days` is a query param restricted to `{30, 90, 365}` via an
`IntEnum` (not a `Literal` — FastAPI's string-to-int query coercion doesn't
apply to `Literal` members, so every explicit `?days=` value would 422).

Only `/all` needs a same-snapshot guarantee — it is the one route joining two
projections (server-wide series, per-user totals) into one response, so
`UsageStore.activity_all(*, days, end=None)` runs them together: one UTC
clock instant read as `end` (so both describe the same day range even if the
request straddles midnight) AND one DB connection with the transaction
pinned to a single snapshot before either query runs (`BEGIN` on sqlite,
`SET TRANSACTION ISOLATION LEVEL REPEATABLE READ` on postgres — the same
idiom `credits_used` uses above), so a ledger row settling between the two
queries can't make them disagree either.
`activity_series`/`activity_user_totals` stay as separate, single-connection
methods for `/all`'s two query bodies to share (`activity_series` doubles as
the bare path's and `/{user_id}`'s own call) — see `activity_all`'s
docstring for why the two can't just be called back to back for `/all`.
`/{user_id}`, by contrast, only ever calls `activity_series` once — there is
no second projection to keep in sync, so no shared connection or snapshot is
needed there.

### Credit windows (B6)

**Per-tier budgets** (`app/core/config.py`, `TierLimitsSettings`): budgets
live on each tier's `limits` block (and on `limits.admin`), not on
`credit_cost` — they are per-tier, not global. Four calendar-aligned UTC
windows, each with an optional budget: `credits_per_hour`,
`credits_per_day`, `credits_per_week`, `credits_per_month`. At least one is
required per configured tier (`_at_least_one_window`, or that tier is
refused at startup). A `NULL` budget (or omitted key) means "no limit for
that window." The enforcement path (`reserve_llm_run`) checks all of the
caller's configured windows in order and rolls back if any window's
`SUM(COALESCE(credits, 0))` exceeds its budget; overshoot is bounded by the
user's in-flight runs (`≤ concurrent_llm_runs`).

**`credit_cost` config block** (`app/core/config.py`, `CreditCostSettings`)
is pricing only, not budgets — it has no `credits_per_*` fields
(`extra="forbid"` rejects them). **Per-provider and per-model factors**
(`credit_cost.providers`): the `default_factor` and per-model `models:
{model_name: factor}` override the global `default_factor`, and
`output_weight` overrides the global `default_output_weight` (weighting of
output tokens in cost calculations). **`name` source is free by default:**
runs via the naming provider carry `source="name"`, and
`credit_cost.source_weights` defaults `name` to `0.0` (merged over defaults
— an omitted key stays free; set it explicitly to re-enable cost). Weighted
sources (e.g. `check`, `suggestion`) multiply into the factor chain.

### The reservation transaction

`UsageStore.reserve_llm_run(user, limits, server_limits, requested,
effective, text_chars, source, run_id, *, now=None) -> QuotaDecision` runs
on `self.db.raw_connect()` — the seam's caller-managed connection — with
explicit commit/rollback on every branch — the only `UsageStore` method
that does not go through `Database.connect()`'s auto-committing context
manager, since two of its three exit paths need to roll back. `user` is typed as
`MeteredUser`, a two-property `Protocol` (`id`, `is_admin`) satisfied
structurally by `app.api.deps.CurrentUser` without this service importing
from `app.api`; `now` is keyword-only and test-only (defaults to
`datetime.now(UTC)`).

On Postgres, the transaction's very first statement — before even the staleness sweep
below — is `SELECT pg_advisory_xact_lock(...)` on a fixed key (see [the `db/`
seam](#documents)): SQLite gets this transaction's TOCTOU-safety for free from its
single-writer file, but Postgres needs the explicit lock to restore the same
single-writer property, or two concurrent reservations could both read pre-insert
counts as under budget and both commit — write skew.

One transaction, in order:

1. **Staleness sweep**: `UPDATE llm_usage SET status = 'abandoned' WHERE
   status = 'started' AND created_at < cutoff` (`cutoff` = `now` minus
   `llm_run_max_age` seconds, measured on `created_at`, never `day`) — the
   counts below are then already clean, so no separate scheduler is needed.
2. **Insert first**: the new row is inserted as `status = 'started'` before
   any count runs. This is what makes the check TOCTOU-safe on a plain
   SQLite file — the INSERT takes the write lock before any `COUNT`, so
   concurrent reservations serialize on it. Never reorder into
   count-then-insert.
3. **Per-window budget check (B6)**: for each configured window (hour, day,
   week, month), `SUM(COALESCE(credits, 0))` where `created_at` falls within
   the window — roll back and return `QuotaDecision(kind="quota_exhausted",
   exhausted_window=window)` if any window exceeds its budget. In-flight
   `started` rows (this run included, inserted just above) DO count toward
   every window sum, at their admission estimate — that is exactly what
   bounds the overshoot below. "Between runs" refers only to there being no
   mid-run cutoff (a run once admitted is never interrupted partway
   through), not to concurrency being exempt from the sum. Overshoot is
   bounded by the user's in-flight runs (`≤ concurrent_llm_runs`). An admin
   hitting their own ceiling logs a WARNING.

4. **Concurrency checks**: per-user in-flight (`status = 'started'`) `>
   limits.concurrent_llm_runs` → roll back, `concurrency_rejected(server_wide=False)`;
   server-wide in-flight `> server_limits.max_concurrent_llm_runs` → roll
   back, `concurrency_rejected(server_wide=True)`. Windows are checked
   before concurrency — an exhausted window must never register as a
   concurrency rejection. Only if all windows and concurrency checks pass
   does the transaction commit, returning `QuotaDecision(kind="admitted",
   reservation_id=cursor.lastrowid)`.

`finish_run(reservation_id, status, *, input_tokens=None,
output_tokens=None, fail_stage=None, fail_detail=None)` is the terminal
write, conditional on the row's status still being `'started'` — a row
either sweep already reclaimed logs a warning and is left alone, never
resurrected. Every gate call site runs this in a `finally` block
(`LlmReservation.finish`, `app/api/llm_gate.py`) so success, failure, and
`asyncio.CancelledError` all reach it with their own terminal status; each
of the three call sites (`checks.py`'s `_run_llm`, suggestions, document
naming) tracks its own `usage: TokenUsage` and `fail_stage`/`fail_detail`
locals through a `try`/`except`/`finally` and settles them here regardless
of which branch was taken.

**Both sweeps** mark `'started'` rows `'abandoned'`: the per-reservation
staleness sweep above (age-based, inside the transaction) and
`sweep_all_started()` at startup (unconditional — in this single-process
deployment, no `'started'` row can belong to a still-live run once the
process that owned it is gone).

### The gate's M5 order (`app/api/llm_gate.py`)

`get_effective_provider(app, user, requested, language, *, text_chars,
source, run_id) -> (EffectiveSelection, LLMProvider | None, LlmReservation |
None)` — a 3-tuple, extended from M4's pair. The order, never to be
reordered:

1. **422** for an unknown *direct* provider name (tier-mode requests ignore
   `provider`/`model` by contract, so those fields never 422).
2. **Size cap** — `text_chars > limits.max_llm_document_chars` skips with
   `"document_too_large"` before any resolution or spend; characters are
   the pre-spend token proxy.
3. **Resolve** — `resolve_llm_selection` (M4); a floor result skips with
   `"llm_unavailable"`.
4. **Construct** — `app.state.provider_factory(...)`; a `ValueError`
   (routing table points at a provider this server hasn't configured) skips
   with `"llm_unavailable"`. Construction happens **before** reservation on
   purpose: a run that cannot even start must never consume quota.
5. **Reserve** — `usage_store.reserve_llm_run(...)`. `quota_exhausted`
   degrades to a skip (never a 429 — an exhausted daily allowance isn't
   retryable until tomorrow); `concurrency_rejected` raises the 429 below.

Three skip codes exist on `EffectiveSelection.skipped`/`effective_llm`:
`llm_unavailable` (M4) and `document_too_large`/`quota_exhausted` (M5, both
from the gate above).

### 429 / backpressure (spec §6.6)

A concurrency rejection raises `HTTPException(429, ..., headers={"Retry-
After": str(decision.retry_after)})` (`retry_after` defaults to
`RETRY_AFTER_SECONDS = 5`) — **never a skip**, since the caller should
retry, not treat this run as done. Three rules:

- **Non-blocking**: the pause before raising is `await
  asyncio.sleep(settings.limits.concurrency_reject_delay)` (config-bounded
  to `[0, 2]` seconds) — it yields the event loop rather than holding the
  connection open synchronously.
- **Post-rollback**: the pause runs after `reserve_llm_run`'s transaction
  has already rolled back and returned — the slot was never actually held
  during the pause.
- **Per-user only**: the pause fires only when `decision.server_wide` is
  `False`. A server-wide rejection answers immediately with no pause —
  holding the connection longer would add to exactly the load pressure that
  cap exists to relieve.

### The byte-budget middleware (`app/api/request_size.py`)

`byte_budget(max_document_chars) = max(5 MiB, 4 × max_document_chars + 1
MiB)` — a UTF-8-worst-case-plus-JSON-overhead byte ceiling derived from the
char cap, so raising `max_document_chars` can never strand a legal payload
behind a stale fixed byte limit. `RequestSizeLimitMiddleware` is pure ASGI
(not `BaseHTTPMiddleware`, whose response buffering would fight the SSE
stream) and enforces the budget two ways:

- **`Content-Length` pre-check**: a declared length over budget is answered
  immediately with a hand-built ASGI 413 (`_send_413`) before any body is
  read.
- **Chunked bodies** (no usable `Content-Length`): the wrapped `receive`
  counts bytes as they actually arrive and, once the running total exceeds
  budget, raises `fastapi.HTTPException(413, "Request body too large")` —
  deliberately an `HTTPException`, not a bespoke exception, because this
  raise happens mid-body-read, deep inside FastAPI's own request-parsing
  call: a bespoke exception there gets caught by FastAPI's generic
  body-parsing `except` clause and turned into its own 400 ("There was an
  error parsing the body"), whereas FastAPI special-cases `HTTPException`
  and re-raises it untouched — the shape that actually reaches Starlette's
  `ExceptionMiddleware` (and, one layer further out, CORS) as a real,
  CORS-visible 413.

**Ordering constraint relative to CORS**: `create_app()` registers
`RequestSizeLimitMiddleware` **before** `CORSMiddleware`. Starlette makes
the *last-added* middleware outermost, so CORS ends up wrapping the size
limiter, not the other way around — deliberately, since CORS must stay
outermost for a 413 raised inside the size limiter to still pass back out
through CORS and carry the right headers, making it readable by the
browser instead of opaque as a CORS-blocked response.

The middleware's byte budget is the outer, transport-level net; three
endpoints additionally enforce `settings.limits.max_document_chars` itself
as a character count and 413 explicitly: `POST /api/checks`
(`app/api/checks.py`), and document create/save via the shared
`_enforce_document_cap` helper (`app/api/documents.py`). An **already
saved** oversized document (from before the cap existed, or before it was
lowered) stays loadable and editable — only a new save that would exceed
the cap is refused.

### `/me`'s usage, limits, and admin-ceiling mirror

`GET /api/auth/me` (`MeResponse`, `app/api/auth.py`) carries, alongside the
M4 policy payload:

- **`usage: UsagePayload` (B6)** — `label` (`label_for`: an admin always gets
  `"Admin"`; otherwise `TierSettings.label` — a field on the tier block
  itself, sibling of `limits`, not inside it — if the tier sets one, else the
  tier name capitalized) and `windows: list[WindowUsage]`,
  each with `window` (hour|day|week|month) and `used_percent` (ceil of
  `used_credits * 100 / budget`, capped at 100, where `used_credits =
  SUM(COALESCE(credits, 0))` over all rows in the window regardless of
  status, and `budget` is the configured limit for that window). No absolute
  credit numbers are reported — only the tightest window's label and used
  percent are shown in the UI. Replaces M5's `used_today`/`limit` pair.
- `limits: LimitsPayload` — `max_document_chars` (the server-wide byte-budget
  source), `max_llm_document_chars`, and `concurrent_llm_runs` (the latter
  two are the caller's own per-tier numbers from `limits_for`).
- `allow_additional_admins: bool` — a read-only mirror of the config-only
  switch (spec §7.1); no endpoint accepts it as input, so reporting it does
  not weaken the config-only guarantee.
- `db_backend: str` (B35) — the configured storage backend (`"sqlite"` or
  `"postgres"`), reported as the auth-gated instance-identity fact the
  frontend's About dialog and dev instance badge display.

This is the frontend's only source for quota/limit *numbers* — the
`effective_llm` report on checks/suggestions carries the skip *code* only
(a documented deviation from spec §6.4/§6.5, recorded in the roadmap's
Cross-milestone interfaces).

### `limits_for`'s fallback rule (`app/core/permissions.py`)

`limits_for(*, tier, is_admin, settings) -> TierLimitsSettings` returns, in
order: `settings.limits.admin` for an admin caller (the ceiling **replaces**
the tier's own block, spec §6.4) or when no `tiers:` block is configured at
all (inert mode, identical to M4); the tier's own required `limits` block
when the tier is configured; `settings.limits.admin` again as the fallback
for an unknown tier name — a case that can only ever reach `/me`'s display
and the gate's size-cap pre-check, since an unknown tier's `policy_for`
result is `NO_LLM_POLICY`, so `resolve_llm_selection` always floors out to
`"llm_unavailable"` before a reservation is ever attempted.

### Defaults (inert by design)

**`credit_cost` defaults (B6)** (`CreditCostSettings`, pricing only — no
budgets here): global `default_factor=1.0`, `default_output_weight=4.0`,
`source_weights` defaults to `{check: 1.0, suggestion: 1.0, name: 0.0}`
(`_DEFAULT_SOURCE_WEIGHTS`, merged over any partial override), `providers`
empty (so per-provider overrides are skipped). The budget default lives
elsewhere: `_default_admin_limits()` sets `credits_per_day=5_000_000`
(effectively unlimited) for the admin ceiling / inert-mode fallback. A
deployment without `credit_cost:` in config only gets default pricing
(factor 1.0, output weight 4.0, the default source weights) — runs are
still costed, windows still enforce, and `/me` still reports percentages.
Omitting `credit_cost:` is not the same as being unmetered: even the
admin ceiling / no-`tiers:` fallback (`credits_per_day=5_000_000`) is a
real, if generous, budget that a high-volume caller can still exhaust.

Shipped defaults (`LimitsSettings`, `_default_admin_limits`):
`max_llm_document_chars=200000`, `concurrent_llm_runs=5`,
`credits_per_day=5_000_000` (the admin ceiling, also what every caller gets
in inert mode), `max_concurrent_llm_runs=20` (server-wide),
`llm_run_max_age=900` (seconds), `concurrency_reject_delay=0.25` (seconds).
(B6: `llm_checks_per_day` removed — replaced by the per-tier
`credits_per_{hour,day,week,month}` budgets on `TierLimitsSettings`.)
Deliberately generous enough that an existing single-admin deployment
never notices metering exists until `tiers:`/`limits:` are configured tighter.

## API surface

Every endpoint below requires a valid `Authorization: Bearer <token>` caller **except**
`GET /api/health` and `POST /api/auth/login` — see
[Enforcement](#enforcement-router-level-auth) for how that is wired and tested.

| Endpoint | Purpose |
|---|---|
| `POST /api/checks` → `GET /api/checks/{id}[/events]` | run a check; poll or stream results |
| `POST /api/suggestions` | on-demand LLM fix (span) or sentence rewrite |
| `GET /api/rules`, `POST /api/rules/reload` | rule catalog + validation errors; hot reload |
| `GET/POST/PUT/DELETE /api/domains`, `/api/domains/{id}/concepts`, `/api/concepts/{id}`, `/api/concepts/{id}/languages/{language}`, `/api/concepts/{id}/merge`, `/api/terms/{id}/move` | domain CRUD and the nine concept endpoints (see [Endpoints](#endpoints)) |
| `GET/POST/PUT/DELETE /api/profiles`, `POST /api/profiles/{id}/reset` | profile CRUD |
| `GET/POST/PUT/DELETE /api/documents`, `POST /api/documents/{id}/generate-name` | revision-guarded document CRUD + auto-titling (see [Documents](#documents)) |
| `GET/POST/PUT/DELETE /api/folders` | folder CRUD, lossless delete, read-time defaults pruning (see [Folders](#folders)) |
| `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/password` | local login/session/password-change; `/login` is public, `/me` and `/password` require a caller, `/me` carries the M4 policy/feature payload and B6 usage payload (see [Authentication](#authentication-and-user-accounts), [Tiers and LLM policy](#tiers-and-llm-policy), [LLM usage metering](#llm-usage-metering)) |
| `GET/POST/PATCH /api/admin/users` | admin user management, `require_admin` at router level (see [Authentication](#authentication-and-user-accounts)) |
| `GET /api/admin/tiers` | admin-only; returns the configured tier names (`_known_tiers`) for the admin UI's select options (added in M6) |
| `PUT /api/folders/{id}/defaults` | full-replace a folder's per-folder defaults; 422 matrix + 404 (see [Per-folder defaults](#per-folder-defaults)) |
| `POST /api/documents/{id}/move` | revision-free move of a document into/out of a folder |
| `GET /api/providers` | provider availability + model discovery; per-provider `allowed` (direct-selection policy, see [Tiers and LLM policy](#tiers-and-llm-policy)) |
| `GET /api/routing` | tier routing table with per-tier availability + reason + `allowed` (quality-tier policy) |
| `GET /api/languages` | languages + NLP model status |
| `GET /api/usage/activity[?days=]`, `/all` (admin), `/{user_id}` (admin) | daily activity/usage series (own / server-wide + per-user / one other user), see [Activity aggregation](#activity-aggregation-b40) |
| `GET /api/health` | liveness |

FastAPI serves the OpenAPI schema at `/docs` — that is the contract for any future
non-browser client. `/docs`, `/redoc`, and `/openapi.json` are FastAPI-internal
routes, not `APIRoute`s registered through the routers above, so they sit outside
both the enforcement loop in `create_app()` and the route-tree walk in
`test_auth_enforcement.py`. They are anonymously reachable **only in the `dev`
environment** (see `environment` above): outside dev, `create_app()` passes
`docs_url=None, redoc_url=None, openapi_url=None` to `FastAPI(...)`, so the routes
are never registered and all three 404 for every caller, authenticated or not.
In `dev`, Swagger's **Authorize** button works: `get_current_user`
(`app/api/deps.py`) declares an `HTTPBearer(auto_error=False, ...)` dependency
purely so the OpenAPI document carries a bearer `securityScheme` — the actual
header parsing and verification are unchanged. `auto_error=False` is
deliberate: the default `auto_error=True` mode answers a missing header with
403, but every route here must answer 401. To use it, `POST /api/auth/login`
with an email and password, then paste the response's `token` into Authorize.



## Testing

`uv run pytest` runs the suite in `backend/tests/` — one module per unit (rule engine,
each API router, anchoring, vetting, providers, profiles, seeding, …). Conventions:

- API tests build a real app via `create_app(Settings(db_path=tmp_path/...))` and drive
  it with httpx/TestClient; LLM behavior is exercised through `FakeProvider` with canned
  JSON responses — no network, no mocking of internals.
- Golden tests pair a rule or text sample with its expected findings
  (`test_starter_rules.py`, `test_demo_texts.py` keeps the seeded example texts firing).
- Terminology has one module per layer of `app/services/terminology/`
  (`test_terminology_model.py`, `_changes.py`, `_store.py`, `_migration.py`),
  `test_concept_api.py` for the seven concept endpoints (the 409 shape, ownership, the
  feature gate, the removed term endpoints) and `test_terminology_api.py` for the domain
  endpoints and the change log. `test_terminology_baseline.py` compares check findings on
  concepts created through the API with a golden file
  (`tests/data/terminology_baseline.json`, built from `terminology_baseline.py`), and
  `test_terminology_migration.py` re-runs it on migrated data; both must give equal
  findings. `test_terminology_migration.py` also covers dropping `terms_legacy` in both
  schema modes. Both backends run the store and migration tests when `FW_TEST_DATABASE_URL`
  is set, and `test_terminology_concurrency.py` (Postgres only) checks the locks: one test
  races OS processes, four run a thread against a lock held on a raw connection (see [Locks
  and their order](#locks-and-their-order)). `test_terminology_checker_statuses.py` covers
  the checker's status, replacement, message, casing and overlap rules.
  `test_terminology_inflections.py` and `test_terminology_compounds.py` cover the two
  passes, `test_cjk_compounds.py` the matching inside Japanese and Chinese words with the pairs
  of `tests/data/cjk_compound_pairs.json`, `test_japanese_spellings.py` the comparison of
  Japanese spellings with the pairs of `tests/data/japanese_spelling_pairs.json`,
  `test_terminology_spellings.py` the spelling pass, `test_addresses.py`, `test_surroundings.py` and `test_terminology_protection.py`
  the address recogniser, the capitals and spaces of suggestions and protected spans,
  `test_term_check.py` the term check, `test_text_analysis.py` the one-analysis-per-request
  holder; they use the language pipelines from one session-scoped fixture in `conftest.py`.
  Guard tests are checked by deleting the guard and watching the test fail.
  `terminology_helpers.py` holds the shared builders.
- Anchoring and vetting have dedicated edge-case suites (ambiguous quotes, fuzzy
  fallback, unanchorable discard; spell-gate whitelisting, length ratios).
- `scripts/vetting-benchmark.py` measures the spell gate's false-reject rate against
  provider outputs.
- CI (`.github/workflows/backend.yml`) runs the suite with `--cov=app` and junit XML
  output; `scripts/ci-summary.py` renders test counts, failures, and the coverage total
  onto the run's Summary page, and the junit XML plus the HTML coverage report are
  uploaded as run artifacts. On pushes to `main` a follow-up job converts the total
  percentage into shields.io endpoint JSON on the orphan `badges` branch, which the
  README's coverage badge renders.

**Suite performance.** `uv run pytest -q` runs parallel by default
(`pytest-xdist`, `-n auto --dist load` via `addopts`); pass `-n0`
for serial runs when debugging (`--pdb`) or bisecting a suspected
parallelism issue. Per-test isolation is structural — every app is
built on a test-unique `tmp_path` — which is what makes any distribution
mode safe, so the finer `load` mode (dynamic work-stealing across all
workers, rather than pinning a whole file to one worker) is used. Two
test-only accelerators keep the fixed cost per test low:
`tests/conftest.py` runs bcrypt at cost 4 inside the test process
(production stays at 12; deliberately not a config knob), and the
`document_clock` fixture replaces real sleeps for second-precision
timestamp ordering.

### Offline supabase e2e suite (B27)

`uv run pytest` above never touches a real Supabase stack — every supabase-mode
unit test drives `create_app()` through `TestClient` with a `FakeSupabaseGateway`.
That structurally cannot see bugs that only exist under a real server boot: `B14`
shipped with `seed_admin`'s supabase bootstrap calling `asyncio.run()` unconditionally,
which crashed every real `uv run uvicorn app.main:app` deployment because uvicorn
imports the app from *inside* `Server.serve()`'s already-running event loop
(`import_from_string`), not before it as the removed comment assumed — no
`TestClient`-based test constructs its app inside a running loop, so none could
have caught it. The offline e2e suite (`backend/tests_e2e/`) is integration truth
for the whole B14 surface for exactly this reason: it boots the real app as a
uvicorn subprocess against a real local Supabase stack.

Three layers: the stack definition (`supabase/config.toml` and
`supabase/templates/`, a `supabase start`-able local stack with Studio, Realtime,
Storage, Analytics, and the edge runtime disabled — only `api`, `db`, `auth`,
and Mailpit's `local_smtp` run); the wrapper (`scripts/e2e-supabase.sh`, which starts the stack
if it is down, exports the env contract below, and execs `pytest tests_e2e -q -n0`
from `backend/`); and the suite itself (`backend/tests_e2e/`, five flow files —
boot/login, refresh rotation, password change, invite acceptance, password
reset — driving the app over HTTP with no mocking).

**Env contract**, sourced by the wrapper from `supabase status -o env` and
consumed by `tests_e2e/conftest.py`'s `stack` fixture: `FW_SUPABASE_E2E_API_URL`
and `FW_SUPABASE_E2E_MAILPIT_URL` (the stack's REST and Mailpit endpoints);
`FW_SUPABASE_PUBLISHABLE_KEY`, the `sb_publishable_…` key used for user-flow
headers; and `FW_SUPABASE_SECRET_KEY`, which maps to the CLI's legacy
`SERVICE_ROLE_KEY` JWT rather than its `sb_secret_…` opaque key — local GoTrue
rejects `sb_secret_…` as a Bearer admin credential (`bad_jwt`; the hosted
platform's gateway translates it, local Kong does not).

**Isolation model.** The stack is reused across runs for fast iteration
(`scripts/e2e-supabase.sh --down` stops it explicitly) — but a running stack
keeps its boot-time config, so edits to `supabase/config.toml` or
`supabase/templates/` require `--down` first before a fresh `start` will pick
them up. Within a run, every identity is `<role>-<runid>@e2e.local` with an
8-hex-char run id, so repeated runs against the same reused stack never
collide (a second *concurrent* run is instead refused outright by the
port-8001 guard in `app_url`). The scratch app gets a fresh tempfile SQLite
database per run (`tmp_path_factory`), with its `FW_CONFIG_FILE` YAML also
generated fresh per run by `conftest.py` — which is why no static e2e config
file is committed. A session-scoped, best-effort fixture deletes that run's
GoTrue users at teardown — correctness never depends on this cleanup, only
tidiness does.

**What is deliberately not asserted.** The local iat-based access-token
eviction on password change backdates `password_changed_at` by a 60 s
clock-skew leeway, so an access token minted seconds before the change
survives that check by design; asserting it would need a real wall-clock
wait, so the e2e suite only pins the eviction guarantees it *can* observe
without waiting — every outstanding refresh token dies and the old password
stops working — and leaves the iat cutoff itself to the unit suite's
controlled clocks. Similarly, the password-reset throttle blocks silently
(always 204, no observable signal) by design, so the e2e suite exercises the
happy path and defers the throttle's blocking semantics to the unit suite,
which owns the bulk of adversarial token cases (malformed, expired,
wrong-type) that it can construct directly but the e2e suite would have to
wait or forge for; the e2e suite keeps only two zero-cost smoke cases
(garbage bearer, stale `token_hash`). Refresh-token reuse is a related case,
but with an inverted shape: GoTrue honors the *immediate* parent refresh token as retry
tolerance regardless of `refresh_token_reuse_interval` (0 included) — the
reuse response carries the identical child refresh token rather than a 401 or
a forked session — so a 401-on-reuse assertion is unachievable against real
GoTrue. `test_sessions.py` pins the property that actually holds instead:
reuse cannot fork a second session family.

**Operational limits.** GoTrue's default email rate limit (30 mails/hour) is
not configurable on this Mailpit-backed local stack — the CLI only exports
`GOTRUE_RATE_LIMIT_EMAIL_SENT` when a real SMTP config is present. At two
mails per run (invite + reset), that budget is exhausted after roughly 15
runs in an hour, after which the Mailpit client's `wait_for_message` times
out waiting for mail that GoTrue silently declined to send; the remedy is
`scripts/e2e-supabase.sh --down` followed by a fresh `start`, not a retry
loop. Separately, `[auth.rate_limit]` widens `sign_in_sign_ups`,
`token_verifications`, and `token_refresh` well past GoTrue's human-sized
defaults, because one run alone issues on the order of 16 password grants.

**Environment caveats.** colima only shares `$HOME` into its VM; bind-mounting
from outside it (e.g. `/private/tmp`) silently yields empty root-owned
directories in the container, so the checkout must stay under `$HOME` for the
stack's containers to see the repo. And `config.toml`'s path-valued keys do
not share a base: `signing_keys_path` resolves relative to the `supabase/`
directory, while `content_path` on the email templates resolves relative to
the project root — both verified against CLI 2.114.0, not documented
behavior. That signing-key file also cannot be produced by simple shell
redirection: once `signing_keys_path` is declared, `supabase gen signing-key`
reads the declared file before writing and hard-errors if it is absent, so
the wrapper pre-seeds an empty JSON array and lets the CLI write the file
itself with `--yes`.

## Container deployment (B17)

Design source: `docs/superpowers/specs/2026-08-02-single-container-design.md`. The
container image bundles the built frontend and the backend behind a single origin,
with a wizard owning the persisted config volume.

**Config resolution.** `load_settings()` (`app/core/config.py`) resolves the config
file in a fixed order: an explicit `config_file` argument first (used by tests and
one-off scripts), then the `FW_CONFIG_FILE` environment variable, then the
repo-relative `backend/config.yaml` default. The container entrypoint sets
`FW_CONFIG_FILE=/config/config.yaml`, so the wizard-generated file on the mounted
`/config` volume wins over the baked-in default without either side having to know
about the other. The fly.io layer (`deploy/fly/`) deploys the released image with
`manage_schema: false` against hosted Supabase, with config delivered via fly.toml's
`[[files]]` and secrets via `fly secrets` (B16, #57; see
[docs/fly-deployment.md](fly-deployment.md)).

**Env file and trusted proxies (B21, #78 / B26, #86).** `FW_ENV_FILE` (default:
`fabulous.env` next to the config file, i.e. `dirname(FW_CONFIG_FILE)`) is applied by
the entrypoint only for variables not already set in the real environment — real env
vars always win. A malformed line (no `=`, or not a valid shell identifier) is fatal:
`exit 78` naming the file and line number only, never the key or value, so a
mis-pasted secret never reaches the logs; CRLF line endings are tolerated.
`FW_TRUSTED_PROXIES` is opt-in: when set, the entrypoint adds `--proxy-headers
--forwarded-allow-ips "$FW_TRUSTED_PROXIES"` to the `uvicorn` invocation, so
`request.client.host` — and the login-throttle key derived from it — sees the real
client IP behind a reverse proxy instead of collapsing to the proxy's own address;
unset, uvicorn's default trust list applies — loopback only, or the standard
`FORWARDED_ALLOW_IPS` env var — so forwarded headers from external peers are still
rejected. `FW_CONFIG_FILE` and
`FW_SETUP_CONFIG_DIR` are independent knobs: relocating the config file does not
relocate the wizard's output directory, so a deployment that moves one must move the
other too, or set `FW_ENV_FILE` explicitly.

**`fabulous.sh serve`.** The wrapper pre-checks the target host port with `nc`
(skipped if unavailable) and exits 75 on a squatted port — some Docker backends
(colima) accept publishing an already-bound host port without failing, so the
container would otherwise silently lose the port to whatever's already listening. It
then `docker pull`s the image, falling back to the cached local image with a warning
when offline, prints the image's `org.opencontainers.image.version` label if present,
and only then runs the container.

**Single-origin serving.** When `frontend.dist_dir` is set, `create_app()` mounts the
built Vite assets at `/assets` and registers a `GET /{full_path:path}` catch-all that
serves `index.html` for any unmatched path (the SPA's client-side router takes it from
there), except paths starting with `api` — those stay a JSON 404 instead of falling
back to HTML. Rather than resolving the requested path against `dist_dir` at request
time, the catch-all is structurally taint-free: at mount time it walks `dist_dir` once
into a `{relative_path: absolute_path}` map, and the route body only ever does a dict
lookup against that map (falling back to `index.html` on a miss) — no request-derived
path is joined onto the filesystem, so there is no path for a traversal segment to
escape through. This route is registered last, after every `/api` router, so FastAPI's
registration-order route matching always gives real API routes priority over the
catch-all.

**The embed surface** (`/embed`, `/embed.html`, `/embed/*`, spec B43) is served by the
same catch-all as its own branch, checked before the generic map lookup: when
`dist/embed.html` exists (built by the frontend's multi-page Vite config — see
[frontend-architecture.md](frontend-architecture.md)), a request for one of those three
path shapes returns that file with `Content-Security-Policy: frame-ancestors …` built
from `settings.embed.allowed_ancestors` (`'none'` when the list is empty). Every other
HTML response from the catch-all — the main SPA's `index.html` fallback, for any path —
carries `Content-Security-Policy: frame-ancestors 'none'` unconditionally, so the main
app is never frameable regardless of the embed config; a non-HTML file resolved from the
`spa_files` map (a real asset with a non-`.html` suffix) gets no CSP header at all, since
only page loads need `frame-ancestors`. `settings.embed.allowed_ancestors` is read once
at mount time (with `embed_available = embed_page.is_file()`), not per-request.

**The wizard.** `app/setup_wizard.py` owns the `/config` directory end to end: each
run regenerates both `fabulous.env` (secrets, written with `0o600` permissions) and
`config.yaml` (non-secret config, layered onto the baked-in template) completely,
rather than patching them in place, so a re-run that switches providers can never
leave a stale key behind. `embed.allowed_ancestors` (spec B43) is the one documented
exception: the wizard never prompts for it, so an existing (dict-shaped) value is read
back from the config being replaced and merged onto the fresh template output — the
only key that survives a re-run this way; see `test_setup_wizard.py::TestReRun`'s embed
tests for the guards this leans on (a non-mapping `embed:` value falls back to the
template default rather than crashing; an explicit empty list is preserved, not
treated as absent). `run_wizard()` takes its config/template directories as
arguments and accepts injectable `input_fn`/`getpass_fn`/`fetch_models` callables
(defaulting to `input`, `getpass.getpass`, and `fetch_ollama_models`, a `/api/tags`
fetch — `check_ollama` no longer exists), which is what lets the test suite drive
the wizard's prompts without a real terminal or network access. The wizard also
generates the full `routing.languages` table for the chosen provider (B24, #81):
for a commercial provider, the quality/balanced/cheap tier columns come from a
verified per-provider model mapping while the local tier runs on Ollama; the config
carries `providers.ollama_base_url` pointing at the host (`host.docker.internal`),
hand-edits preserved on re-runs, so the local tier reports available once host Ollama
is reachable from the container (B25, #84); for Ollama itself, the strong and fast
models picked from the live `/api/tags` list cover quality/balanced and cheap/local
respectively. Like the rest of the config, this table is regenerated whole on
every run, never patched — `embed.allowed_ancestors` is the exception (see above).

**Version reporting.** `GET /api/health` reports `version` from the `FW_APP_VERSION`
environment variable (falling back to `"dev"` when unset). The Dockerfile sets it from
the `APP_VERSION` build arg, and the release workflow passes the pushed git tag as
that arg — the tag is the single source of truth for the version string an operator
sees, not a version pinned anywhere in source.

**Image layer ordering.** The Dockerfile orders its layers by change frequency to
maximize registry build-cache hits: OS packages, then Hunspell dictionaries, then
Python dependencies synced from the lockfile alone, then the spaCy/GiNZA models
(installed via the locked `models` dependency group so their transitive dependencies
can't drift between builds), and only then the application code. Editing app code
therefore busts just the final layer, leaving the multi-gigabyte model layer cached.

# Test data for terminology T2.0

Golden test data for
`docs/superpowers/specs/2026-11-29-terminology-t2-0-exact-matching-design.md`
(issue #230), section 9, and the appendix of
`docs/superpowers/specs/2026-12-22-terminology-t2-0b-protected-spans-design.md`
(issue #241). A test termbase and 344 cases: 291 on the regular and the
boundary cases of exact and casing matching, 53 on protected spans and
fitted suggestions. The tests read these files, so they must not be
deleted or moved. They were fixed with the designs and are changed only
together with a decision on them.

"Today" in these files means the checker before #241 for the documents
with `own_line` and before #230 for the other nine. The cases de-028,
de-081, de-083 and en-079 changed with #241: their `finds_today` is the
result both before #230 and before #241. The suggestions of de-063,
en-046, en-054, fr-031 and it-026 changed with #241.

## Files

| File | Content |
|---|---|
| `termbase.json` | The test termbase |
| `cases.json` | The cases, grouped into documents |
| `findings-today.json` | Findings of the checker before the change, per document |
| `findings-expected.json` | Findings expected after the change, per document |
| `seed.py` | Loads termbase and documents into a running server |

In the JSON files the invisible characters are written as escapes:
`\u00a0` no-break space, `\u202f` narrow no-break space, `\u00ad` soft
hyphen, `\u200b` zero-width space, `\u0308` combining diaeresis. Keep
them that way when editing.

A finding in the two findings files has the fields `severity`,
`category`, `source`, `message`, `suggestions`, `suggestions_base_form`
and `span`, and the findings of a document are sorted by start, end and
message. Two fields are left out because they differ in every database:
`id` and `rule_id`. The tests check on the raw findings that `rule_id`
names the term whose text was matched.

## Termbase

`termbase.json` holds four domains. Each has a name, a description and a
list of concepts. A concept is the body of
`POST /api/domains/{id}/concepts`.

| Domain | Concepts | Purpose |
|---|---|---|
| T2.0 test: exact and casing | 81 | No term has a switch on. German, English, French, Spanish, Italian, Japanese, Chinese |
| T2.0 test: inflections and compounds | 7 | Terms with "Also match inflected forms" and "Also match inside compounds", German and English. Shows how the exact pass and the passes of T2 meet |
| T2.0b test: forbidden terms | 17 | Terms reported for #241. German, English, Japanese, Chinese |
| T2.0b test: approved terms | 10 | Approved terms only, which protect the text they cover. German, English, Japanese, Chinese |

## Cases

`cases.json` holds fifteen documents. A document names its language and
the domain it is checked with (`domain`), or several (`domains`, sent in
that order).

| Document | Language | Cases | `=` | `+` | `-` | Standalone | Needs |
|---|---|---|---|---|---|---|---|
| `de` | German | 95 | 40 | 25 | 30 | 6 | nothing |
| `en` | English | 80 | 30 | 23 | 27 | 5 | nothing |
| `fr` | French | 34 | 18 | 7 | 9 | 3 | nothing |
| `es` | Spanish | 25 | 11 | 8 | 6 | 3 | nothing |
| `it` | Italian | 27 | 11 | 7 | 9 | 3 | nothing |
| `ja` | Japanese | 5 | 3 | 0 | 2 | 0 | model |
| `zh` | Chinese | 4 | 2 | 0 | 2 | 0 | model |
| `de-switches` | German | 11 | 9 | 1 | 1 | 0 | model and dictionary |
| `en-switches` | English | 10 | 7 | 1 | 2 | 0 | model and dictionary |
| `de-suggestions` | German | 17 | 8 | 9 | 0 | 0 | model and dictionary |
| `en-suggestions` | English | 2 | 0 | 2 | 0 | 0 | model and dictionary |
| `de-protection` | German | 23 | 7 | 16 | 0 | 0 | model and dictionary |
| `en-protection` | English | 5 | 1 | 4 | 0 | 0 | model and dictionary |
| `ja-protection` | Japanese | 4 | 2 | 2 | 0 | 0 | model |
| `zh-protection` | Chinese | 2 | 1 | 0 | 1 | 0 | model |

The `suggestions` documents use the forbidden terms only, the
`protection` documents both #241 domains. The `protection` documents
give the same hits with the domains in either order.

A case has these fields:

| Field | Content |
|---|---|
| `id` | Document key and running number |
| `note` | What the case is about |
| `text` | The text of the case. It can contain line breaks |
| `finds` | The texts of the findings expected after the change, in the order of their position |
| `finds_today` | The same for today's checker. Present only when it differs from `finds` |
| `differs` | Present when the hits are the same but another field of a finding changes; says which (`suggestions` in the #241 documents) |
| `mark` | `=` same findings before and after in every field; `+` they differ; `-` no finding before or after |

**The text of a document** is built from its cases: each case becomes
`[<id> <mark>] <text>`, and the cases are joined by one empty line. In a
document with `"own_line": true` the label stands on a line of its own,
so that it is no neighbour of the text and a case can begin with a link
definition.
The positions in the two findings files refer to this text. `compose`
in `seed.py` is the reference, and `seed.py` checks on every run that
every expected finding lies where the text has it.

**Standalone texts** are checked on their own, not as part of the
document. They cover what a label in front of the text would hide: a
term at the very start or end of a text. They have `note`, `text`,
`finds` and, where it differs, `finds_today`.

## How the expectations were checked

For #241 the "today" results were recorded on 2026-12-22, before any
change to the checker. `findings-today.json` holds them for the six new
documents, and no test writes that file.

The rest of this section is about #230.

On 2026-11-29, on the branch of the design:

- Today's checker gave `findings-today.json`, and for every case and
  standalone text the hits stated for today.
- A prototype of sections 5.1 to 5.5 of the design, put in place of
  `_check_regex` and `_casing_regex`, gave `findings-expected.json` and
  the hits stated in `finds`. The prototype, kept in a comment on
  #230, no longer runs: it patches the two functions the
  implementation removed.
- For every case marked `=`, the findings of both runs were equal in
  every field.

Versions: spaCy 3.8.16; the `sm` models for English, German, French,
Spanish, Italian and Chinese 3.8.0; `ja_ginza` 5.2.0 with
`sudachidict-core` 20260428; spylls 0.1.7 with the dictionaries in
`backend/dictionaries/`. The five documents that need nothing do not
depend on these versions.

## Regenerating the expected findings

The checker itself now produces `findings-expected.json`. After a
decision that changes expected findings, run from `backend/`:

```sh
FW_UPDATE_TERMINOLOGY_GOLDEN=1 uv run pytest tests/test_terminology_golden.py::test_regenerate_expected
```

The test checks all documents and rewrites the file, with the
escapes listed under Files; without the variable it is skipped. Update
`finds` of the affected cases to match, then review the diff of both
files.

## Seeding a server

Start the scratch server as `docs/scratch-server.md` describes, then run
from the repository root:

```sh
python3 backend/tests/data/terminology_t2_0/seed.py
```

It signs in with the account of the scratch recipe (other account:
`FW_SEED_EMAIL`, `FW_SEED_PASSWORD`; other server: `--url`), creates the
four domains and 35 documents: one per document above, named
"T2.0 test: de" or "T2.0b test: de-protection" and so on, and one per
standalone text. Each document has its domains selected. The script stops without changing anything
when a domain of that name exists. The seeded domains and documents
are copies; deleting them on a server does not affect the tests.

In the editor, the mark in front of each case says what to expect.
Before the change, the cases marked `+` show today's result, which the
case states in `finds_today` (no finding, where the field is an empty
list).

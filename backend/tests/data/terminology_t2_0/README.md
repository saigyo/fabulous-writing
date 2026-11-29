# Test data for terminology T2.0

Golden test data for
`docs/superpowers/specs/2026-11-29-terminology-t2-0-exact-matching-design.md`
(issue #230), section 9. A test termbase and 291 cases that cover the
regular and the boundary cases of exact and casing matching. The tests
read these files, so they must not be deleted or moved. They were fixed
with the design and are changed only together with a decision on it.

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

`termbase.json` holds two domains. Each has a name, a description and a
list of concepts. A concept is the body of
`POST /api/domains/{id}/concepts`.

| Domain | Concepts | Purpose |
|---|---|---|
| T2.0 test: exact and casing | 81 | No term has a switch on. German, English, French, Spanish, Italian, Japanese, Chinese |
| T2.0 test: inflections and compounds | 7 | Terms with "Also match inflected forms" and "Also match inside compounds", German and English. Shows how the exact pass and the passes of T2 meet |

## Cases

`cases.json` holds nine documents. A document names its language and
the one domain it is checked with.

| Document | Language | Cases | `=` | `+` | `-` | Standalone | Needs |
|---|---|---|---|---|---|---|---|
| `de` | German | 95 | 44 | 21 | 30 | 6 | nothing |
| `en` | English | 80 | 33 | 20 | 27 | 5 | nothing |
| `fr` | French | 34 | 19 | 6 | 9 | 3 | nothing |
| `es` | Spanish | 25 | 11 | 8 | 6 | 3 | nothing |
| `it` | Italian | 27 | 12 | 6 | 9 | 3 | nothing |
| `ja` | Japanese | 5 | 3 | 0 | 2 | 0 | model |
| `zh` | Chinese | 4 | 2 | 0 | 2 | 0 | model |
| `de-switches` | German | 11 | 9 | 1 | 1 | 0 | model and dictionary |
| `en-switches` | English | 10 | 7 | 1 | 2 | 0 | model and dictionary |

A case has these fields:

| Field | Content |
|---|---|
| `id` | Document key and running number |
| `note` | What the case is about |
| `text` | The text of the case. It can contain line breaks |
| `finds` | The texts of the findings expected after the change, in the order of their position |
| `finds_today` | The same for today's checker. Present only when it differs from `finds` |
| `differs` | Present when the hits are the same but another field of a finding changes; says which |
| `mark` | `=` same findings before and after in every field; `+` they differ; `-` no finding before or after |

**The text of a document** is built from its cases: each case becomes
`[<id> <mark>] <text>`, and the cases are joined by one empty line.
The positions in the two findings files refer to this text. `compose`
in `seed.py` is the reference, and `seed.py` checks on every run that
every expected finding lies where the text has it.

**Standalone texts** are checked on their own, not as part of the
document. They cover what a label in front of the text would hide: a
term at the very start or end of a text. They have `note`, `text`,
`finds` and, where it differs, `finds_today`.

## How the expectations were checked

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

The test checks all nine documents and rewrites the file, with the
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
two domains and 29 documents: one per document above, named
"T2.0 test: de" and so on, and one per standalone text. Each document
has its domain selected. The script stops without changing anything
when a domain of that name exists. The seeded domains and documents
are copies; deleting them on a server does not affect the tests.

In the editor, the mark in front of each case says what to expect.
Before the change, the cases marked `+` show today's result, which the
case states in `finds_today` (no finding, where the field is an empty
list).

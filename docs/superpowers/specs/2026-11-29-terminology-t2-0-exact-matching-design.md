# Terminology T2.0: exact and casing matching on the phrase matcher

Issue #230, part of #150. Follow-up to T2
(`2026-11-28-terminology-t2-morphology-design.md`). Roadmap:
`docs/terminology-roadmap.md`. The measurements behind this design are in
the appendix and in the issue comment of 2026-11-29.

## 1. Intent

For English, German, French, Spanish and Italian the terminology checker
finds exact wordings and casing errors with one regular expression per
term, run over the whole text (`_check_regex`, `_casing_regex` and
`_exact_hits` in `backend/app/checkers/terminology.py`). Japanese and
Chinese use one phrase matcher for all terms (`phrase_matches` in
`backend/app/checkers/token_matching.py`).

This design moves the five western languages onto the same phrase
matcher and removes the regular-expression path. Three reasons:

1. **Cost.** The regex path scans the text once per term: 3.7 ms for 100
   terms, 35 ms for 1,000, 348 ms for 10,000 on 4,800 characters. The
   phrase matcher needs 0.02 ms whatever the number of terms. Import (T4)
   can bring in thousands of terms.
2. **Terms that begin or end with a symbol** ("C++", "C#", ".NET",
   "z.B.", "usw.", "etc.") are never found when a space follows, because
   the word-boundary test fails there.
3. **One matching mechanism** for all seven languages instead of two.

## 2. Goals, non-goals, anti-goals

**Goals**

- Exact and casing matching for the five western languages run through
  the phrase matcher. `_check_regex`, `_casing_regex` and the regex
  branch of `_exact_hits` are removed.
- Terms that begin or end with a symbol are found wherever they occur.
- A multi-word term is found when its words are separated by any
  whitespace: several spaces, a line break, a tab, a no-break space.
- The cost of a check no longer grows with the number of terms, after
  the first check of a domain state.
- Exact matching keeps working when no language model is installed.

**Non-goals**

- Any change to the base-form pass and the compound pass of T2.
- Inflected forms inside hyphenated words that the tokenizer keeps
  whole ("Mails" in "E-Mails"). The base-form pass works on the tagger's
  tokens. Section 10 and issue #237.
- Japanese compounds (#227) and spelling variants (#228).
- A rule that a term must or must not be broken across lines
  (protected spaces). Section 5.5 names where it would attach.
- Words divided by a soft hyphen or by a hyphen at a line end.

**Anti-goals**

- A hit that the regex path finds today and the new path does not.
- Any change in the findings for Japanese and Chinese.
- A check that needs a language model where today it needs none.

## 3. Constraints

- The constraints of the T2 design, section 3, apply unchanged: one
  checker run per domain, additive changes to a finding only, a language
  without a model keeps working with exact matching.
- A check runs on the server's event loop: `create_check`
  (`backend/app/api/checks.py`) is an async handler that calls the rules
  checker and the terminology checker directly. While they run, no other
  request is served. This holds today and is not changed here; section
  10 says what it means for this design. Whatever is cached is shared
  between requests.
- spaCy is already a dependency. No new dependency is added.

## 4. Approaches

### 4.1 Which matcher

1. **The phrase matcher (chosen).** It is what Japanese and Chinese use
   and what the issue names. It runs in compiled code and its cost does
   not depend on the number of terms. It does not have to run on the
   tokenizer's document: spaCy builds a document from any word list, so
   the words can be chosen freely (4.2).
2. **The lookup structure of the T2 base-form pass**, extended to exact
   forms. It would handle whitespace and hyphen parts without a prepared
   document, but it is a second matching mechanism next to the phrase
   matcher, which is what this issue sets out to remove.
3. **Keep the regex and combine all terms into one pattern.** One large
   alternation is still slow for thousands of terms and keeps the defect
   with symbols.

### 4.2 Which words the matcher sees

1. **A plain split of the text (chosen).** A run of word characters is
   one word, every other visible character is a word of its own,
   whitespace separates. "Word character" is the class the regex path
   uses today for its boundary test, so a word begins and ends exactly
   where the old path saw a boundary. In the comparison (appendix) this
   variant lost no hit and gained only the wanted ones. It needs no
   tokenizer and no model.
2. **The tokenizer's tokens, split at hyphens.** Closest to the wording
   of the issue. It gains the same hits but loses others, because the
   tokenizer keeps periods and other symbols attached to a word: the
   term "Nr" is not found in "Nr. 5", "etc" not in "etc.", "Handy" not in
   "Handy's", "report" not in "report.pdf", "or" not in "and/or". It
   also needs three additions that the plain split does not: a tokenizer
   that works without a model, a rule against the term "can not" matching
   "cannot" (the English tokenizer splits that word), and a warning for
   terms that are tokenized differently alone and inside a sentence.
3. **Tokenizer rules changed** so that German, Spanish and Italian split
   at hyphens. Ruled out: the tagger would see other tokens than it was
   trained on, which puts the inflection results of T2 at risk.

## 5. Matching

One function serves all seven languages. It takes the text's words with
their positions and the terms' words, and returns for each hit the term
and the character range. The languages differ only in how words are
produced (5.1 and 5.6).

### 5.1 Words of a western text

One pass over the raw text:

- whitespace is skipped (everything Python's `\s` matches, which
  includes the no-break space U+00A0 and the narrow no-break space
  U+202F);
- a run of word characters (Python's `\w`: letters, digits, underscore)
  is one word;
- every other character is a word of its own.

Each word keeps its start and end position in the text.

```
"Der Handy-Vertrag  in\nBetrieb, z.B. C++"
Der | Handy | - | Vertrag | in | Betrieb | , | z | . | B | . | C | + | +
```

The zero-width space and the soft hyphen are neither whitespace nor
word characters, so each is a word of its own. A word that contains one
is therefore not matched, as today.

### 5.2 The word document

spaCy builds a document from the word list. Two facts from the spike:

- A vocabulary created without arguments does not compute the lowercase
  form of a word; every word then compares equal. The vocabulary must be
  created with a lowercase rule, or taken from a language object.
  For the western languages the rule must give the same result for all
  characters that the regex path treats as equal when it ignores case
  (section 8, last row); `str.lower` does not.
- The phrase matcher compares hash values, and these are the same in
  every vocabulary. The text's document can therefore use a vocabulary
  of its own that is discarded after the check, so that no long-lived
  vocabulary grows with every checked text.

### 5.3 Registering the terms

Each term text goes through the same split as the text (5.1). The terms
of a domain and language are registered in three groups, the ones that
`_check_cjk` and `_casing_cjk` use today:

| Group | Compared by | Terms |
|---|---|---|
| reported, case-sensitive | exact spelling | forbidden and deprecated terms with `case_sensitive` |
| reported, other | lowercase | forbidden and deprecated terms without it |
| casing | lowercase | preferred and admitted terms with `case_sensitive` |

Which terms take part is unchanged (`_entry`). A hit is handed to the
pass its group belongs to. The matchers are cached (section 7).

Whitespace at the start or end of a term text is ignored, here and in
the comparisons of 5.5. The store accepts such a text (" login") and
this design does not change what is stored.

### 5.4 Hits

The matchers run once over the word document. Two rules decide which
hits are kept. They are applied in this order; the other order loses a
hit (the term "a-a" in "a -a-a"):

- **Whitespace rule.** Between two neighbouring words of the hit, the
  text has whitespace if and only if the term has whitespace there. How
  much and which kind does not matter. So "in Betrieb" matches across a
  double space and a line break, and "z.B." does not match "z. B.", as
  today.
- **Same-term overlap.** Of two overlapping hits of the same term, the
  one that starts first is kept (the term "a a" in "a a a" is one hit).
  This is what the regex path does.

The character range of a hit runs from the start of its first word to
the end of its last word.

### 5.5 Whitespace inside a matched text

A matched text can now contain a line break or a no-break space where
the term has a space. Therefore:

- The span of a finding and its `text` are the literal text, unchanged.
- Wherever a matched text is compared with a term text (the casing rule
  `_casing_ok`, the accepted wordings of an entry) or quoted in a
  message, every run of whitespace counts as one space. Without this, a
  correctly cased term that is broken across two lines would be reported
  as a casing error.

A later rule for protected spaces attaches to the whitespace rule in
5.4: that is the one place that sees which whitespace stands between
two words of a hit.

### 5.6 Japanese and Chinese

Their words are the tokens of the language's tokenizer, as today, and
they use the same function from 5.3 on. The two rules of 5.4 and the
normalisation of 5.5 do not apply to them: today they report
overlapping hits of the same term, and that stays. Without an installed
model they keep the substring
fallback (`_check_substring`, `_casing_substring`). Their findings do
not change.

Finer segmentations for Japanese compounds (#227) fit this design as
further word lists of the same text run through the same matchers.

## 6. Changes in the checker

- **Passes.** The order of passes and the overlap rules of T2 (section
  6.1 there, `_taken_back`, `_resolve_overlaps`) are unchanged. They
  work on character ranges and do not see how a hit was found.
- **English article rule.** A hit of an English term with
  `match_inflections` goes through `_article_finding`, as in
  `_check_regex` today.
- **Term check in the editor.** `find_term` uses the same function for
  the western languages. The part of speech and base form of a hit are
  still read from the tokens that cover its character range, when an
  analysed document exists.
- **No model.** For the western languages the exact and casing pass use
  neither tokenizer nor pipeline. `NlpRegistry` is not changed.
- **Removed:** `_check_regex`, `_casing_regex`, the regex branch of
  `_exact_hits`.

## 7. Cache

Preparing and registering 10,000 terms took about 325 ms in the spike
(274 ms preparing, 51 ms registering). The matchers are therefore kept
between checks.

- **Key.** The language, how its words are produced (plain split, or
  the name of the tokenizer's model), and for each of the three groups
  of 5.3 its term texts in registration order. The group is part of the
  key because a case-sensitive term that changes from forbidden to
  preferred keeps its text and flag but moves to another group. The key
  is computed from the terms the checker has loaded anyway. A changed
  term gives another key, so the store needs no hook to invalidate
  anything, and two domains with the same terms share an entry.
- **Bound.** The cache is limited by the number of terms it holds over
  all entries, and the least recently used entries are dropped first.
  A limit on the number of entries alone is not enough: the matchers
  for 10,000 two-word terms hold about 33 MB (measured in the plan
  review), and every edit of a large domain leaves its old entry behind
  until it is dropped. Measured on the finished code: about 80 ms to
  build and 22 to 29 MB for 10,000 terms (the 33 MB above and the 325 ms
  of the spike come from the plan review and the spike).
- **Concurrency.** Checks do not overlap today (section 3). The cache
  is still guarded as `TermFormsCache` is, and a matcher is not changed
  after it is built, so that moving the check off the event loop later
  needs no change here.
- **All seven languages** use the cache. For Japanese and Chinese this
  removes the tokenizing of every term on every check.

## 8. Behaviour that changes

| Class | Example | Decision |
|---|---|---|
| Term begins or ends with a symbol | "C++", "C#", ".NET", "z.B.", "usw.", "e.g.", "EE.UU.", "un po'" followed by a space or at the end of the text | Found. Wanted. |
| Multi-word term across other whitespace | "log in" across a line break, "in Betrieb" with two spaces, a no-break space | Found. Wanted. |
| Whitespace in term and text differs in kind | term stored with a no-break space, text with a space | Found, by the same rule. |
| Parts of hyphenated words | "Handy" in "Handy-Vertrag", "Mail" in "E-Mail", "correo" in "correo-e" | Unchanged in all five languages. The loss that the issue describes does not occur with the plain split. |
| "can not" and "cannot" | | Unchanged: no hit. The false hit that the issue describes does not occur. |
| Term text with whitespace at its start or end | "Passwort " | Found like "Passwort". Today it is found only when a word follows, with the space inside the span. |
| Message for a hit with other whitespace than the term | term and text both written with no-break spaces | Same hit; the message now quotes the text with normal spaces (5.5). |
| Letters whose lowercase form differs from what the regex treats as equal | "istanbul" in "İstanbul", "s" in "ſ" (long s), a dotless i, a final sigma | Unchanged: found as before. The matcher compares by the regex engine's own groups of equal characters, not by `str.lower` (decided after the Copilot review of the implementation; first left open here). |

The issue's scope items 2 and 3 are met by 4.2: hyphen parts are matched
by construction, and no tokenizer is needed. Its open point about terms
that are tokenized differently alone and in a sentence does not arise.

## 9. Verification and tests

### 9.1 Golden test data, fixed with this design

The seeded and the baseline termbases are too small to cover the
boundary cases. The directory `backend/tests/data/terminology_t2_0/`
holds a test termbase and 291 cases written for this design. It is
golden test data: it was created together with this document, lives
with the other test data, and the tests read it there. Its `README.md`
describes the format. In short:

| File | Content |
|---|---|
| `termbase.json` | Two domains, 88 concepts in seven languages, in the form the concept API accepts |
| `cases.json` | Nine documents. A case is one short text with the texts of the findings expected after this change, and of today's findings where they differ |
| `findings-today.json` | The findings of today's checker for each document: severity, category, source, message, suggestions, the base-form flag and span |
| `findings-expected.json` | The same for the findings expected after this change |
| `seed.py` | Loads termbase and documents into a running server |

Every case carries a mark, which is also shown in the document text in
front of the case:

| Mark | Meaning | Cases |
|---|---|---|
| `=` | The findings are the same before and after, in every field | 140 |
| `+` | The findings differ: a new hit, another span, or another message | 63 |
| `-` | No finding before or after | 88 |

The data was checked when this design was written. Today's checker
gives `findings-today.json` and, for every case, the hits the case
states for today. A prototype of sections 5.1 to 5.5, put in place of
`_check_regex` and `_casing_regex`, gives `findings-expected.json` and
the hits every case states. All 63 changed cases belong to a class of
section 8 with the decision "found".

Five documents (German, English, French, Spanish, Italian, 261 cases)
need no language model. The Japanese and the Chinese document and the
two documents with switched-on terms need the models and the German
dictionary; the README names the versions the findings were recorded
with.

### 9.2 Before the old path is removed

- With the old path still in place, a test confirms that it gives
  `findings-today.json`. This shows that the data and the test harness
  agree before anything changes.
- The new path must give `findings-expected.json`, and for every case
  and every standalone text the hits stated in `cases.json`.
- A difference is either a defect of the implementation or a decision
  that this design did not take. A decision goes to the author of the
  issue, and the data files are changed only with it.
- The baseline and the seeded termbase give the same findings on both
  paths.

The counts per mark and document are recorded in the pull request.

### 9.3 Permanent tests

- **Test data.** A test runs every document and every standalone text
  of `cases.json` against `findings-expected.json` and the stated hits.
  The files cannot hold a finding's `rule_id`, which names the term and
  differs in every database. The test therefore also checks on the raw
  findings that each one names the term whose text it matched, and that
  no finding carries advice.
  The documents that need a model are marked as the existing pipeline
  tests are.
- **Baseline.** `backend/tests/test_terminology_baseline.py` passes
  with its golden file unchanged.
- **Old path as reference.** The old pattern
  (`\b` + escaped term + `\b`) stays in the tests as a reference
  function. Over the test corpus, the new path returns the same hits for
  every term that contains no whitespace and begins and ends with a word
  character, and at least the reference's hits for every other term,
  except a term stored with whitespace at its start or end. The corpus
  is the texts of `cases.json`. The letters of the last row of section
  8 have tests of their own, and one test compares the matcher's rule
  with the regex engine for every character.
- **No model:** the five documents that need no model give their
  expected findings with a registry that has no models.
- **Cache:** a second check of the same domain state builds no matcher;
  a changed term text or case flag builds a new one, and so does a
  case-sensitive term that changes from forbidden to preferred; the
  bound evicts.
- **Each rule has a test that fails when the rule is removed:** the
  whitespace rule, the same-term overlap, the normalisation in 5.5, the
  group in the cache key, the exemption of Japanese and Chinese from
  the same-term overlap.
- **Term check:** `find_term` finds a term ending in a symbol and a
  multi-word term across a line break in the example sentence.

The classes of section 8, the cases that must not match and the rules
of 5.5 need no tables of their own; the cases of 9.1 cover them.

### 9.4 Interactive testing

`seed.py` loads the two domains and one document per entry of
`cases.json`, plus one document per standalone text, into a running
server; by default the scratch server of `docs/scratch-server.md`. It
was run against a scratch backend when this design was written, and a
check of each seeded document gave `findings-today.json`. In the editor
the mark in front of each case tells what to expect: a finding as
before, a finding that is new, or none.

## 10. Known limits

- The exact pass and the base-form pass see hyphenated words
  differently where the tokenizer keeps such a word whole: always in
  German and Spanish, for some words in French and Italian. "Mail" is
  found in "E-Mail", the inflected "Mails" in "E-Mails" is not. English
  is not affected, its tokenizer splits at hyphens. Closing this is a
  change to the base-form pass: issue #237, created with this design.
- The same holds for whitespace. A multi-word term is found across a
  line break in its exact form ("user" / "account"), its inflected form
  ("user" / "accounts") is not, because the tagger's document has a
  token for the line break. Found with the test data; added to #237.
- The English article rule does not look across a line break: for
  "a" / "file" the finding covers "file" only. Unchanged.
- A typographic apostrophe is another character than the typewriter
  apostrophe: the term "don't" is not found in "don’t". Unchanged.
- The first check of a domain state builds its matchers on the event
  loop: with 10,000 terms it adds about
  80 ms (about 125 ms in total), during which no other request is
  served. The old path took about 460 ms for 10,000 terms and 46 ms for
  1,000 on every check of such a domain, so this is an
  improvement, not a new cost. Moving the check off the event loop is
  not part of this design; it is issue #240.
- A term that ends in a symbol has no boundary on that side: "C++" is
  also found in "C+++".
- A suggestion that replaces a hit across a line break removes the line
  break.

`docs/backend-architecture.md` describes the new path and these limits.

## 11. Performance

Measured in the spike on 4,800 characters (German, two-word terms):

| Step | 100 terms | 1,000 | 10,000 |
|---|---|---|---|
| Old path, per check | 3.7 ms | 35 ms | 348 ms |
| Preparing and registering the terms, once per domain state | 3 ms | 28 ms | 325 ms |
| Splitting the text and building its document, per check | 0.24 ms | 0.24 ms | 0.24 ms |
| Matching, per check | 0.02 ms | 0.02 ms | 0.02 ms |

Measured again and recorded in the pull request and the logbook:

- Check latency for a 5,000-character document in German and English
  with 100, 1,000 and 10,000 terms: first check and following checks,
  including the time to compute the cache key.
- Runtime of the backend test suite, locally and in CI, before and
  after. An increase of more than 10 % needs a reason in the pull
  request.

## 12. Calls made by the author

These were not discussed explicitly. Each can be changed without
affecting the rest.

1. **The cache key is computed from the term texts**, not from a
   revision of the domain (section 7). The store has no such revision,
   and the key costs about a millisecond for 10,000 terms.
2. **The cache serves Japanese and Chinese as well** (section 7).
3. **The text's document uses a vocabulary that is discarded** after
   the check (5.2).
4. **Of overlapping hits of the same term the first is kept** (5.4).
5. **Whitespace is normalised in comparisons and messages, not in the
   span** (5.5).
6. **A term stored with a no-break space matches a text with a normal
   space and the other way round** (section 8).
7. **The old pattern stays in the tests as a reference** (9.2).
8. **The gap between exact and inflected hits in hyphenated words is
   left to the follow-up issue #237** (section 10).
9. **Whitespace at the start or end of a term text is ignored** in
   matching and comparisons (5.3). The builder check found that the
   store accepts such texts.
10. **Japanese and Chinese are exempt from the same-term overlap**
    (5.6), because they report such hits today.
11. **The cases and the terms of the test data** (9.1) were written by
    the author of this design. `findings-expected.json` comes from a
    prototype, so it also fixes details this design leaves open, such
    as the order of two findings with the same span.

## 13. Delivery

One pull request. It updates `docs/backend-architecture.md`, the
logbook, and the row for #230 in `docs/terminology-roadmap.md`. No
schema change, no change to the API, the web app, the browser extension
or the locales.

## 14. Left to the builder

- Names and signatures of the shared function and of the cache; whether
  `phrase_matches` is extended or replaced.
- How the vocabulary for the western word documents is created.
- Size bound of the cache.
- Whether the words of single terms are cached in addition to the
  matchers.

## Appendix: comparison of the two word lists (2026-11-29)

About 150 pairs of term and text in the five languages, matched without
regard to case, each against the regex path.

**Hits that both variants gain**

- German: "C++", "C#", ".NET", "z.B.", "d.h.", "usw." before a space;
  "in Betrieb" across two spaces.
- English: "C++", "U.S.", "e.g.", "etc." before a space; "can not",
  "log in" and "state of the art" across a line break or two spaces.
- French: "c.-à-d.", "p. ex.". Spanish: "EE.UU.", "p. ej.". Italian:
  "un po'".

**Hits lost with the plain split (variant 1 of 4.2):** none.

**Hits lost with tokenizer tokens split at hyphens (variant 2 of 4.2)**

| Language | Term in text |
|---|---|
| German | "Dr" in "Dr. Müller", "Nr" in "Nr. 5", "Co" in "Co. KG", "ca" in "ca. 5 %", "Std" in "2 Std.", "Abs" in "Abs. 2", "S" in "S. 1", "etc" in "etc.", "Handy" in "Handy's", "report" and "PDF" in "report.pdf", "example" in "example.com", ".NET" in "ASP.NET" |
| English | "Inc" in "Inc.", "St" in "St.", "co" in "Co.", "vs" in "vs.", "i.e" in "i.e.", "report" in "report.pdf", "example" in "example.com", "or" in "and/or", "AT" in "AT&T", "Brien" in "O'Brien" |
| French | "M" in "M. Dupont", "etc" in "etc." |
| Spanish | "Sr" in "Sr. López", "Ud" in "Ud.", "etc" in "etc." |
| Italian | "ecc" in "ecc.", "po" in "po'" |

In addition, variant 2 matched the term "can not" in "cannot" until a
whitespace rule rejected it.

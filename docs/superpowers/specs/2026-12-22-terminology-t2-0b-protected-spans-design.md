# Terminology T2.0b: protected spans, spacing and capitals of replacements

Issue #241, part of #150. Addendum to T2.0
(`2026-11-29-terminology-t2-0-exact-matching-design.md`), to be done
before T2.1 (#227). Roadmap: `docs/terminology-roadmap.md`.

## 1. Intent

A writer should be able to trust a terminology finding and apply it with
one click. Four kinds of finding break that trust today:

1. **An approved term does not protect its own text.** "&" is forbidden,
   "AT&T" is preferred, and "Bei AT&T anrufen." is still reported.
2. **A word replaces a symbol without spaces.** "Müller&Söhne" becomes
   "MüllerundSöhne".
3. **Terms are found inside addresses.** "login" is reported inside
   `https://example.org/login/start`, and the replacement breaks the
   address.
4. **Text in capitals gets a replacement in normal case.** "LOGIN PRÜFEN"
   becomes "Anmeldung PRÜFEN", and "STRASSE" is reported in a line of
   capitals although it is the capital form of the preferred "Straße".

All four are older than T2.0 and were found in its browser trial.

## 2. Goals, non-goals, anti-goals

**Goals**

- A finding inside a longer approved term is not reported, whichever
  domain of the check approves it, and also when the approved term
  stands in the text in an inflected form.
- No terminology finding inside a URL, an email address or the target of
  a Markdown link.
- A suggestion fits its surroundings in spacing and capitals, and the
  finding card shows what one click inserts.

**Non-goals**

- Addresses in the rules checker and the LLM checks. They have the same
  problem; the address module is built so that they can use it later.
- File paths, inline code and HTML attributes.
- Dismissing a single finding.
- Checking all domains in one run, and the hidden errors of #211.
- Showing the writer that a hit was suppressed.

**Anti-goals**

- A finding that disappears for any other reason than the rules below.
- A finding lost because a hit that was later dropped had displaced it.
- A first check that analyses every approved term. That blocks the
  server for about a second per 1,000 terms (section 10).

## 3. Constraints

- The constraints of T2.0, section 3, apply unchanged. In particular a
  check runs on the server's event loop, and a language without a model
  keeps working with exact matching.
- Each domain is checked on its own; `create_check`
  (`backend/app/api/checks.py`) merges the results with
  `taken_back_across` and `drop_duplicates`. That merge stays.
- The text is raw Markdown in the web editor. The browser extension sends
  the visible text of rich-text fields, so link targets do not occur
  there, and the raw content of plain text fields.

## 4. Approaches

1. **Collect first, then check (chosen).** The terms of all selected
   domains are loaded first. Hits are found, weighed against one list of
   protected spans, and only then go through the overlap rules. Correct
   across domains in any order. It separates loading the terms from
   checking them, a moderate change to `TerminologyChecker`.
2. **Filter the combined result at the end.** The smallest change, but a
   hit that is dropped at the end may already have displaced a valid
   warning or casing finding that overlapped it.
3. **Merge all domains into one run.** The cleanest end state, and it
   would cover #211, but it changes which findings appear and in what
   order, well beyond this issue.

**Inflected approved terms.** Three ways were weighed: leave them to a
follow-up issue; analyse every approved term; analyse only those that
matter for the text (chosen, 6.3). The second costs 8 to 12 seconds on
the first check of 10,000 terms, the third about 5 ms.

**Capitals of case-sensitive terms.** The issue wanted a case-sensitive
replacement to keep its spelling. "Anmeldung" is case-sensitive in our
own test data, because a German noun needs its capital, so this would
leave "Anmeldung PRÜFEN". Decided by the author of the issue: the
spelling decides, not the switch (8.2).

## 5. Order of a check

For one request with the terminology checker on:

1. Load the sections of every selected domain that the user may see, once
   per domain.
2. Find the hits of every domain with the passes of today: exact, base
   form, compound, casing. A hit is a term and a character range.
3. Drop the hits that a protected span covers (sections 6 and 7).
4. Drop the hits that already are an approved term in capitals (8.3).
5. Per domain, build the findings and apply `_taken_back` and
   `_resolve_overlaps` as today.
6. Adjust the suggestions to the surrounding text (section 8).
7. Merge the domains as today.

Steps 3 and 4 use the range of the hit itself, not a range that has grown
by an article or a particle. The growth rules do not change. A check of a
single domain through `TerminologyChecker.check` follows the same steps
with that domain's terms only.

The exact order of steps 5 and 6 is open to the builder, as long as the
article rule (T2, 7.2) sees the suggestion it sees today.

## 6. Approved terms protect their text

### 6.1 The rule

An **approved term** is an enforced preferred or admitted term in the
language of the check, in any selected domain the user may see, including
the concept of the hit itself. A candidate term does not protect.

A hit is dropped when it lies entirely inside an occurrence of an
approved term and that occurrence is **longer** than the hit. This holds
for the hits of all four passes, whatever their severity.

- **Equal length does not protect.** A term that is preferred in one
  concept and forbidden in another is still reported.
- **Exception: compounds.** A compound hit covers the whole word, but the
  forbidden term is only a part of it. There an occurrence of the same
  length protects too: with "Vertrag" forbidden inside compounds and
  "Vertragspartner" approved, neither "Vertragspartner" nor
  "Vertragspartners" is reported. Today the first is accepted only when
  the approval is in the same domain, the second never.
- **A partial overlap does not protect.**
- **The existing rule for accepted wordings** (T2, 6.3) stays as it is,
  per domain.

### 6.2 Written forms

An approved term protects where it occurs as written, found by the
matchers of T2.0 with their rules for whitespace and word boundaries. In
Japanese and Chinese it is found on the tokens, so "ログイン画面" protects
"ログイン". Without a model for these two, the substring fallback of today
applies to approved terms as well.

**Case is ignored** when the occurrence is searched, also for a
case-sensitive approved term. In "at&t" the "&" is not reported; the
text gets the casing finding for "AT&T" instead, which today the "&"
finding displaces. For the same reason "visual studio code" gets one
casing finding, not a second one for a shorter approved "Visual Studio".

**Spelling hits are the exception.** A casing hit, and an exact or
base-form hit of a case-sensitive term, is about how a word is spelled; a
compound hit never is. An occurrence covers such a hit only in one of
three cases, tested in this order:

- the approved term is case-sensitive and the occurrence is a written one:
  its own casing check then judges the text;
- the approved term's text contains the matched text of the hit in this
  very case: "Office" in "Microsoft Office" is written as the approved
  term has it;
- the approved term does not have the word only in another case. "Only in
  another case" means that its text contains the matched text of the hit,
  or the stored text of the hit's term, when case is ignored but not when
  case counts.

Whitespace counts as one space in all of these. At a sentence start, as
the casing check defines it, the capital of a matched text whose stored
term starts in lower case is no other spelling: the third case compares
the matched text with its first letter in lower case. So with "user"
forbidden and case-sensitive and "user account" approved, "User accounts
are new." is not reported.

For an occurrence in an inflected form the first case does not apply,
since it never gets a casing finding. One occurrence that qualifies is
enough.
Without this rule a finding would be lost with nothing in its place: with
"E-Mail" preferred, "e-mail" forbidden and "E-Mail-Adresse" approved
without case sensitivity, "e-mail-Adresse" would not be reported at all.

A section without reported and without case-sensitive terms is skipped
today (`_entry` returns nothing). Its approved terms must take part here.

### 6.3 Inflected forms

An approved term also protects where it stands in an inflected form
("user accounts" for "user account"). This applies in the languages of
T2 (English, German, French, Spanish, Italian, Japanese), needs a model,
and does not depend on the switch "Also match inflected forms": the
switch decides what is reported, and protection reports nothing.

Only the terms that matter are analysed:

1. After the address spans and the written forms have been applied, take
   the hits that are left. For each, take the text of the reported term
   and the text matched in the document ("sale" and "sales").
2. The relevant approved terms are those that contain one of these texts
   and are longer: as a run of whole words, or, for a compound hit, as a
   part of a word, with the stems the compound pass uses. In Japanese it
   is enough that the text of the approved term contains the other text.
   Selecting too many terms only costs time. An approved term that
   contains the reported term in a third form is not selected (section
   11).
3. Without a relevant term nothing further happens and no analysis is
   requested.
4. Otherwise the base-form search of T2 (`_base_form_hits`, with
   `TERM_FORMS` and its cache) looks for them in the analysed text. An
   occurrence counts under the tests a base-form hit must pass today
   (part of speech, and the guard for hits that only the dictionary
   supports), without the test for case.
5. The occurrences protect as in 6.1.

A casing hit takes part like a reported one; the term it was found for
is the reported term of step 2.

## 7. Addresses

### 7.1 The rule

A hit that touches an address is dropped, also when it only partly
overlaps. A replacement would damage the address either way.

One exception: a hit that covers the whole address is kept. A domain can
forbid an address itself, for example "info@alt.example.org". Addresses
that overlap count as one, so the hit is dropped in
`[Mail](mailto:info@alt.example.org)`, where it covers only a part of the
link target.

### 7.2 What counts as an address

One recogniser for all languages, on the plain text. It uses no model and
no tokenizer.

| Kind | Recognised by | Examples |
|---|---|---|
| URL | a scheme followed by `://`, any scheme | `https://example.org/login`, `ftp://…` |
| Web address without scheme | `www.` at the start of a word, followed by a letter or digit | `www.example.org/login` |
| Host with path | a host name in lower case with at least one dot, whose last part has two or more letters, directly followed by `/` | `github.com/login` |
| Email address | a local part, `@`, a host name with at least one dot | `login@example.org` |
| Markdown link target | the target in `[text](target)`, `![alt](target)` and in a definition `[name]: target` at the start of a line; also in the form `<target>` | `/login/start.md` |

- **A definition** counts only when nothing but an optional title in
  quotation marks follows its target on the line, and when its name does
  not start with `^`. So neither "[Hinweis]: Login ist nötig." nor a
  footnote ("[^1]: Login") protects the word after the colon.
- **A bare host name is not an address.** "web.de" and
  "support.example.org" in running text are checked as today, because
  they are often names. "Login/Logout" and "and/or" have no dot and are
  not addresses.
- **The text and the title of a link are checked.** Only the target is
  protected: in `[Login](/login "Zum Login")` the first and the last
  "Login" are reported.

### 7.3 Where an address ends

A URL, a web address and a host with path run to the first of:

- whitespace, or one of `<`, `>`, `"`, `` ` ``, `|`, or a typographic
  quotation mark;
- a Japanese or Chinese character, including the punctuation and the
  full-width forms of these scripts;
- a closing bracket `)`, `]` or `}` without its opening bracket inside
  the address.

Then any trailing `.`, `,`, `;`, `:`, `!`, `?`, `…`, `'`, `*`, `_` and `~`
are cut off. So the full stop in "(https://example.org/login)." is not
part of the address, and the bracket in
`https://de.wikipedia.org/wiki/Login_(Informatik)` is.

A Markdown target runs to the first whitespace or to the closing bracket
of the link; brackets inside it are counted, up to eight deep, and escaped
ones are not. Spaces before it are skipped. The form `<target>` ends at
`>` and can contain spaces; its angle brackets are not part of the target.
A link that is not closed on its line has no target, and neither has a
`](` without an opening `[` or inside the title of another link.

The local part of an email address can contain `&` and `*`, but does not
start with them. The address ends after the last part of its host name. Japanese and
Chinese characters belong to neither its local part nor its host.

### 7.4 Placement and cost

The recogniser is a module of its own outside the terminology checker. It
takes a text and returns character ranges. It runs once per request, not
once per domain.

Its cost must grow linearly with the length of the text, also for input
built to slow it down: long runs without an `@`, repeated `](`, repeated
opening brackets. A regular expression that is retried at every position
does not meet this (the comment above `_sentence_start` in
`terminology.py` has the measurements). Tests guard it by counting steps
or comparing two lengths, not by a bound in seconds (#242).

## 8. Suggestions fit their surroundings

The rules of this section apply to every status and casing finding, exact
or inflected, in all languages except Japanese and Chinese, which behave
as today.
The message of a finding does not change; it keeps naming the terms as
they are stored. Suggestions that become equal are shown once.

### 8.1 Spaces

On each side of the replaced text, a space is added to the suggestion
when all three hold:

- the suggestion has a word character at that end,
- the neighbouring character of the text is a word character,
- the replaced text has no word character at that end.

A word character is what `\w` matches except "_", which is markup
there ("Müller _&_ Söhne" gets no spaces), and also a combining mark, which
belongs to the letter before it ("Café&Bar" typed with a combining accent
gets " und ").

| Text | Forbidden, preferred | Suggestion |
|---|---|---|
| "Müller&Söhne" | "&", "und" | " und " |
| "Müller & Söhne" | "&", "und" | "und" |
| "10%" | "%", "Prozent" | " Prozent" |
| "ASP.Net" | casing of ".NET" | ".NET" |

The space is part of the suggestion. The finding card therefore shows a
space at the start or end of a suggestion as "␣". The mark is for the eye
only: it is hidden from screen readers and is not inserted. This is one
change in `frontend/src/sidebar/Sidebar.tsx`; the browser extension shows
the same component.

### 8.2 Capitals

**When a hit stands in capitals.** Text is *in capitals* when it has a
letter with case and no lower-case letter; "ß" does not count as one,
since "STRAßE" is written that way. The hit's neighbours decide:

| Hit | Neighbours to look at | Without any neighbour |
|---|---|---|
| In capitals, and the term is stored in another spelling ("LOGIN" for "Login") | the nearest word on each side | counts as capitals |
| In capitals, and the term is stored in capitals too ("PC") | the nearest two words on each side | does not count |
| Without a letter ("&") | the nearest two words on each side | does not count |

All neighbours found must be in capitals. A neighbour is a word of the
word split with at least two letters, on the same line, outside any
address. Other words are skipped, and so is a word with a fixed spelling
such as "GitHub" (below), which is correct in a line of capitals and says
nothing about the line. Fewer neighbours than the table names
are enough, as long as there is one, or the last column says otherwise.

The second row is needed because abbreviations often stand together. In
"Mit TV, PC, USB und Radio." the nearest neighbours of "PC" are in
capitals, the next ones are not, so the sentence is not.

| Line | Result |
|---|---|
| "LOGIN PRÜFEN", "# LOGIN", "GitHub LOGIN EINRICHTEN" | capitals |
| "Bitte den LOGIN prüfen." | not |
| "DIE STRASSE ist lang." | not, the word after it is not in capitals |
| "PC PRÜFEN" | capitals |
| "Der PC läuft.", "PC" alone on a line | not |
| "MÜLLER & SÖHNE" | capitals: "UND" |

**What happens to the suggestion.** For a hit in capitals the suggestion is
put in capitals, unless it has a fixed spelling. A word has a **fixed
spelling** when it has a capital after its first letter and also a
lower-case letter: "iPhone", "GitHub", "macOS", "VMs". A suggestion with
such a word stays as it is as a whole, so "GitHub Actions" does not become
"GitHub ACTIONS", which the next check would report. "Anmeldung" becomes
"ANMELDUNG", "Visual Studio Code" becomes "VISUAL STUDIO CODE", "Straße"
becomes "STRASSE", "an archive" becomes "AN ARCHIVE". Whether the term is
case-sensitive plays no part. A name such as "Adidas" becomes "ADIDAS";
this is accepted.

Capitals are applied before spaces.

### 8.3 No finding for an approved term in capitals

When a hit stands in capitals (8.2) and its text equals an approved term
of the same section after that term has been put in capitals by the same
rule, the hit is dropped. The same holds when the reported term itself,
put in capitals, equals such an approved term: an inflected or compound
hit ("ALL WEBSITES" with "Website" forbidden and "website" preferred) does
not equal it with its own text. "ẞ", "ß" and "SS" count as equal here.

- "DIE STRASSE IST LANG." is not reported against "Straße".
- "ANMELDUNG PRÜFEN" is no longer a casing error for "Anmeldung".
- "GITHUB EINRICHTEN" stays a casing error, since "GitHub" keeps its
  spelling.
- "Bitte die ANMELDUNG prüfen." stays a casing error.

## 9. What does not change

- Messages, severities, rule ids and the shape of a finding. No change to
  the API, the schema or the locales.
- `drop_duplicates` and `taken_back_across`.
- The term check in the editor (`find_term`). It tests one draft term on
  its example sentence and knows neither other terms nor addresses.
- The LLM checks and the "Suggest fix" action.
- A switch on a preferred or admitted term has no effect, and the hint in
  the editor that says so stays correct.

## 10. Performance

Measured on 2026-12-22 with 5,000 characters, warm pipeline, German and
English:

| Step | Cost |
|---|---|
| Analysis of the text, already done when the rules checker runs | 50 to 60 ms |
| Base forms of 1,000 approved terms, first time | 0.8 to 1.2 s |
| Base forms of 3 relevant terms, first time | 5 ms |
| Search for up to 1,000 terms with a warm cache | 1 to 2 ms |
| Selecting the relevant terms, 10,000 approved and 10,000 reported | 25 ms |

The last row selects against all reported terms. The design selects
against the terms of the hits only, which is less.

- Approved terms are searched on the cached matchers. They count towards
  the bound of the cache (50,000 terms).
- The builder measures a check of 1,000 and 10,000 terms before and after
  with `backend/scripts/measure_terminology_check.py`, and the suite
  runtime. A following check of 10,000 terms may cost at most 10 ms more
  than today's 51 ms; more needs a reason in the pull request.
- **Worst case.** A short forbidden term that occurs in very many
  approved terms ("of") makes all of them relevant. Each then costs about
  1 ms once per process. Accepted.

## 11. Known limits

- An inflected approved term across a line break does not protect
  (#237), and neither does one in a language without an installed model.
- An approved term that contains the forbidden term in another form than
  the stored and the matched one does not protect when it is inflected
  itself.
- Host names in capitals with a path ("GitHub.com/login") and names of
  link definitions (`[text][login]`) are not recognised.
- A Japanese or Chinese part of a URL is not recognised as part of it.
- A lower-case file or package name followed by a slash
  ("node.js/login") is taken for a host with path.
- A replaced symbol in a hyphenated word gets spaces: "F&E-Abteilung"
  becomes "F und E-Abteilung".
- A line that mixes capitals and normal text next to the hit counts as
  normal: "HINWEIS ZUM LOGIN: Bitte warten" suggests "Anmeldung".

## 12. Tests

- **Golden data.** Nine existing cases change: de-028 (the hit in the
  email address goes), de-081 and en-079 (no finding in the URL), de-063,
  en-046 and en-054 (suggestion with spaces), de-083 (no finding), fr-031
  and it-026 (suggestion in capitals). The rules of 8.1 to 8.3 were run
  over all recorded findings in the western languages to get this list.
  Any other difference in `findings-expected.json` is a defect, or a
  decision that goes to the author of the issue. `findings-today.json` keeps the
  findings before T2.0 for these documents.
- **New golden cases.** The appendix fixes texts and expected findings.
  They go into documents of their own with two new domains, so that the
  existing documents keep their termbase. A document can then name more
  than one domain, which `seed.py` and the test helpers must support.
  Their findings of "today" are those before this change. The README
  states this difference, and `seed.py` loads the new documents too.
- **Order of domains.** The cases with two domains give the same result
  with the domains in either order.
- **Each rule has a test that fails when the rule is removed**: longer
  and not equal, the exception for compounds, ignoring case, protection
  across domains, a section with approved terms only, the inflected form,
  the kept hit on a whole address, every row of 7.2, every end condition
  of 7.3, both sides of 8.1, every row of both tables in 8.2, the
  exception for inner capitals, 8.3.
- **A dropped hit displaces nothing**: a warning or casing finding that
  overlaps a dropped error is reported.
- **No analysis without need**: a check without switched-on terms and
  without a relevant approved term requests none; one with irrelevant
  approved terms analyses none of them.
- **No model**: written forms, addresses, spaces and capitals work.
- **Linear cost** of the address recogniser (7.4).
- **Frontend**: a suggestion with a space at its edge shows the mark, has
  an accessible name without it, and inserts the space.

## 13. Calls made by the author

Not discussed explicitly; each can be changed without affecting the rest.

1. Admitted terms protect like preferred ones (6.1).
2. A wrongly cased occurrence protects, except against spelling hits
   (6.2).
3. Protection applies to casing findings too, not only to forbidden and
   deprecated terms (6.1).
4. Protection by an inflected form is always on, not opt-in per term. The
   roadmap's "inflection matching is opt-in per term" is about what is
   reported (6.3).
5. "github.com/login" without a scheme counts as an address; "web.de"
   does not (7.2).
6. A forbidden term that covers a whole address is still reported (7.1).
7. How neighbours decide on capitals, including the lone word on a line
   and abbreviations; a suggestion with one word of fixed spelling stays
   unchanged as a whole (8.2).
8. The mark "␣" on the finding card (8.1).
9. A suppressed hit is not shown to the writer.

## 14. Delivery

One pull request. It updates `docs/backend-architecture.md`,
`docs/frontend-architecture.md`, the README of the golden data, the row
for #241 in `docs/terminology-roadmap.md` and the logbook.

## 15. Left to the builder

- Signatures: how loaded sections, hits and protected spans are passed
  between `create_check` and the checker, and whether several domains
  become one call.
- Whether approved terms get a matcher group of their own or the casing
  group is extended.
- Names of the modules, and how the recogniser is written within 7.4.
- Distribution of the appendix cases over documents, and their marks.

## Appendix: new cases

"Today" was recorded with the checker of 2026-12-22. A finding is written
as text → suggestion.

**Domain 1.** German: "&" → "und"; "Login" → "Anmeldung" (case-sensitive);
"Strasse" → "Straße"; "PC" → "Rechner"; "Mail" (deprecated) →
"Nachricht"; "Vertrag" (inflected forms and compounds) → "Abkommen";
"%" → "Prozent"; "Apfeltelefon" → "iPhone" (case-sensitive);
"support.beispiel.org" → "hilfe.beispiel.org"; "GitHub" preferred,
case-sensitive. English: "user" → "customer", "file" → "archive" and
"sale" → "transaction" (all with inflected forms); "&" → "and". Japanese: "ログイン" → "サインイン";
"GitHub" preferred, case-sensitive. Chinese: "登入" → "登录".

**Domain 2**, approved terms only. German: "AT&T" (case-sensitive),
"GitHub Actions" (case-sensitive), "Mail-Server" (admitted),
"Vertragspartner". English: "user account", "sales report", "file format"
(admitted), "AT&T" (case-sensitive). Japanese:
"ログイン画面". Chinese: "登入器".

| Text | Today | Expected |
|---|---|---|
| Bei AT&T anrufen. | & → und | none |
| Bei at&t anrufen. | & → und | at&t → AT&T |
| Müller&Söhne liefern. | & → und | & → " und " |
| Müller & Söhne liefern. | & → und | unchanged |
| Der Rabatt beträgt 10%. | % → Prozent | % → " Prozent" |
| Unser Mail-Server steht. | Mail → Nachricht | none |
| Auf den Mail-Servern läuft es. | Mail → Nachricht | none |
| Mail an den Mail-Server. | Mail → Nachricht, twice | the first only |
| Unser Vertragspartner zahlt. | Vertragspartner | none |
| Die Rechte des Vertragspartners gelten. | Vertragspartners | none |
| Der Handyvertrag endet. | Handyvertrag | unchanged |
| Siehe https://example.org/login/start dort. | login → Anmeldung | none |
| Siehe (https://example.org/login). | login → Anmeldung | none |
| Siehe https://example.org. Login folgt. | Login → Anmeldung | unchanged |
| Siehe www.example.org/login dort. | login → Anmeldung | none |
| Siehe github.com/login dort. | github → GitHub, login → Anmeldung | none |
| Der Login/Logout klappt. | Login → Anmeldung | unchanged |
| An login@example.org senden. | login → Anmeldung | none |
| Siehe [Login](/login/start.md). | Login, login → Anmeldung | the first only |
| Siehe [Hilfe](/a "Login"). | Login → Anmeldung | unchanged |
| [hilfe]: /login/start.md | login → Anmeldung | none |
| [^1]: Login ist nötig. | Login → Anmeldung | unchanged |
| [Hinweis]: Login ist nötig. | Login → Anmeldung | unchanged |
| Unter support.beispiel.org gibt es Hilfe. | support.beispiel.org → hilfe.beispiel.org | unchanged |
| Siehe https://support.beispiel.org/a dort. | support.beispiel.org → hilfe.beispiel.org | none |
| LOGIN PRÜFEN | LOGIN → Anmeldung | LOGIN → ANMELDUNG |
| LOGIN | LOGIN → Anmeldung | LOGIN → ANMELDUNG |
| Bitte den LOGIN prüfen. | LOGIN → Anmeldung | unchanged |
| DIE STRASSE IST LANG. | STRASSE → Straße | none |
| DIE STRASSE ist lang. | STRASSE → Straße | unchanged |
| MÜLLER & SÖHNE | & → und | & → UND |
| PC | PC → Rechner | unchanged |
| PC PRÜFEN | PC → Rechner | PC → RECHNER |
| Mit TV, PC, USB und Radio. | PC → Rechner | unchanged |
| ANMELDUNG PRÜFEN | ANMELDUNG → Anmeldung | none |
| Bitte die ANMELDUNG prüfen. | ANMELDUNG → Anmeldung | unchanged |
| GITHUB EINRICHTEN | GITHUB → GitHub | unchanged |
| GITHUB ACTIONS EINRICHTEN | GITHUB → GitHub | GITHUB ACTIONS → GitHub Actions |
| GitHub LOGIN EINRICHTEN | LOGIN → Anmeldung | LOGIN → ANMELDUNG |
| DAS APFELTELEFON LADEN | APFELTELEFON → iPhone | unchanged |
| The user account is new. | user → customer | none |
| Two user accounts are new. | user → customer | none |
| The users have an account. | users → customers | unchanged |
| Two sales reports exist. | sales → transactions | none |
| Many file formats exist. | file → archive | none |
| OPEN A FILE NOW | A FILE → An archive | A FILE → AN ARCHIVE |
| Our R&D team. | & → and | & → " and " |
| ログイン画面を開く。 | ログイン → サインイン | none |
| ログインしてください。 | ログイン → サインイン | unchanged |
| https://example.org/ログインを開く。 | ログイン → サインイン | unchanged |
| https://github.comを開く。 | github → GitHub | none |
| 请使用登入器。 | none | unchanged |
| 不要使用登入功能。 | 登入 → 登录 | unchanged |

In the new documents the label of a case (`[de-suggestions-001 +]`) stands
on a line of its own. On the same line it would be a neighbour in the
sense of 8.2, and a link definition would no longer be at the start of its
line.

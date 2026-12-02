# Danish, Swedish and Norwegian Bokmål — feasibility

Date: 2026-12-02. Scope: research only, no implementation. Question: how much
work is it to add Danish (`da`) as a checked language, and does it pay to add
Swedish (`sv`) and Norwegian Bokmål (`nb`) in the same project?

Method: primary sources (model metadata, dictionary files, licence files,
official language-council and statute pages), plus two hands-on tests run on
2026-12-02 against this repo's own stack: the three Hunspell dictionaries loaded
with `spylls`, and the three small spaCy pipelines run in a throwaway
environment. The test sentences were written by a non-native speaker, three per
language. They show what the tools do; they are not an accuracy evaluation.

## Bottom line

1. **Feasible with the existing stack, for all three languages.** spaCy ships
   small pipelines for `da`, `sv` and `nb` in the 3.8 line we already use, and
   the dictionary repository we already pin has Hunspell dictionaries for all
   three. Both loaded and worked in our code without changes to the libraries.
2. **Decided on 2026-12-02: no native-speaker reviewers are available, so the
   three languages rely mainly on language-model checks; a small rule pack per
   language is written from official sources and validated by machine; and the
   user interface is to be translated into all three.** §8 to §10 describe the
   resulting scope.
3. **The code work is small and almost identical for the three languages.** It
   is a list of per-language tables and install scripts (§1). Doing the wiring
   for three languages costs little more than doing it for one.
4. **A rule pack of about 10 to 14 rules per language is feasible without a
   reviewer, within limits.** Structural rules, closed grammar confusions
   documented by the language councils, and officialese lists published by
   official bodies can be written and checked against their sources. Word lists
   that depend on tone (fillers, hype words, anglicisms) cannot, and are left
   out of the first pack. Every rule cites a source and is run over the
   treebank of its language to measure false alarms (§8).
5. **The deterministic parts that need no language judgement are in scope**:
   the spaCy pipeline (sentences, tokens, lemmas for terminology) and the
   Hunspell spelling gate on model suggestions. The gate matters more here than
   elsewhere, because it is the main independent check on what the model
   proposes.
6. **Two gaps need a decision, not just wiring.** `pyspellchecker`, our first
   spelling gate, ships no list for any of the three (§4). And compound-aware
   terminology matching is German-only today, while all three languages build
   compounds as freely as German (§3).
7. **The small spaCy models are enough for this scope.** Larger ones exist
   (Danish: medium, large, transformer; Swedish and Norwegian: medium and large
   only), but they mainly improve parsing, and the planned rules avoid
   dependency patterns for Danish and Swedish anyway (§2, §8).
8. **LanguageTool is not a shortcut.** It has 78 XML rules for Danish, 32 for
   Swedish and spell checking only for Norwegian, with no rule activity (§6).
9. **The language models are not the constraint.** Claude Sonnet ranks in the
   top 12 of roughly 150 models for all three languages on EuroEval (§7). The
   same benchmark's acceptability datasets give us a way to measure our own
   checks without a native speaker (§9).
10. **Nynorsk is out of scope.** spaCy has a tokenizer for `nn` but no trained
    pipeline.

## 1. What is language-specific in the backend today

Everything a new language touches, from reading the code:

| Area | Where | Work per new language |
|---|---|---|
| Language code | `Language` enum, `backend/app/core/models.py:30` (also drives config validation and the dictionary file-name table in `app/nlp/dictionaries.py`) | one enum member |
| spaCy pipeline | `NlpSettings.models`, `backend/app/core/config.py:200`; `models` dependency group and `[tool.uv.sources]` in `backend/pyproject.toml`; `backend/scripts/install-models.sh` | one entry each |
| Hunspell dictionary | `backend/scripts/install-dictionaries.sh` (fixed list `en\|de\|fr\|es\|it`), `Dockerfile:40`, `scripts/curated-licenses.yaml` plus a licence text file | one entry each, licence text verified |
| Frequency spelling gate | `_SPELL_LANGUAGES`, `backend/app/checkers/llm/vetting.py:19` | **no data available**, see §4 |
| Rule catalogue | `backend/rules/<lang>/` | a sourced pack of about 10 to 14 rules (§8) |
| Prompts and names | `app/checkers/llm/prompts.py`, `app/api/languages.py`, `app/setup_wizard.py:60` | one entry each |
| Seeds | `app/services/seed_profiles.py`, `app/services/seed.py` | profile texts and sample terms |
| Terminology forms | `INFLECTION_LANGUAGES` in `app/checkers/term_forms.py:15`; compounds gated to German in `term_check.py:196` and `terminology.py:597`; German linking elements in `compounds.py` | see §3 and §8 |
| Model guidance | `docs/model-recommendations.md` | a paragraph, see §7 |

The interface language is independent of the checked language. Translating the
interface is a separate piece of work in the frontend, described in §10.

For scale, the existing rule packs hold 29 (en), 25 (de), 22 (ja), 17 (fr, es,
it) and 14 (zh) rules. Most are regular-expression rules (`existence`,
`substitution`, `occurrence`, `repetition`); the German pack has 9
`token_pattern` rules that need the spaCy pipeline, the French, Spanish and
Italian packs 2 to 4 each.

## 2. spaCy pipelines

Figures from the published model metadata for version 3.8.0 (`META`). All four
require spaCy `>=3.8.0,<3.9.0`, which matches our pin. German is the reference.

| | `de_core_news_sm` | `da_core_news_sm` | `sv_core_news_sm` | `nb_core_news_sm` |
|---|---|---|---|---|
| Size | 13 MB | 11 MB | 12 MB | 11 MB |
| Licence | MIT | CC BY-SA 4.0 | CC BY-SA 4.0 | MIT |
| Training data | TIGER | UD Danish DDT v2.8, DaNE | UD Swedish Talbanken v2.8, SUC 3.0 | UD Norwegian Bokmaal v2.8, NorNE |
| Has a `tagger` | yes, 55 STTS tags | no | yes, 133 SUC tags | no |
| POS accuracy | 98.0 | 95.0 | 94.9 | 96.7 |
| Morphology | 90.7 | 93.7 | 94.1 | 95.2 |
| Lemma | 97.5 | 94.4 | 94.9 | 96.8 |
| Dependencies, unlabelled / labelled | 92.0 / 89.9 | 80.0 / 75.6 | 81.8 / 76.4 | 88.1 / 84.8 |
| Sentence boundaries (F) | 94.8 | 88.1 | 92.6 | 92.6 |

The test sets differ per language, so the columns are not strictly comparable,
but the gap in dependency accuracy for Danish and Swedish is too large to be an
artefact.

All three use the trainable (edit-tree) lemmatizer, confirmed by loading them.

### Larger models

The complete list of official pipelines for these languages, from the model
repository's file listing and spaCy's own language table. There is no
transformer pipeline for Swedish or Norwegian, and nothing newer than 3.8.0.

| Pipeline | Size | POS | Lemma | Dependencies, labelled |
|---|---|---|---|---|
| `da_core_news_sm` | 11 MB | 95.0 | 94.4 | 75.6 |
| `da_core_news_md` | 40 MB | 96.3 | 94.5 | 77.7 |
| `da_core_news_lg` | 540 MB | 96.4 | 95.3 | 78.8 |
| `da_core_news_trf` | 420 MB | 98.6 | 95.7 | 87.2 |
| `sv_core_news_sm` | 12 MB | 94.9 | 94.9 | 76.4 |
| `sv_core_news_md` | 63 MB | 96.3 | 95.4 | 78.3 |
| `sv_core_news_lg` | 218 MB | 96.4 | 95.6 | 78.7 |
| `nb_core_news_sm` | 11 MB | 96.7 | 96.8 | 84.8 |
| `nb_core_news_md` | 40 MB | 97.3 | 97.1 | 86.1 |
| `nb_core_news_lg` | 542 MB | 97.4 | 97.2 | 86.1 |

Medium and large add one to two points on tagging and parsing and less than one
on lemmas. Only the Danish transformer model closes the parsing gap, and it
needs `spacy-transformers` and is much slower on CPU. For Swedish there is no
official model that parses well; the larger ones stop at about 79.

With the scope decided in §9 the pipeline is used for sentence boundaries,
tokens, lemmas and rules on part of speech and morphology, not for dependency
rules in Danish and Swedish (§8). Lemma accuracy barely changes with model
size, so the small models are the reasonable choice, as for our other
languages.

Licences: CC BY-SA 4.0 for Danish and Swedish is new to the project but milder
than what we already ship as separate model packages (Italian is CC BY-NC-SA
3.0, Spanish GPL 3.0, per `THIRD-PARTY-NOTICES.md`).

### What the smoke test showed

Run with NER excluded, as `NlpRegistry` does. Throughput was about 18,000 tokens
per second for each model on the development machine, the same order as the
existing small models.

- **`TAG` is a copy of `POS` for Danish and Norwegian.** `tok.tag_` returned
  `NOUN`, `VERB`, `AUX`. Rules that match on fine-grained tags, as the German
  passive rule does with `VVPP`, have no equivalent there and must use `POS`
  plus `MORPH`. Swedish has real fine-grained tags (`NN|UTR|SIN|DEF|NOM`,
  `VB|PRS|SFO`), so a Swedish rule file and a Danish rule file for the same
  idea will look different.
- **Danish passive is unreliable.** In "Rapporten blev skrevet af udvalget, og
  beslutningen træffes i morgen", `træffes` came back with lemma `træffes`,
  `VerbForm=Inf|Voice=Act`, and `blev` as a plain `aux` with `Voice=Act`. A
  Danish passive rule has to match the surface pattern (a form of `blive` plus
  a participle; verbs ending in `-s` outside a deponent list), not `Voice=Pass`.
- **Swedish and Norwegian passive is marked.** `skrevs`, `fattas` and `tas` all
  carried `Voice=Pass`, with `nsubj:pass` on the subject.
- **Swedish lemmas were wrong in three places in three sentences**: `skrevs` to
  `skreva` (should be `skriva`), `utskottet` to `utskotte` (`utskott`), and
  `igår` analysed as a verb with lemma `igå`. Rules keyed on `LEMMA` need a
  literal fallback for irregular verbs.
- **Norwegian punctuation lemmas are `$,` and `$.`**, not the character itself.
  Any shared pattern that matches punctuation by lemma would miss.
- **Norwegian exposes the optional forms.** `boka` and `boken` both got lemma
  `bok`, with `Gender=Fem` and `Gender=Masc`. That is exactly what a
  consistency rule needs (§8).
- **Typical errors are visible in the tags.** "liker og lese" came back as
  `og` (`CCONJ`) followed by an infinitive; "burde cykler" as a modal followed
  by a present-tense verb; "till de" as a preposition followed by the subject
  form. Each can be written as a `token_pattern` rule.
- **Split compounds come back as two nouns.** "kunde service afdeling" was
  tagged `NOUN NOUN NOUN` in all three languages, with unreliable dependency
  labels. See §8.

spaCy also has `noun_chunks` iterators for all three languages; on the split
compound sentences they produced wrong chunks, which is expected for wrong input.

### Models outside the official spaCy set

| Option | Evidence | Fit |
|---|---|---|
| DaCy (Danish) | Apache-2.0. Three transformer pipelines, version 0.2.0: labelled 87.0 / 88.3 / 90.8 and lemma 94.7 / 94.2 / 95.9 for small / medium / large (`DACY-META`). The library is maintained (v2.10.0 of 2026-11-29, `DACY`) | **not usable as is**: the model packages declare spaCy `>=3.5.2,<3.6.0`, we are on 3.8 |
| KBLab Swedish pipeline | MIT, transformer-based, tag accuracy 98.2, labelled 88.3 (`KBLAB`) | **not usable as is**: declares spaCy `>=3.0.6,<3.1.0` |
| Stanza | Apache-2.0 code. Release 1.15.0 lists packages for `da`, `sv`, `nb` and `nn` (`STANZA-RES`). Published scores (v1.5.1, UD 2.12): labelled 86.6 (da), 87.9 (sv), 91.9 (nb); lemma 97.9, 97.9, 98.6 (`STANZA`) | the only clearly better option for Swedish, and the only one for Nynorsk. It is a second NLP runtime (PyTorch). `spacy-stanza` bridges it into spaCy; its last release is 1.0.4 from October 2023 (`SPACY-STANZA`) |

These become relevant only if hand-written dependency rules are taken up later
(§8) and the small models turn out too weak for them.

## 3. Hunspell dictionaries

All three are in `wooorm/dictionaries` at the revision we already pin
(`8cfea406`), so `install-dictionaries.sh` only needs three more names.

| | `da` | `sv` | `nb` |
|---|---|---|---|
| Upstream | Stavekontrolden, version 2.8.034 of 2023-11-01 | Göran Andersson's Swedish dictionary, via LibreOffice extensions | spell-norwegian v2.2 |
| Licence | GPL-2.0 OR LGPL-2.1 OR MPL-1.1 | LGPL-3.0 | GPL-2.0 |
| `.dic` entries | 173,515 | 153,714 | 334,169 |
| `.dic` size | 3.7 MB | 2.3 MB | 5.3 MB |
| Compounding in `.aff` | begin / middle / end flags, `ONLYINCOMPOUND`, minimum 2 | begin / middle / end flags plus 13 `COMPOUNDRULE` lines | one `COMPOUNDFLAG`, minimum 4 |

The licences are of the same kind as the dictionaries we already download at
build time (German is GPL-2.0 or GPL-3.0, Italian GPL-3.0), so the existing
arrangement holds: downloaded on demand, never committed, listed in
`scripts/curated-licenses.yaml`.

A `nn` (Nynorsk) and a `sv-FI` (Finland Swedish) dictionary also exist there.

Freshness: LibreOffice's own repository (`LO-DICT`) has newer data for two of
the three.

- Danish: Stavekontrolden 2.9.101 of 2026-06-07 with 179,979 entries, same
  three licences.
- Norwegian: version 3.0 with 708,615 Bokmål word forms, rebuilt from the full
  forms of Norsk ordbank (CC BY 4.0) and the new headwords of the 2018–2024
  dictionary revision, with the spell-norwegian affix file (GPL v2). That is
  twice the pinned list and from a better source.
- Swedish: the same maintainer and licence (LGPL 3) as the pinned copy.

The LibreOffice files were not loaded in the smoke test. They are the place to
go if the pinned copies turn out thin, at the cost of a second download source
in `install-dictionaries.sh`.

### What the smoke test showed

Loaded with `spylls` 0.1.7 through our own `_lookup_stems`:

- Load time 0.5 s (da), 0.9 s (sv), 1.5 s (nb), once per process.
- Correct inflected forms were accepted and misspellings rejected in all three.
- **Compounds not listed as entries were accepted and decomposed**:
  `sprogteknologi` to `sprog` + `teknologi`, `kundtjänstavdelning` to `kund` +
  `tjänst` + `avdelning`, `programvaruutveckling` to `programvaru` +
  `utveckling` (the Swedish linking form is handled by the dictionary).
  Slowest lookup was 35 ms (a Danish compound); typical lookups were under 1 ms.
- **Stems are dictionary entries, not lemmas.** Irregular forms are entries of
  their own: Danish `bøgerne` gave `bøger`, `skrevet` gave `skrevet`; Swedish
  `böckerna` gave `böcker`. Norwegian stems are noisy (`skrevet` gave `skrev`,
  `skreve`, `skrive`; `bøkene` gave `bok`, `bøk`). This is the same limitation
  the stem lookup has today and it stays a supplement to the spaCy lemma.

`spylls` itself has had no release since January 2022 and no commit since
March 2024 (`SPYLLS`). That is an existing dependency risk, not a new one.

### Compound-aware terminology

`is_compound_of` in `app/checkers/compounds.py` finds a term inside a longer
word by checking that the remainder is a dictionary word, allowing German
linking elements. The algorithm fits the Scandinavian languages; the linking
elements do not. Each language needs its own list (commonly described: `-s-`
and `-e-` in Danish and Norwegian; `-s-` in Swedish, plus first elements that
change their final vowel, as in `gata` to `gatu-`). The Swedish vowel change is
not a plain infix and needs a small extension. Because many common compounds
are listed as whole entries (`arbejdsmarkedspolitik`, `gatukök`), the
dictionary's own decomposition cannot replace this substring approach. For
Danish, COR (§5) lists the compound-initial form of a word as a form of its own
(its documentation gives `fedesvine-` as an example), which would be an exact
source for the Danish linking forms.

## 4. Frequency spelling gate

`vet_candidates` first asks `pyspellchecker` whether a word is known, then lets
Hunspell rescue valid inflections and compounds. If `pyspellchecker` has no
list for the language, the whole gate is skipped.

`pyspellchecker` ships lists for en, es, fr, pt, de, it, ru, ar, eu, lv, nl and
fa. There is none for Danish, Swedish or Norwegian (checked in the installed
package).

Options:

1. **Let Hunspell be the only gate for these languages (recommended).** A small
   change in `_unknown_words`. The measured lookups are fast enough, and the
   document whitelist already protects names that occur in the text. The
   existing `backend/scripts/vetting-benchmark.py` can measure how often valid
   suggestions get held back.
2. Build frequency lists in `pyspellchecker`'s format. Sources: the
   OpenSubtitles-based lists in `hermitdave/FrequencyWords` (`da`, `sv`, `no`;
   content CC BY-SA 4.0, from 2018, subtitle language) or `wordfreq` (data
   frozen at about 2021, project sunset). More work, and a licence obligation
   for data we would redistribute.

## 5. Full-form lexicons

Not needed for parity. They matter if we later want what `lemminflect` gives us
for English: generating the inflected forms of a replacement term, or a lemma
lookup that does not depend on the statistical lemmatizer.

| Language | Resource | Content | Licence |
|---|---|---|---|
| Danish | COR, Det Centrale Ordregister (Dansk Sprognævn) | lemmas and all inflected forms with stable ids, tab-separated; version 1.5.1.0 corresponds to Retskrivningsordbogen 5.1 | the extension resources are CC0; licence of the core file not confirmed |
| Swedish | SALDO morphology (Språkbanken Text) | 128,036 entries with full paradigms, XML | CC BY 4.0 |
| Norwegian | Norsk ordbank, Bokmål (Språkbanken, Nasjonalbiblioteket) | 154,824 lemmas with full forms | CC BY |

## 6. Existing grammar checkers

- **LanguageTool** (table for version 6.6, dated 2025-03-27): Danish 78 XML
  rules and no Java rules; Swedish 32 XML and 2 Java rules; both with zero rule
  changes in the preceding six months. Norwegian is listed as "spell checking
  only (no grammar checks)". German, for comparison, has 5,224 XML rules. A
  LanguageTool sidecar (see `2026-08-24-languagetool-integration.md`) would add
  almost nothing for these languages.
- **Constraint-grammar checkers** exist for all three (GrammarSoft's DanProof
  for Danish, KTH's Granska for Swedish, the University of Oslo's
  constraint-grammar work for Bokmål). Search results only; licences,
  availability and maintenance were not checked. They are separate rule
  formalisms and runtimes, so they would be reference material for rule ideas
  at most.

The practical reading: there is no open rule set to import. Our own packs would
be the main deterministic coverage, as they are for the other languages.

## 7. Language-model quality

EuroEval (formerly ScandEval) started as a benchmark for exactly these
languages. Figures from its published result tables, last updated 2026-04-17.
The score is the leaderboard's mean rank score across all tasks: per dataset,
1 plus the distance to the best model in pooled standard deviations, averaged
over datasets and tasks. Lower is better, 1.0 would be best on everything.
Position is the row in the table.

| Model | Danish (152 models) | Swedish (144) | Norwegian (145) |
|---|---|---|---|
| Claude Sonnet 4.5, thinking | 4th, 1.20 | 1st, 1.18 | 6th, 1.39 |
| Claude Sonnet 4.6 | 9th, 1.29 | 5th, 1.31 | 10th, 1.49 |
| Claude Haiku 4.5 | 29th, 1.52 | 27th, 1.62 | 43rd, 1.98 |
| Gemma 4 31B (instruct) | 2nd, 1.16 | 3rd, 1.22 | 3rd, 1.33 |
| Mistral Small 3.1 24B | 17th, 1.36 | 10th, 1.38 | 24th, 1.72 |
| Gemma 3 12B (instruct) | 27th, 1.49 | 32nd, 1.66 | 32nd, 1.83 |
| Qwen3 8B | 57th, 1.82 | 53rd, 1.90 | 58th, 2.16 |
| Gemma 3 4B (instruct) | 71st, 2.08 | 81st, 2.34 | 82nd, 2.53 |

Reading:

- The hosted default is fine. The table predates the Claude 5 models the app
  now defaults to; there is no reason to expect them to be worse.
- For local use the size threshold is higher than for German or French. Models
  of 24B and up are in the top quarter; the 4B to 8B models we recommend as
  small all-round choices sit in the middle of the table. Scores are relative
  to the other models on the same table, so they do not compare across
  languages.
- The benchmark includes a linguistic-acceptability task per language (ScaLA),
  which is the closest to our use, but the rank covers all tasks (sentiment,
  entities, reading comprehension, summarisation, knowledge and others). It is
  an indication of language competence, not a measurement of correction quality.
- The ScaLA datasets (`scala-da`, `scala-sv`, `scala-nb`) are built from the
  Universal Dependencies treebanks: the treebank sentences count as correct,
  and incorrect ones are made by removing a word or swapping two neighbouring
  words, with part-of-speech rules ensuring the result is really wrong. §9 uses
  this for our own measurement.

## 8. Rule packs

Decided on 2026-12-02: a small rule pack per language is in scope even without
native reviewers, written from official sources and validated by machine. This
section describes what such a pack contains and how the missing reviewer is
compensated. The packs would be drafted by the language model that also writes
the code, not by a speaker of the languages, and the note treats that as a
limit to be managed rather than ignored.

### What can be written reliably, and what cannot

| Tier | Kind of rule | Basis | In the first pack |
|---|---|---|---|
| A | Structural rules: sentence length, repeated words, passive voice, the impersonal `man`, future tense and "please" in instructions, exclamation marks and capitals | ports of existing rule designs; little language judgement | yes |
| A | Closed grammar confusions with a clear pattern | documented by the language councils, visible in the tagger output (§2) | yes |
| B | Officialese word lists | taken from published official lists, not from intuition | Norwegian and Swedish yes; Danish only if a list is found |
| C | Tone-dependent word lists: fillers, hype words, anglicisms | drafted from general knowledge of current usage | no, or only inside the opt-in use-case packs |
| D | Rules that need engine work: split compounds | new check type with a dictionary lookup | follow-up |

Tier C is where a native reader would most often disagree, and there is no
source to settle a disagreement. Rules carrying `pack:` are off unless a
profile enables the pack, so `marketing` and `blog` are the place for them if
they are wanted at all.

The first pack would hold about 10 to 14 rules per language. The existing
packs hold 14 (Chinese) to 29 (English).

### Candidate rules

Shared designs, one file per language:

| Rule | Check type | Notes |
|---|---|---|
| Long sentence | `occurrence` | no word list |
| Repeated word | `repetition` | no word list |
| Passive voice | `token_pattern` | Swedish and Norwegian: `Voice=Pass`. Danish: a form of `blive` plus a participle, and `-s` verb forms outside a list of deponent verbs, because the Danish pipeline does not mark the `-s` passive (§2) |
| Impersonal `man` | `existence` | same word in all three languages |
| Future tense in instructions | `token_pattern` | `vil` / `kommer att` / `kommer til å` plus infinitive; `techdocs` pack |
| "Please" in instructions | `existence` | `venligst` / `vänligen` / `vennligst`; `techdocs` pack |
| Exclamation marks, capitals | `existence` | language-independent |

Language-specific:

| Language | Rule | Source | Notes |
|---|---|---|---|
| Danish | present-tense `-r` after a modal or after `at` (`burde cykler`, `at kører`) | `SPROGET-R` | the unrestricted case (`han køre`) is too noisy for the small model |
| Swedish | `de` where `dem` is required, after a preposition; `dem` used as an article (`dem här lärarna`) | `ISOF-DE` | `dom` is accepted in informal text, so it is at most a suggestion |
| Swedish | officialese | `SVARTA-LISTAN` | written for legal language; the list itself marks many replacements as "often" or "sometimes", so suggestion level |
| Norwegian | `og` for `å` before an infinitive | `SPRAKRADET-OG` | only after verbs that take an infinitive complement (`prøve`, `begynne`, `like`). The council lists correct uses of `og` before an infinitive (`ut og stjele`), so an unrestricted rule would be wrong |
| Norwegian | consistent choice among optional forms (`boka` / `boken`, `selv` / `sjøl`) | `SPRAKRADET` | fits the existing `consistency` check type: variants by `MORPH` (`Gender=Fem` against `Gender=Masc` on definite singular nouns) and by word pairs |
| Norwegian | officialese | `KANSELLISTEN` | "avoid" and "write instead" pairs with examples, such as `besitte` to `ha`, `forefinnes` to `finnes` |

Known but not planned for the first pack, because the pattern needs more than
part of speech and morphology or the norm is less clear-cut: Danish `ligge` /
`lægge`, `hans` / `sin`, `ad` / `af`, `nogen` / `nogle`, and "one word or
several" (`SPROGET-ORD`); Swedish `var` / `vart`, `sin` / `hans`; Norwegian
`da` / `når`, `enda` / `ennå`.

Rules have to be written around what the small pipelines get wrong (§2):
Danish and Norwegian have no fine-grained tags, Swedish lemmas fail on
irregular verbs, and dependency labels are unreliable in Danish and Swedish.
In practice that means `POS` and `MORPH` patterns with literal word forms, and
no `dependency` rules for Danish and Swedish.

### Compensating for the missing reviewer

1. **Every rule cites its source** in the rule file: a language-council page or
   an official list. A rule without a source is not included. This turns "is
   this rule right?" into "does the rule say what the source says?", which can
   be checked without speaking the language.
2. **Examples come from outside where possible.** `bad` examples from the
   source page when it gives them; `good` examples from real edited text. The
   catalogue test then does not rest on sentences written by the same author as
   the rule.
3. **Each grammar rule is run over the treebank for its language.** The
   Universal Dependencies treebanks behind the spaCy models are edited text, so
   a grammar rule should fire there almost never, and every hit is presumed a
   false alarm until explained. A rule that keeps firing is narrowed or dropped.
4. **Rules about a grammatical category are scored against the treebank's own
   annotation.** For passive voice the treebank marks which verbs are passive,
   so the rule's hits and misses can be counted automatically.
5. **Severity stays at `suggestion`**, except for the closed grammar cases.
6. **A second model from a different vendor reads the messages and examples.**
   It does not replace a reader; it is a cheap way to catch slips in short
   sentences.
7. **The languages are marked as preview**, with a way to report a wrong rule.

What these steps do not give: confidence that a message reads naturally, that
a rule matches current usage where the norm is moving (Swedish `dom`), or that
the choice of rules is what a native writer would consider the important ones.
The likely failure is a rule that looks slightly off to a native speaker, not
one that damages a text.

Licence point for step 2: the Danish and Swedish treebanks are CC BY-SA 4.0,
the Norwegian one is CC0 (per the model metadata, §2). Running rules over a
downloaded treebank in a development script is unproblematic. Copying treebank
sentences into rule files in this MIT-licensed repository is not, for Danish
and Swedish. For those two the `good` examples should come from the source
pages' own examples or be written fresh.

### Split compounds (follow-up)

Writing `kunde service` for `kundeservice` is the best-known writing error in
all three languages, and a spelling checker cannot see it because both parts
are words. The smoke test suggests a workable check: two adjacent nouns whose
concatenation, with or without a linking `s`, is accepted by the Hunspell
dictionary. None of the seven current check types can consult a dictionary, so
this needs a new check type or a predicate, and tuning against false alarms on
the treebank. It is worth doing after the first packs exist, since it is the
one rule users of these languages will expect.

### Demand

Plain language is partly a statutory requirement, which is relevant for the
`techdocs` and public-sector style of use: Sweden's Language Act requires
public-sector language to be "vårdat, enkelt och begripligt" (§ 11), and
Norway's Language Act, in force since 2022-01-01, requires public bodies to use
"eit klart og korrekt språk som er tilpassa målgruppa" (§ 9).

## 9. Scope and approach

Decisions taken on 2026-12-02:

| Question | Decision |
|---|---|
| Native reviewers | None available. The three languages rely mainly on language-model checks |
| Rule packs | A small pack per language, sourced and machine-validated (§8) |
| Interface | To be translated into all three languages (§10) |
| Model size | Small pipelines; larger ones bring little for this scope (§2) |

### In scope

1. **Wiring for all three languages in one change**: `Language` enum, prompts,
   display names, setup wizard, seed profiles. The seed texts are in the
   checked language and have to be machine-translated like the interface.
2. **spaCy small pipelines.** They give sentence boundaries, tokens and lemmas.
   Inflection-aware terminology matching (`INFLECTION_LANGUAGES`) should be
   switched on per language only after measuring it the way the existing
   languages were measured; the lemma accuracy of 94 to 97 % and the Swedish
   lemma errors in the smoke test are the reason for caution.
3. **Hunspell as the only spelling gate** on model suggestions (§4). It is the
   main deterministic check on model output, so it should not be skipped.
4. **A rule pack per language** as described in §8, Danish first, together
   with a development script that runs a pack over the treebank of its language
   and reports hits per rule. The script is shared by the three languages and
   is what makes the packs defensible.
5. **Interface translation** (§10).
6. **Model guidance** in `docs/model-recommendations.md` (§7): the hosted
   default is suitable; for local use, recommend larger models than for the
   other European languages.

### Out of scope for the first version

- Tone-dependent word lists (fillers, hype words, anglicisms) and the grammar
  topics without a clean pattern (§8). An unsourced rule flags correct text
  with full confidence and nobody on the team can tell.
- The split-compound check (§8), which needs a new check type.
- Compound-aware terminology (§3). It does not depend on a reviewer, because it
  only decides whether a user's own term occurs inside a longer word, but it
  needs per-language linking forms.

The last two are sensible follow-ups once the languages are live.

### Measuring quality without a native speaker

The ScaLA datasets (§7) give labelled sentences for all three languages:
treebank sentences known to be correct, and corrupted versions known to be
wrong. Running our own check on a sample gives two numbers per language and
model: the share of corrupted sentences that get a finding, and the share of
correct sentences that get one. The second is the one users feel, since it
means flagging good text.

Limits: the corruptions are only missing and swapped words, not the errors
people really make (§8), and the text is treebank material, mostly news. It
measures whether the check is sane in the language, not whether its advice is
good. Whether a suggestion reads naturally cannot be measured this way at all.

This measures the model checks. The rule packs have their own validation (§8).

It would be honest to show these languages as a preview in the language list,
with a note that they have not been reviewed by native speakers.

### Remaining open points

- Norwegian is offered as Bokmål only. The display name should say so, for
  example "Norsk (bokmål)". Nynorsk would need Stanza (§2).
- Whether to take the newer LibreOffice dictionaries for Danish and Norwegian
  instead of the pinned ones (§3).

## 10. Interface translation

How the frontend is organised (`frontend/src/i18n/`):

- `LOCALES` and `LOCALE_NAMES` in `messages.ts` list the interface languages.
  Each has one catalogue file of about 440 lines and roughly 400 entries
  (`de.ts`, `fr.ts`, …), registered in `catalogs` in `index.ts`.
- The `Messages` interface makes a missing entry a compile error, so a new
  catalogue is complete or it does not build.
- Entries with parameters are functions, so each language controls its own
  word order and plural forms. Danish, Swedish and Norwegian have a singular
  and a plural like English and German; no new plural logic is needed.
- `detectLocale` picks the interface language from the browser's preference
  list by primary subtag. Norwegian browsers may report `no` as well as `nb`,
  so `no` should map to `nb`.
- `register.test.ts` pins informal address for German, French, Spanish and
  Italian. All three Scandinavian languages address the user as `du` as a
  matter of course, so the policy carries over without a choice to make.
- The browser extension's own source does not use the catalogues; its panel
  shows the frontend. Nothing separate to translate there was found.

Work: three new catalogue files, three entries in `LOCALES`, `LOCALE_NAMES` and
`catalogs`, and the `no` alias. `i18n.test.ts` needs new examples: it currently
uses `da` and `sv` as its unsupported locales for the English fallback.

Without native reviewers the catalogues will be machine-translated. Ways to
limit the damage: translate from both the English and the German catalogue and
compare; translate back and compare with the source; keep a glossary of the
product's own terms (profile, finding, rule pack, term base) fixed per language
before translating. Interface text is short and repetitive, which suits this,
but mistranslated domain terms are the likely failure and only a reader of the
language will find them. A visible way to report translation errors would be
worth having.

## Sources

- `META` — spaCy model metadata, `explosion/spacy-models`, files
  `meta/{da,sv,nb,de}_core_news_{sm,md,lg}-3.8.0.json` and
  `meta/da_core_news_trf-3.8.0.json`; the list of available pipelines from the
  repository's file tree:
  https://github.com/explosion/spacy-models/tree/master/meta
- Model wheels used in the smoke test:
  https://github.com/explosion/spacy-models/releases (tags
  `da_core_news_sm-3.8.0`, `sv_core_news_sm-3.8.0`, `nb_core_news_sm-3.8.0`)
- spaCy language table (`nn` listed without models) and the `nn` language
  class (tokenizer files only):
  https://github.com/explosion/spaCy/blob/master/website/meta/languages.json ,
  https://github.com/explosion/spaCy/tree/master/spacy/lang/nn
- Hunspell dictionaries, files `index.aff`, `index.dic`, `license`,
  `readme.md` under `dictionaries/{da,sv,nb}` at revision `8cfea406`:
  https://github.com/wooorm/dictionaries/tree/8cfea406b505e4d7df52d5a19bce525df98c54ab/dictionaries
- `LO-DICT` — https://github.com/LibreOffice/dictionaries , files
  `da_DK/README_da_DK.txt`, `da_DK/da_DK.dic`, `no/README`, `no/nb_NO.dic`,
  `sv_SE/LICENSE_sv_SE.txt`
- `SPYLLS` — https://pypi.org/project/spylls/ , https://github.com/zverok/spylls
- pyspellchecker — https://github.com/barrust/pyspellchecker ; bundled lists
  checked in the installed package (`spellchecker/resources/`)
- hermitdave/FrequencyWords — https://github.com/hermitdave/FrequencyWords
- wordfreq — https://github.com/rspeer/wordfreq
- `STANZA` — https://stanfordnlp.github.io/stanza/performance.html ,
  https://github.com/stanfordnlp/stanza
- `STANZA-RES` — `resources_1.15.0.json` in
  https://github.com/stanfordnlp/stanza-resources
- `SPACY-STANZA` — https://pypi.org/project/spacy-stanza/
- `DACY` — https://github.com/centre-for-humanities-computing/DaCy (releases)
- `DACY-META` — `meta.json` of
  https://huggingface.co/chcaa/da_dacy_small_trf , `…_medium_trf`, `…_large_trf`
- `KBLAB` — `meta.json` of https://huggingface.co/KBLab/swedish-spacy-pipeline
- COR — https://ordregister.dk/ , https://ordregister.dk/doc/COR-README.html
- SALDO morphology — https://sprakbanken.se/en/resources/saldom
- Norsk ordbank, Bokmål —
  https://www.nb.no/sprakbanken/ressurskatalog/oai-nb-no-sbr-5/
- LanguageTool language table — https://dev.languagetool.org/languages
- EuroEval result tables, files `leaderboards/{danish,swedish,norwegian}_all_simplified.csv`
  and `leaderboard_configs/*.yaml`: https://github.com/EuroEval/leaderboards
- EuroEval rank score and ScaLA datasets, files `src/frontend/md/methodology.md`
  and `src/frontend/md/datasets/{danish,swedish,norwegian}.md`:
  https://github.com/EuroEval/EuroEval
- `SPROGET-R` — https://sproget.dk/typiske-problemer/r-problemer/
- `SPROGET-ORD` — https://sproget.dk/typiske-problemer/et-eller-flere-ord/
- `ISOF-DE` — https://frageladan.isof.se/faqs/25461
- `SPRAKRADET` —
  https://sprakradet.no/spraklova/sporsmal-og-svar/sporsmal-og-svar-offisiell-rettskriving/
- `SPRAKRADET-OG` —
  https://sprakradet.no/godt-og-korrekt-sprak/rettskriving-og-grammatikk/a-eller-og/
- `KANSELLISTEN` —
  https://sprakradet.no/godt-og-korrekt-sprak/praktisk-sprakbruk/kansellisten/
- `SVARTA-LISTAN` — Statsrådsberedningen, SB PM 2011:1:
  https://www.regeringen.se/rapporter/2011/10/pm-20111/
- Sweden, Språklag (2009:600) § 11 —
  https://www.riksdagen.se/sv/dokument-och-lagar/dokument/svensk-forfattningssamling/spraklag-2009600_sfs-2009-600/
- Norway, Lov om språk § 9 — https://lovdata.no/dokument/NL/lov/2021-05-21-42

## Not verified

- Accuracy of the pipelines on our kind of text. The published figures are on
  treebank test sets; the smoke test is nine sentences by a non-native writer.
- The linking elements per language in §3, the unplanned rule candidates in §8
  and the word forms named in the candidate tables (`venligst`, `kommer att`
  and so on) are from general knowledge, not from a cited source. The same
  holds for two statements in §10: that `du` is the normal address in all three
  languages, and that Norwegian browsers may report `no`.
- `ISOF-DE`, `SPRAKRADET`, `SPRAKRADET-OG`, `KANSELLISTEN` and `SVARTA-LISTAN`
  were read as search-result extracts, not fetched in full. The size of the
  two officialese lists and the terms under which their entries may be reused
  in rule files are not checked.
- No official Danish officialese list was found in one search; that is not
  proof that none exists.
- That the treebanks mark passive voice consistently enough to score a passive
  rule against them (§8), and the size of the treebanks.
- The rule count of 10 to 14 per language is an estimate from the candidate
  tables, not the result of writing the rules.
- The constraint-grammar checkers in §6: search results only.
- The LibreOffice dictionaries were read (readme, entry counts) but not loaded
  with `spylls`; load time and behaviour of the 708,615-entry Norwegian list
  are unknown.
- COR: entry count and licence of the core file. The readme describes the
  format and the compound-initial forms but states no licence.
- Stanza: the licences of the individual model packages (the resource index
  has no licence field), and current scores; the table is for v1.5.1.
- Download sizes of the DaCy models.
- Whether Denmark has a statutory plain-language requirement comparable to
  Sweden's and Norway's; the Danish orthography act could not be fetched.
- Memory use of the three pipelines and the effect on container image size
  beyond the published model sizes.

# Japanese Spelling Variants — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One switch per Japanese term makes the checker find the word's other spellings: on a preferred term every spelling that is not accepted, on a forbidden or deprecated term all of them.

**Architecture:** A new module compares words by the tokenizer's normalized form, reading and kanji, through an index of all switched-on terms of a domain. The checker turns its hits into findings and fits them into the existing protection and overlap rules. The switch is stored like `match_compounds`; the term check and the editor follow.

**Tech Stack:** Python 3.13, spaCy 3.8 with `ja_ginza`, pytest; SQLite and Postgres; React 19, TypeScript, vitest.

**Spec:** `docs/superpowers/specs/2026-12-26-terminology-t2-2-japanese-spellings-design.md`

## Global Constraints

- **Branch:** `terminology-t2-2-japanese-spellings`. Never commit to `main`. Stage files by name.
- **No new dependency.**
- **A term without the switch gives the same findings as before.** The recorded data in `backend/tests/data/terminology_t2_0/` and `terminology_baseline.json` does not change.
- **The switch has an effect for Japanese only** and is stored for every language.
- **Gates:** backend, from `backend/`: `uv run pytest -q`. Frontend, from `frontend/`: `npx vitest run`, `npm run lint`, `npx tsc -b`, `npm run build` and then `npm run check:embed`.
- **Mutation-verify every new behaviour test:** remove the rule by hand, see the test fail, restore. State mutation and failure in the report.
- **No comments that retell the code.** Comments and documentation that a task makes untrue are corrected in the same task.
- **Interface texts** address the user informally (`register.test.ts`).
- **Commit trailer:** `Co-Authored-By: <model> <noreply@anthropic.com>`, naming the model that makes the commit.
- **Ports 5173 and 8000** belong to the owner.
- **The logbook entry is the last commit of the branch**, on the owner's cue.

## Review Focus

1. **A longer approved phrase in an inflected form:** 会議を行なう is approved, 行う is preferred with both switches, and the text says 会議を行なった. The writer expects no finding. Task 3.
2. **An admitted spelling inside a compound:** サーバー preferred with both switches, サーバ admitted, text ウェブサーバ. The writer expects no finding. Task 3.
3. **An older client saves a term** without knowing the switch: the switch stays on. Task 1.
4. **A term of symbols or long-vowel marks only** ("C++", "ー") and an empty text, with the switch on: no failure and no hit. Task 2.
5. **Whitespace and line breaks before the hit:** the marked place is right. Task 3.

---

### Task 1: Store the switch

**Files:**
- Modify: `backend/app/services/terminology/model.py` (`ConceptTerm`, `TermInput`, `from_term`), `schema.py` (`SCHEMA`, `TERM_COLUMNS`), `rows.py` (`_term_from_row`, `_keeping_unset_switches`), `changes.py` (`TERM_FIELDS`)
- Test: `backend/tests/test_terminology_store.py`, `test_terminology_model.py`, `test_terminology_transfer.py`, `test_concept_api.py`, `test_terminology_changes.py`
- Modify: `docs/backend-architecture.md` (term fields about line 500, "Saving the switches" about 1174)

**Interfaces:**
- Produces: `match_spellings: bool = False` on `ConceptTerm` and `TermInput`, after `match_compounds` everywhere; column `match_spellings INTEGER NOT NULL DEFAULT 0`.

- [ ] **Step 1: Extend the existing tests** that cover `match_compounds` (`grep -n match_compounds` in the first four files) by the third field, and raise the number of logged fields in `test_terminology_changes.py:64` from 10 to 11:
  - a term stored with it on reads back on, one without it off;
  - a database without the column gets it on start, and its terms read `False`;
  - a request without the field keeps the stored `True`; an explicit `False` switches off and is logged as `{"field": "match_spellings", "old": True, "new": False}`;
  - moving and merging keep it; the API returns it.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_terminology_store.py tests/test_terminology_model.py tests/test_terminology_transfer.py tests/test_concept_api.py tests/test_terminology_changes.py -q`. Expected: failures about `match_spellings` and the number of fields.
- [ ] **Step 3: Implement** the field at the places listed above.
- [ ] **Step 4: Run** the backend suite. Expected: all pass.
- [ ] **Step 5: Commit** `feat(terminology): store the switch for other spellings (#228)`.

---

### Task 2: Find the other spellings of a word

**Files:**
- Create: `backend/app/checkers/japanese_spellings.py`, `backend/tests/data/japanese_spelling_pairs.json`
- Test: `backend/tests/test_japanese_spellings.py`

**Interfaces:**
- Produces, in `japanese_spellings.py`:
  - `class SpellingHit(NamedTuple)`: `term: int` (index into the texts), `start: int`, `end: int` (tokens, end exclusive), `text: str` (the spelling found), `lemma: str` (its dictionary forms joined), `inside: bool` (part of a longer token), `same_form: bool` (written in the form of the term)
  - `spelling_index(pipeline: Any, texts: Sequence[str], *, in_units: bool) -> SpellingIndex` (an opaque class; it can be cached and used from several threads)
  - `spelling_hits(pipeline: Any, index: SpellingIndex, doc: Any) -> list[SpellingHit]`, sorted, without duplicates. It returns inflected hits too; the caller drops those with `same_form` false when the term's inflection switch is off.

- [ ] **Step 1: Write the test data** with a script from the spec's appendix, one object per pair: `{"a": "サーバ", "b": "サーバー", "same": true}`. `same` is true in the lists marked "recognised" and false in those marked "not recognised" or "kept apart".
- [ ] **Step 2: Write the failing tests** with the session fixture `nlp_registry`. Helper: `found(nlp_registry, term, text, *, in_units=False, inflected=False) -> list[tuple[str, str]]` returns `(hit.text, text of the tokens start:end)` and keeps only `same_form` hits unless `inflected`.

```python
WHOLE = [  # term, text, without inflection, with inflection
    ("サーバー", "サーバを再起動する。", ["サーバ"], ["サーバ"]),
    ("メモリー", "メモリが足りない。", ["メモリ"], ["メモリ"]),
    ("行う", "会議を行なった。", [], ["行なっ"]),
    ("行う", "会議を行った。", [], []),
    ("行う", "学校へ行った。", [], []),
    ("行う", "会議を行なうことにした。", ["行なう"], ["行なう"]),
    ("読み込み", "データの読込が遅い。", ["読込"], ["読込"]),
    ("読み取り", "この読取りについて説明する。", ["読取り"], ["読取り"]),
    ("埋め込み", "この埋込みについて説明する。", ["埋込み"], ["埋込み"]),
    ("聞き取り", "この聞取りについて説明する。", ["聞取り"], ["聞取り"]),
    ("お問い合わせ", "お問合せはこちら。", ["お問合せ"], ["お問合せ"]),
    ("ユーザー登録", "ユーザ登録を行う。", ["ユーザ登録"], ["ユーザ登録"]),
    ("ください", "ご覧下さい。", ["下さい"], ["下さい"]),
    ("Webサーバー", "Webサーバを使う。", ["Webサーバ"], ["Webサーバ"]),
    ("Webサーバー", "webサーバーを使う。", [], []),
    ("サーバー", "server を使う。", [], []),
    ("カバー", "カバを見る。", [], []),
    ("見る", "見れない。", [], []),
    ("聞く", "音楽を聴いた。", [], []),
    ("サーバー", "ウェブサーバを使う。", [], []),
    ("C++", "C++", [], []), ("ー", "ーー", [], []), ("サーバー", "", [], []),
]
UNITS = [  # term, text, [(spelling found, marked word)]
    ("サーバー", "ウェブサーバを使う。", [("サーバ", "ウェブサーバ")]),
    ("ユーザー", "ユーザ名を入力する。", [("ユーザ", "ユーザ名")]),
    ("子ども", "子供たちが来た。", [("子供", "子供たち")]),
    ("メモリー", "共有メモリを使う。", [("メモリ", "メモリ")]),
    ("サーバー", "ウェブサーバーを使う。", []),
]

def test_pairs(nlp_registry): ...
    # both directions; the other word alone, or in "この{}について説明する。"
    assert wrong == []

def test_inside_and_place(nlp_registry): ...
    # units: ウェブサーバ has inside True; メモリ in 共有メモリ, a token of its own, has inside False
    # "A B\n\n サーバを使う。": doc[hit.start].idx == text.index("サーバ")

def test_many_terms(nlp_registry): ...
    # ["サーバー", "行う", "ユーザー登録"] in one index: each hit names its term
```

- [ ] **Step 3: Run them.** `uv run pytest tests/test_japanese_spellings.py -q`. Expected: import error.
- [ ] **Step 4: Implement.**
  - **Word:** written text, dictionary form, normalized form, reading and token index. For a token: `text`, `lemma_`, `norm_`, `morph.get("Reading")`. With `in_units`, for each entry of the token's finest split (`doc.user_data["sub_tokens"][i][0]`, see `_finest_split` in `cjk_compounds.py`; it can be missing or empty, then the token itself): `surface`, `lemma`, `norm`, `reading`.
  - **Key of a word:** the normalized form, case-folded; a final ー is removed when the form is entirely katakana and longer than three characters.
  - **Index:** a dictionary from the tuple of a term's keys to its terms. From each word of the text, one lookup per distinct length, so the work does not grow with the number of terms.
  - **Second reading of a term:** when the last token of the term alone has a tag that starts with 動詞, the term is also tokenized as `term + "が必要だ"`. The words up to the end of the term are a second entry if a token ends there and its tag starts with 名詞.
  - **Conditions 2 to 4** of spec section 3 on the dictionary forms of each pair of words. The reading of a dictionary form is the word's own reading when it is written in that form; otherwise the dictionary form is tokenized, once per form.
  - **`same_form`:** for every pair of words the written readings are equal ignoring ー, or both are entirely katakana.
  - **No hit** when the joined text or the joined dictionary forms equal those of the term, case-folded.
- [ ] **Step 5: Run** the new tests. Expected: all pass.
- [ ] **Step 6: Commit** `feat(terminology): find the other spellings of a Japanese word (#228)`.

---

### Task 3: The checker reports them

**Files:**
- Modify: `backend/app/checkers/terminology.py` (`_Entry`, `_entry`, `_compound_finding`, `_DomainHits`, `_needles`, `_find`, `_findings`), `replacement_forms.py` (`generate`), `replacement_ja.py` (`generate_japanese`)
- Create: `backend/tests/test_terminology_spellings.py`
- Test: `backend/tests/test_replacement_ja.py`
- Modify: `docs/backend-architecture.md` (file tree; "Inflected forms and compounds": the passes, their order, a paragraph "Spelling pass for Japanese", known limits; "Generated replacements"; the test overview), `README.md` (about line 657)

**Interfaces:**
- Consumes: `spelling_index`, `spelling_hits`, `SpellingHit` (Task 2); `match_spellings` (Task 1).
- Produces: `generate(..., same_word: bool = False)` and `generate_japanese(..., same_word: bool = False)`. With it, the final confirmation (re-tokenizing the suggestion) is skipped when `target.word.klass == word.klass`.
- Produces: `_Entry.spelled: list[ConceptTerm]`, the enforced preferred, forbidden and deprecated terms with the switch, for Japanese sections only.

- [ ] **Step 1: Write the failing tests** (helpers as in `test_terminology_compounds.py`; `spelled(text, usage=P, **fields)` sets `match_spellings=True`; `nlp=nlp_registry`).

```python
def test_preferred_term_reports_other_spellings: ...
    # spelled("引っ越し"), definition "住まいを移すこと。", text "A B\n\n 引越し業者に頼む。"
    assert finding.message == "Use '引っ越し' instead of '引越し'. 住まいを移すこと。"
    assert (finding.span.text, finding.span.start) == ("引越し", 6)
    assert (finding.suggestions, finding.suggestions_base_form) == (["引っ越し"], False)
    assert finding.severity == Severity.ERROR
    assert finding.term.usage_status == "preferred"

def test_forbidden_and_deprecated_terms: ...
    # ホスト preferred, spelled("サーバー", F, status_reason="曖昧。"), text "サーバを使う。"
    # message "Use 'ホスト' instead of 'サーバ'. 曖昧。"; with D the severity is WARNING

def test_inflected_replacement: ...           # spelled("行う", match_inflections=True)
    # "会議を行なった。" -> 行っ, "会議を行なって、" -> 行っ, "会議を行なわない。" -> 行わ;
    # base_form False; without match_inflections no finding, but "行なうこと" is found
    # 行う also with part_of_speech NOUN: no finding
    # 行う forbidden + spelled + inflections, 読む preferred, "本を行なって、": span 行なって, suggestion 読んで

def test_existing_replacements_do_not_change: ...
    # 行なう forbidden with match_inflections, 行う preferred,
    # both without match_spellings, "会議を行なった。": suggestions ["行う"], base_form True, as today

def test_compound: ...                         # spelled("サーバー", match_compounds=True), "ウェブサーバを使う。"
    assert finding.message == "'ウェブサーバ' contains 'サーバ'. Use 'サーバー' instead."
    assert finding.suggestions == []
    # without match_compounds: no finding
    # forbidden サーバー with both, ホスト preferred: "'ウェブサーバ' contains 'サーバ'. Use 'ホスト' instead."

def test_accepted_spellings: ...               # no finding in each case
    # サーバー spelled, サーバ admitted in another concept of the domain, "サーバを使う。"
    # the same with match_compounds and "ウェブサーバを使う。"
    # 行う spelled + inflections, 行なう admitted, "会議を行なった。"
    # 行なう forbidden + spelled + inflections, 行う preferred, "会議を行った。"

def test_own_entries_win: ...
    # サーバー spelled, サーバ forbidden: the same findings after the switch of サーバー is turned off
    # (compare without `id`, which is new for every finding)
    # サーバー spelled, サーバ deprecated with a reason: one finding, WARNING, with the reason
    # サーバー forbidden + spelled, サーバ deprecated in another concept: one finding, WARNING
    # 行う forbidden + spelled + inflections; 行なう deprecated + inflections with a reason, in another
    #   concept; "会議を行なった。": one finding, WARNING, with the reason
    # "ウェブサーバを使う。", ホスト preferred, サーバー and サーバ both forbidden + spelled + compounds: one finding
    # the same text, サーバー forbidden + spelled + compounds, サーバ deprecated + compounds with a reason,
    #   in another concept: one finding, WARNING, with the reason
    # "設定を再読込みする。", 読み込み forbidden + spelled + compounds, 読込み forbidden + compounds in another
    #   concept: one finding, "'再読込み' contains '読込み'."

def test_overlaps: ...                         # one finding in each case; two terms are in two concepts
    # preferred, spelled + compounds: ウェブサーバー and サーバー, "ウェブサーバを使う。" -> ["ウェブサーバー"]
    # preferred, spelled: ユーザー登録 and ユーザー, "ユーザ登録を行う。" -> ["ユーザー登録"]
    # forbidden: ウェブサーバー spelled, サーバー spelled + compounds: "'ウェブサーバ' is forbidden."
    # ウェブサーバー forbidden + spelled, サーバー preferred + spelled + compounds: "'ウェブサーバ' is forbidden."
    # 会議を行なう forbidden + inflections, 行う forbidden + spelled + inflections, "会議を行なった。":
    #   the finding marks 会議を行なっ

def test_one_finding_per_term_and_place: ...   # spelled("メモリー", match_compounds=True), "共有メモリを使う。"

def test_protection: ...                       # no finding in each case
    # 引っ越し spelled, 引越し業者 admitted, "引越し業者に頼む。"
    # 行う spelled + inflections, 会議を行なう admitted, "会議を行なった。"
    # the last one again with the admitted phrase in a second domain of the same check

def test_switch_has_no_effect: ...
    # admitted term; candidate term; Chinese and German terms; NlpRegistry({}) (same findings on and off)

def test_index_is_built_once_and_only_when_needed: ...
    # MATCHERS.clear() first; monkeypatch terminology.spelling_index; a term without match_compounds:
    # no call without the switch, one call for two checks with it
```

- [ ] **Step 2: Run them.** Expected: failures, no import errors.
- [ ] **Step 3: Implement.**
  - **Pass** (`_check_spellings`), last in `_find`, because it needs the exact and inflected hits. Whole words for all `spelled` terms (`in_units=False`), and units for those with `match_compounds` and `_is_single_word`. A unit hit with `inside` false counts as a whole-word hit; one hit per term and place remains. The two indexes come from `MATCHERS` under keys of their own (`_matcher_key` with the sources `"<model> spellings"` and `"<model> spelling units"`). No pipeline, no pass.
  - **Dropped:** hits not in the term's form when `match_inflections` is off; with it on, whole-word hits not in the term's form whose last token does not fit the stored part of speech (`accepts_pos`); hits whose `text`, `lemma` or marked text is accepted in the domain (`_accepted`); hits at the place of an exact or inflected finding of the same domain (its original span, `fallback or finding`); inside hits where a compound finding of another term of the domain marks the same place and that term's text equals `hit.text`, ignoring case. It must be the finding and not merely the entry: 読込み is cut differently on its own, so its entry does not find 再読込み. The check of the marked text cannot be mutation-verified: an equal approved term already protects a compound hit in `_cover_test`.
  - **Findings:**

    | Term | Whole word | Inside |
    |---|---|---|
    | Preferred | As `_casing_finding`. Not `same_form`: the suggestion comes from `generate(..., same_word=True)`; if that declines, the term's text with `suggestions_base_form` true | `'{marked}' contains '{hit.text}'. Use '{term.text}' instead.` and the definition; ERROR; no suggestion |
    | Forbidden, deprecated | `same_form`: `_status_finding`. Otherwise `_base_form_finding`, with the dictionary forms of the tokens as `sequence` | `_compound_finding`, naming `hit.text` as the contained word |

  - **`_DomainHits`:** new lists for whole-word hits of forbidden and deprecated terms, whole-word hits of preferred terms and inside hits of preferred terms; inside hits of the others go into `compounds`. `keep` treats them all, with the compound flag for inside hits and never as hits about casing.
  - **`_needles`:** for these hits also `hit.lemma` and the marked text, as parts of words. The lemma is kept in a dictionary on `_DomainHits`, from rule id and original span to the lemma, because the lists hold findings only. Without the lemma, 会議を行なう does not protect 会議を行なった.
  - **`_findings`:** whole-word hits of forbidden and deprecated terms have rank 2, compounds move to 3. Hits of preferred terms join the casing findings, after two kinds are dropped: inside ones that overlap a whole-word one, and whole-word ones that lie within a longer whole-word one. Whole-word hits go through `_taken_back` like inflected ones, because a generated form can cover the following particle.
- [ ] **Step 4: Run** the backend suite. Expected: all pass, golden data unchanged.
- [ ] **Step 5: Documentation** as listed under Files. Known limits from spec section 9.
- [ ] **Step 6: Commit** `feat(terminology): report other spellings of Japanese terms (#228)`.

---

### Task 4: The term check and the editor

**Files:**
- Modify: `backend/app/checkers/terminology.py` (`TermHit`, `find_term`), `backend/app/checkers/term_check.py`
- Modify: `frontend/src/types.ts`, and in `frontend/src/terminology/`: `conceptDraft.ts`, `useTermCheck.ts`, `termCheck.ts`, `TermCheckNotes.tsx`, `LanguageSectionEditor.tsx`; `frontend/src/i18n/messages.ts` and the seven languages
- Test: `backend/tests/test_term_check.py`; `frontend/src/terminology/` `termCheck.test.ts`, `conceptDraft.test.ts`, `useTermCheck.test.tsx`, `ConceptEntry.test.tsx`. `npx tsc -b` names the other test files whose terms need the new field.
- Modify: `docs/backend-architecture.md` ("The term check"), `docs/frontend-architecture.md` (about lines 860 to 910)

**Interfaces:**
- Consumes: `spelling_index`, `spelling_hits` (Task 2).
- Produces, backend: `TermCheckRequest.match_spellings: bool = False`; `TermCheckResult.spellings: Literal["supported", "no_model", "unsupported"]`; `ExampleResult.spelling: str = ""`, the spelling found; `TermHit.spelling: str = ""`.
- Produces, frontend: the same fields in `types.ts`; `showsSpellings(language): boolean`; `isSwitchNote(note): boolean`; note kinds `exampleSpelling` (`spelling`, replaces `exampleFound`), `noSpellings`, `reportsSpellings`, `needsSpellings`, `noEffectAdmitted`.

- [ ] **Step 1: Write the failing backend tests.**

```python
# JA term, context -> matched, spelling, part_of_speech
    ("サーバー", "サーバを使う。", "サーバ", "サーバ", NOUN)
    ("サーバー", "サーバとサーバー", "サーバー", "", NOUN)          # the exact hit comes first
    ("行う", "会議を行なった。", "行なっ", "行なっ", VERB)
    ("サーバー", "ウェブサーバを使う。", "ウェブサーバ", "サーバ", NOUN)
    ("聞く", "音楽を聴いた。")                                       # found is False
# spellings: "supported" for JA, "no_model" for JA with NlpRegistry({}), "unsupported" for EN and ZH
```

- [ ] **Step 2: Write the failing frontend tests.**
  - The checkbox is shown for `ja` only, below the one for inflected forms, and is sent and read back; the term check runs again when it changes.
  - Notes of a Japanese term, by status and switches:

    | Status | Switches on | Note |
    |---|---|---|
    | preferred | spellings, with or without others | `reportsSpellings` |
    | preferred | inflections or compounds only | `needsSpellings` |
    | admitted | any | `noEffectAdmitted` |
    | forbidden, deprecated | any | none of these |

    They need no answer from the server and are shown under the checkboxes. The other languages keep `noEffect`.
  - `noSpellings` when the switch is on and `spellings` is `no_model`; `exampleSpelling` when the example has a `spelling`, with `exampleOtherPart` still possible.
- [ ] **Step 3: Run both.** Expected: failures in the new assertions only.
- [ ] **Step 4: Implement the backend.** In `find_term`, for Japanese with a pipeline and only when there are no exact or inflected hits: whole-word spelling hits in any form, then the compound hits, then spelling hits inside a word. For the latter, the part of speech follows the rule in `_cjk_compound_hits`.
- [ ] **Step 5: Implement the frontend** with these texts:

| Message | en | de |
|---|---|---|
| `matchSpellingsLabel` | Also match other spellings | Auch andere Schreibweisen finden |
| `termCheckReportsSpellings` | Other spellings of this term are reported. | Andere Schreibweisen dieses Begriffs werden gemeldet. |
| `termCheckNeedsSpellings(label)` | On a preferred term, the switches for inflected forms and compounds only have an effect together with “{label}”. | Bei einem bevorzugten Begriff wirken die Schalter für gebeugte Formen und Komposita nur zusammen mit „{label}“. |
| `termCheckNoEffectAdmitted` | This has no effect on admitted terms. | Das wirkt sich bei zugelassenen Begriffen nicht aus. |
| `termCheckNoSpellings` | Other spellings cannot be matched: the language model is not installed. | Andere Schreibweisen können nicht gefunden werden: Das Sprachmodell ist nicht installiert. |
| `termCheckExampleSpelling(spelling)` | Found in your example in another spelling: {spelling}. | In deinem Beispiel in einer anderen Schreibweise gefunden: {spelling}. |

| Message | fr | es | it |
|---|---|---|---|
| `matchSpellingsLabel` | Reconnaître aussi les autres graphies | Detectar también otras grafías | Riconosci anche altre grafie |
| `termCheckReportsSpellings` | Les autres graphies de ce terme sont signalées. | Se señalan las demás grafías de este término. | Le altre grafie di questo termine vengono segnalate. |
| `termCheckNeedsSpellings(label)` | Pour un terme préféré, les options pour les formes fléchies et les mots composés n’ont d’effet qu’avec « {label} ». | En un término preferido, las opciones de formas flexionadas y palabras compuestas solo tienen efecto junto con «{label}». | Per un termine preferito, le opzioni per le forme flesse e i composti hanno effetto solo insieme a «{label}». |
| `termCheckNoEffectAdmitted` | Cela n’a pas d’effet sur les termes admis. | Esto no tiene efecto en los términos admitidos. | Non ha effetto sui termini ammessi. |
| `termCheckNoSpellings` | Les autres graphies ne peuvent pas être reconnues : le modèle de langue n’est pas installé. | No se pueden detectar otras grafías: el modelo de idioma no está instalado. | Le altre grafie non possono essere riconosciute: il modello linguistico non è installato. |
| `termCheckExampleSpelling(spelling)` | Trouvé dans ton exemple avec une autre graphie : {spelling}. | Encontrado en tu ejemplo con otra grafía: {spelling}. | Trovato nel tuo esempio con un’altra grafia: {spelling}. |

| Message | ja | zh |
|---|---|---|
| `matchSpellingsLabel` | 表記ゆれも照合する | 同时匹配其他写法 |
| `termCheckReportsSpellings` | この用語の他の表記は指摘されます。 | 此术语的其他写法会被标出。 |
| `termCheckNeedsSpellings(label)` | 推奨語では、活用形と複合語の設定は「{label}」と併用した場合にのみ効果があります。 | 对于推荐术语,词形变化和复合词选项只有与“{label}”一起使用时才有效。 |
| `termCheckNoEffectAdmitted` | 許容語には効果がありません。 | 这对允许的术语无效。 |
| `termCheckNoSpellings` | 他の表記は照合できません。言語モデルがインストールされていません。 | 无法匹配其他写法:未安装语言模型。 |
| `termCheckExampleSpelling(spelling)` | 例文の中に別の表記で見つかりました:{spelling}。 | 在你的例句中以其他写法找到:{spelling}。 |

- [ ] **Step 6: Run** all gates, backend and frontend.
- [ ] **Step 7: Documentation** of the term check, the checkbox and the notes in both architecture documents.
- [ ] **Step 8: Commit** `feat(terminology): offer the switch for other spellings (#228)`.

---

### Task 5: Measure and close the roadmap item

**Files:**
- Modify: `backend/scripts/measure_terminology_check.py`, `docs/backend-architecture.md` (measurements about line 1600), `docs/terminology-roadmap.md` (row #228, result of T2)

- [ ] **Step 1: Add a table "spellings"** to the script, with data of its own, because the existing tables cover German and English only:
  - **Texts** of 5,000 characters, repeated from sentences like those of Task 2: a normal one with 10 to 20 hits, and a dense one in which every sentence has a hit.
  - **Terms:** 0, 10 and 1,000 preferred terms: サーバー, 行う, 引っ越し and メモリー, then `用語{i}サーバー`. One concept per term, because a concept takes one active preferred term per language.
  - **Columns:** the switch off, on, and on together with inflections and compounds; the first check (`MATCHERS.clear()`) and a following one.
- [ ] **Step 2: Run it** and record the medians in the architecture document. Expected for the normal text: a following check with 1,000 terms and all switches on adds less than 20 ms to the same check with the switch off. If it adds more, stop and report the figures instead of tuning. The dense text has no limit; a prototype added about 26 ms there with 417 findings.
- [ ] **Step 3: Compare the suite's run time** with `main` (about 19 s locally). Report an increase of more than 2 s.
- [ ] **Step 4: Roadmap:** the row of #228 begins with "Delivered:", and the T2 result names Japanese spellings.
- [ ] **Step 5: Commit** `docs(terminology): cost of matching other spellings (#228)`.

---

## After the tasks

1. Whole-branch review against spec and plan.
2. Browser trial on a scratch server (`docs/scratch-server.md`), never on ports 5173 or 8000: the checkbox and each note in a Japanese section; サーバー preferred with サーバ in the text and its one-click replacement; 行なって replaced by 行って; ウェブサーバ with the compound switch; an admitted サーバ that removes the finding.
3. Pull request with `Closes #228`, then the logbook entry on the owner's cue. The pull request says that an installation without schema management needs `init-db` once; the upgrade note in `docs/fly-deployment.md` is extended at the rollout, as for the two earlier columns.

# Terminology T2.2: Japanese spelling variants

Issue #228. Part of #150. Follow-up to T2 (`2026-11-28-terminology-t2-morphology-design.md`) and T2.1 (`2026-12-26-terminology-t2-1-cjk-compounds-design.md`).

## 1. Intent

Many Japanese words have several accepted spellings: サーバ and サーバー, 引越し and 引っ越し, 子供 and 子ども. A style guide picks one. Today the writer has to enter every other spelling as a term of its own, because the checker compares what is written.

**Goals**

- One switch per term covers the other spellings of the word.
- On a preferred term it reports every spelling that is not an accepted term. This is the main use: the house spelling is entered once.
- On a forbidden or deprecated term it reports the word in all its spellings.

**Non-goals**

- Chinese and the western languages.
- Full-width and half-width characters (ＰＣ, ｻｰﾊﾞｰ), and Latin against Japanese script (server, サーバー).
- Different words with the same reading (制作, 製作).
- Listing the spellings of a word in the editor.

**Anti-goals**

- Any change in the findings for a term without the switch.
- Reporting a correct choice between two words that differ in meaning, such as 音楽を聴く where 聞く is preferred.
- A new dependency.

## 2. Approaches

1. **Compare the tokenizer's normalized forms.** The dictionary knows that サーバ and サーバー are one word. It misses some common pairs, such as メモリ and メモリー.
2. **As 1, plus a rule for the final long-vowel mark (chosen by Markus).** Of 133 listed words ending in ー, the dictionary unifies 88 with their short form. The rule adds メモリ, タイマ, カレンダ, スケジューラ, イテレータ and similar technical words. Its cost is a rare false match: ローラー (roller) and the name ローラ.
3. **Propose spellings in the editor and store the chosen ones as forbidden terms.** The checker stays as it is, but entries fill up with spellings, and a spelling nobody proposed is missed.

Measured on 2026-12-26 with `ja_ginza` and a prototype of section 3, on the pairs in the appendix:

| Group | Pairs | Recognised as one word |
|---|---|---|
| Final and inner long-vowel mark | 30 | 29 |
| Other loan-word spellings | 16 | 16 |
| Okurigana | 49 | 46 |
| Kanji and kana | 49 | 39 |

The pairs are hand-picked. They show that the rules work, not how often a real text is affected.

## 3. When two words are spellings of one word

The comparison is made token by token; a term of several tokens needs a match for each, in order. Two tokens match when all of these conditions hold:

1. **Same word.** The tokenizer's normalized forms are equal. Before the comparison, a final ー is removed from a normalized form that is entirely katakana, if at least three characters remain. カバ and カバー therefore stay apart.
2. **Same Latin letters and digits,** ignoring case. Webサーバ matches Webサーバー; "server" does not match サーバー, and 一 does not match 1.
3. **Same reading.** The readings of the two dictionary forms are equal, ignoring ー. Two words written entirely in katakana are exempt (インタフェース, インターフェイス). This keeps 見れる apart from 見る, 書ける from 書く and やっぱり from やはり, which all share a normalized form.
4. **Different kanji only in words written entirely in kanji.** 附属 matches 付属 and 稀少 matches 希少. If either dictionary form contains anything but kanji (々 counts as one), the kanji of one form must all occur in the other, in the same order: 引っ越す and 引越す match, as do 分かる and わかる, but 聴く and 聞く do not. The rule is the same for every part of speech.

Condition 4 rests on the source word lists of the installed dictionary (SudachiDict 20260428), from which all pairs with the same normalized form and reading but different kanji were extracted. Pairs written entirely in kanji are nearly always one word. Pairs with kana often differ in meaning, and not only verbs and い-adjectives: 温か/暖か, 早め/速め, 思い/想い, 聞き手/聴き手.

**A hit** is a matching run of tokens whose text and whose dictionary form both differ from the term's, apart from case.

**A term that is read as a verb when it stands alone** is compared in a second reading as well. The tokenizer takes 読み取り, 埋め込み, 聞き取り and other common nouns for verb forms, and their normalized form is then that of the verb. The term is therefore also read inside a fixed short sentence (読み取りが必要だ), and that reading is used in addition if it is a noun there. Of 21 such pairs tried in a sentence, 3 are found without the second reading and 17 with it.

**Inflected forms** depend on the existing inflection switch:

- Off: each token must stand in the form in which the term is written, which means that the readings of the written tokens are equal under condition 3. ください finds 下さい; 行う finds 行なう but not 行なった.
- On: any inflected form counts. 行う finds 行なった. The part of speech stored with the term limits the hits that are not in the term's own form. A hit in that form counts whatever the part of speech, like an exact hit today: ユーザー登録, stored as a noun, finds ユーザ登録 in ユーザ登録する, which the tokenizer reads as a verb.

| Term | Text | Result |
|---|---|---|
| サーバー | サーバを再起動する | サーバ |
| メモリー | メモリが足りない | メモリ |
| 行う, both switches | 会議を行なった | 行なっ |
| 行う, both switches | 会議を行った | no hit, same spelling |
| 行う, both switches | 学校へ行った | no hit |
| 読み込み | データの読込が遅い | 読込 |
| 読み取り | この読取りについて説明する | 読取り |
| お問い合わせ | お問合せはこちら | お問合せ |
| 見る, both switches | 見れない | no hit |
| 聞く, both switches | 音楽を聴いた | no hit |

**Inside compounds.** With the compound switch also on, the same comparison runs on the smaller units of T2.1, whose normalized form and reading the tokenizer reports. サーバー finds サーバ in ウェブサーバ, and ユーザー finds ユーザ in ユーザ名. The conditions for terms in T2.1 (no whitespace, no hyphen) apply. Without the compound switch, a term matches whole tokens only.

## 4. Which hits are reported

The switch works on enforced terms:

| Status of the term | Effect |
|---|---|
| Preferred | Other spellings are reported as errors, like wrong casing today. The inflection and compound switches, so far without effect on a preferred term, widen this search and do nothing else |
| Forbidden, deprecated | Other spellings are reported like the term itself, with its severity |
| Admitted | None |

**Entries of the writer's own come first:**

- A spelling that is a preferred or admitted term of the same domain, in any concept, is not reported. The written form and the dictionary form are both compared, so 行なった is not reported while 行なう is admitted. This holds whether or not that term has a switch on.
- Where an exact or inflected hit of another term in the domain marks the same place, that finding stays and the spelling finding is dropped. A domain that prefers サーバー with the switch and has サーバ as deprecated still gives the warning for サーバ, with its reason.
- The same holds inside compounds: a spelling that another forbidden or deprecated term already reports in the same word is left to that term. ウェブサーバ gives one finding when サーバー and サーバ are both forbidden with all switches on.

**Overlaps.** Findings from a preferred term rank with casing findings: they are dropped where they overlap a finding of a forbidden or deprecated term. Findings from a forbidden or deprecated term rank after inflected hits and before compound hits. One place gives one finding per term. Of the findings from preferred terms, one for whole words wins over one for a word inside a compound, and the longer of two whole-word findings wins over one that lies inside it. With ウェブサーバー and サーバー both preferred, ウェブサーバ gives only the finding of the first; with ユーザー登録 and ユーザー, ユーザ登録 gives only that of ユーザー登録.

**Protection** is unchanged: a longer approved term of any selected domain protects its text, and there are no findings inside URLs and email addresses.

## 5. Finding

- **Preferred term:** `Use '引っ越し' instead of '引越し'.`, followed by the definition. No status reason, because the term has none for its other spellings. The replacement is this term.
- **Forbidden or deprecated term:** the message and replacements of an exact hit, quoting the text as written.
- **Inflected hit:** the replacement takes the form of the hit, with the Japanese generator of T2: 取消した gives 取り消した.
- **Exception for a preferred term:** the generator confirms its result by reading it again, and rejects 行って for 行なって, because 行って alone is read as a form of 行く. For a hit of a preferred term, the hit and the replacement are the same word. Where both also belong to the same conjugation class, the form from the table is used without that confirmation, so 行なって gives 行って. The confirmation stays for every other hit, so existing suggestions do not change.
- Where the generator declines, the base form is offered and marked as such, as today.
- **Inside a compound:** as in T2.1, the whole word is marked and there is no one-click replacement, because okurigana is often dropped in compounds (申込書, not 申し込み書). The message quotes the spelling found: `'ウェブサーバ' contains 'サーバ'. Use 'サーバー' instead.`

## 6. Storage

A new per-term field `match_spellings`, off by default, stored and transferred like `match_compounds`: a column on `concept_terms` for both storage backends, the additive migration, the change log, moving and merging, and the rule that a client which does not send the field keeps the stored value. It is stored for every language and has an effect for Japanese only.

Existing terms get the value off. As with the two earlier switches, an installation that runs without schema management needs the `init-db` command once.

## 7. Editor

- A checkbox "Also match other spellings" below "Also match inflected forms", for Japanese only, in all interface languages.
- With the switch on, a preferred term shows the note "Other spellings of this term are reported." The same switch means the opposite of what it means on a forbidden term, and the note says so.
- The note that a switch has no effect remains for admitted terms; for Japanese it names only them, because the spelling switch does work on preferred terms. On a preferred Japanese term a note appears only when the inflection or compound switch is on without the spelling switch, and says that they work there only together with it.
- Term check: a new field `spellings` with `supported`, `no_model` or `unsupported` (every language but Japanese). With `no_model` and the switch on, a note says that spellings cannot be matched. It takes the place of the note that other spellings are reported.
- The example sentence is also searched for another spelling, treating the switch as on, like the other two. Exact and inflected hits come first, then spellings, then compounds. The note names the spelling: "Found in your example in another spelling: サーバ." This is how the writer finds out whether the dictionary knows a pair.

## 8. Performance

- The pass does nothing, and tokenizes nothing, when no term in the domain qualifies.
- It uses the document the exact pass has built and requests no full analysis.
- The prepared forms of the terms are kept in memory, like the term forms of T2.
- Prototype: comparing keys for 4,000 characters takes 0.4 ms, tokenizing the same text 14 ms, and preparing 1,000 terms 24 ms once. The time per check with 0, 10 and 1,000 switched-on terms is measured before and after, and recorded in the backend architecture.

## 9. Known limits, documented for the writer

- **Pairs the dictionary treats as different words are missed:** ごみ and ゴミ, 鍵 and カギ, 事 and こと, 様 and よう.
- **Pairs with different readings in the dictionary are missed:** 若しくは and もしくは, 私 and わたし. The reading can depend on the sentence: 言う and いう are matched in some and missed in others.
- **Some okurigana spellings are still missed,** because the dictionary reads one side differently: 貼付け and 貼り付け, 割込 and 割り込み, 受取り and 受け取り.
- **Words with kana and different kanji are missed on purpose,** including harmless ones: 総て and 全て, 永らく and 長らく, 切換え and 切り替え, 淋しい and 寂しい. The remedy is a forbidden term for the other spelling.
- **A few words written entirely in kanji are matched although they differ in meaning:** 回復 and 快復, 皮靴 and 革靴, 足 and 脚. The remedy is an admitted term.
- **A word in kana is reported for the kanji the dictionary assigns to it.** That can be another word (駅につく for 付く, 写真をとる for 取る) or a helper verb (食べてみた for 見る, 増えていく for 行く), and the one-click replacement is then wrong. The remedy is an admitted term in kana.
- **Grammatical words are reported like any other.** A preferred 時 reports そのとき.
- **The request お〜ください is missed for many nouns:** お申込みください and お支払ください for 申し込み and 支払い, because the tokenizer reads the noun as a verb there. The remedy is a forbidden term for the other spelling.
- **A reading in brackets after the term can be reported:** 手続き（てつづき）, 問い合わせ（といあわせ）. The remedy is an admitted term in kana.
- **Upper and lower case do not limit the search,** also for a term marked case-sensitive: Webサーバー reports webサーバ. A wrongly cased preferred term inside such a word is reported separately: with API and APIサーバー preferred, apiサーバ gives both findings.
- **Okurigana dropped by convention is reported:** 引越 in 引越業者, and with the compound switch 申込 in 申込書. The remedy is an approved term for the whole word.
- **Some inflected forms get the base form as their replacement,** marked as such: the generator declines 行なわれる, among others.
- **A noun that is read as a verb alone** also finds the verb when the inflection switch is on: 読み取り reports データを読取った. The remedy is to store the part of speech, or to leave that switch off.
- **Without a language model** the pass does nothing. The lighter `ja_core_news_sm` was not measured; it reports no smaller units, but cuts finer to begin with.

## 10. Tests

- The pairs in the appendix become test data, in both directions, including the ones that are missed.
- Every row of the table in section 3, and the compounds ウェブサーバ, ユーザ名, 子供たち and 共有メモリ.
- Each condition of section 3 and each precedence rule of section 4 has a test that fails when it is removed.
- A domain that prefers サーバー and forbids サーバ gives the same findings with the switch on and off.
- The second reading of a term, with 読み取り, 埋め込み and 聞き取り as preferred terms.
- Replacements: generated, 行なって and 行なった for a preferred 行う, declined, and none in a compound. A forbidden verb with 行う as its replacement still gets the base form.
- A term without the switch gives the same findings as before; the golden data stays unchanged.
- Nothing is prepared and no analysis requested without a qualifying term.
- Storage: both backends, an old client that omits the field, the change log, moving and merging.
- Frontend: the checkbox for `ja` only, and every case of the notes in section 7.

## 11. Delivery

One pull request, including the roadmap, both architecture documents, the README paragraph on Japanese matching and the logbook.

**My calls, not discussed:** the severity for a preferred term (section 4), no one-click replacement in compounds (section 5), the wording of the notes (section 7), the three-character minimum, the second reading (section 3), and the exception in the generator (section 5).

**Left to the builder:** names, where the comparison lives, how the search over many terms is organised, and the cache.

## Appendix: test pairs

Recognised means that each of the two, as the term, finds the other as a text of its own or in この…について説明する。

**Long-vowel mark, recognised (29):** サーバ/サーバー, ユーザ/ユーザー, コンピュータ/コンピューター, プリンタ/プリンター, ブラウザ/ブラウザー, メモリ/メモリー, フォルダ/フォルダー, ドライバ/ドライバー, ルータ/ルーター, モニタ/モニター, スキャナ/スキャナー, エディタ/エディター, パラメータ/パラメーター, プロセッサ/プロセッサー, コントローラ/コントローラー, センサ/センサー, アダプタ/アダプター, マネージャ/マネージャー, カテゴリ/カテゴリー, プロパティ/プロパティー, セキュリティ/セキュリティー, ライブラリ/ライブラリー, レイヤ/レイヤー, ヘッダ/ヘッダー, フッタ/フッター, データベース/データーベース, コネクタ/コネクター, タイマ/タイマー, カウンタ/カウンター

**Long-vowel mark, not recognised (1):** エラ/エラー (different words)

**Loan words, recognised (16):** インタフェース/インターフェース, インタフェース/インターフェイス, ウィンドウ/ウインドウ, ソフトウェア/ソフトウエア, ハードウェア/ハードウエア, バイオリン/ヴァイオリン, ダイアログ/ダイヤログ, シミュレーション/シュミレーション, デジタル/ディジタル, レポート/リポート, ウェブ/ウエブ, アイデア/アイディア, スマートフォン/スマートホン, ベネチア/ヴェネツィア, ダイヤモンド/ダイアモンド, フィルム/フイルム

**Okurigana, recognised (46):** 読込み/読み込み, 引越し/引っ越し, 引越/引っ越し, 打合せ/打ち合わせ, 打合わせ/打ち合わせ, 行なう/行う, 表わす/表す, 現われる/現れる, 申込み/申し込み, 申込/申し込み, 取扱い/取り扱い, 取扱/取り扱い, 問合せ/問い合わせ, 問合わせ/問い合わせ, 受付け/受付, 受付/受け付け, 手続/手続き, 売上/売り上げ, 売上げ/売り上げ, 見積/見積もり, 見積り/見積もり, 締切/締め切り, 締切り/締め切り, 組合せ/組み合わせ, 組合わせ/組み合わせ, 書込み/書き込み, 割当て/割り当て, 切替え/切り替え, 振込/振り込み, 支払/支払い, 払戻し/払い戻し, 取消/取り消し, 取消し/取り消し, 繰返し/繰り返し, 立上げ/立ち上げ, 落着く/落ち着く, 終る/終わる, 変る/変わる, 起る/起こる, 断わる/断る, 生れる/生まれる, 押える/押さえる, 当る/当たる, 呼出し/呼び出し, 引継ぎ/引き継ぎ, 引落し/引き落とし

**Okurigana, not recognised (3):** 切換え/切り替え, 貼付け/貼り付け, 並替え/並べ替え

**Kanji and kana, recognised (39):** 子供/子ども, 出来る/できる, 下さい/ください, 頂く/いただく, 致す/いたす, 有る/ある, 無い/ない, 時/とき, 為/ため, 更に/さらに, 及び/および, 又は/または, 既に/すでに, 殆ど/ほとんど, 是非/ぜひ, 予め/あらかじめ, 全て/すべて, 総て/すべて, 沢山/たくさん, 一緒/いっしょ, 分かる/わかる, 良い/よい, 我々/われわれ, 綺麗/きれい, 奇麗/綺麗, 煙草/たばこ, 林檎/りんご, 珈琲/コーヒー, 眼鏡/メガネ, 又/また, 但し/ただし, 但/ただし, 直ぐ/すぐ, 易い/やすい, 難しい/むずかしい, 嬉しい/うれしい, 障害/障がい, 障害/障碍, 障害者/障がい者

**Kanji and kana, not recognised (10):** 事/こと, 様/よう, 若しくは/もしくは, 解る/分かる, 判る/分かる, 癌/がん, がん/ガン, ごみ/ゴミ, 鍵/かぎ, カギ/鍵

**Different kanji, recognised:** 付属/附属, 寄付/寄附, 慶応/慶應, 国/國, 年齢/年令, 希少/稀少, 率直/卒直, 的確/適確, 状況/情況, 総合/綜合, 奇麗/綺麗

**Different kanji, kept apart:** 聞く/聴く, 見る/観る, 見る/診る, 作る/創る, 作る/造る, 計る/測る, 取る/採る, 固い/硬い, 飲む/呑む, 制作/製作, 保証/保障, 回答/解答, 意志/意思, 町/街, 温か/暖か, 柔らか/軟らか, 早め/速め, 思い/想い, 聞き手/聴き手, 作り手/造り手, 総て/全て

**Different forms or scripts, kept apart:** 見れる/見る, 食べれる/食べる, 書ける/書く, 行ける/行く, やはり/やっぱり, すごい/すげえ, こちら/こっち, 明日/あした, server/サーバー, Web/ウェブ, 1/一, カバ/カバー

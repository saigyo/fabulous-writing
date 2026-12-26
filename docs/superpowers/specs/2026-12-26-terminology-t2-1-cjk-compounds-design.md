# Terminology T2.1: Japanese and Chinese compounds

Issue #227. Part of #150. Follow-up to T2 (`2026-11-28-terminology-t2-morphology-design.md`), which matches inside compounds for German only.

## 1. Intent

A writer who forbids 委員会 or 经理 can have it reported inside 選挙管理委員会 or 总经理 as well. Today the checker compares whole tokens, and the tokenizer keeps many compounds as one token. Which ones depends on its dictionary, so the writer cannot predict it.

**Goals**

- "Also match inside compounds" works for Japanese and Chinese as it does for German.
- The term check in the editor finds the term inside a compound of the example sentence.

**Non-goals**

- Chinese terms missed although they stand alone, because the tokenizer splits them differently from sentence to sentence (#262).
- Inflected forms inside a compound. The pass compares what is written.
- Spelling variants (#228).

**Anti-goals**

- Any change in the findings for a term without the switch.
- A one-click replacement for a compound.
- A new dependency.

## 2. Approaches

1. **Each language by its own means (chosen).** Japanese uses the smallest units the tokenizer reports. Chinese, whose tokenizer reports none, accepts a term inside a single longer token. Two rules, but Japanese is as precise as its tokenizer allows.
2. **The Chinese rule for both.** One rule, and it finds 学生 in 大学生. It also reports 京都 in 東京都 and ソフト in ソフトウェア, which the tokenizer could have prevented.
3. **As 1, plus a word list for Chinese**, so that the rest of the token must be a word, as in German. A new dependency with little effect: in 数据库 the rest, 库, is a word, so the unwanted hit for 数据 stays.

Measured on 2026-12-26 with `ja_ginza` and `zh_core_web_sm` on the pairs in the appendix, with a prototype of section 3:

| | Pairs | Found today | Found with the switch | Still missed |
|---|---|---|---|---|
| Japanese | 50 | 7 | 46 | 4 |
| Chinese | 71 | 14 | 70 | 1 |

The pairs are hand-picked. They show that the rules work, not how often a real text is affected or how many hits a writer would call wrong.

## 3. Matching

One pass serves both languages. It cuts the text and the term into small units, compares the units, and reports the tokens around a hit.

**Units**

| Language | Unit |
|---|---|
| Japanese | The tokenizer's finest split of a token (the first list per token in `doc.user_data["sub_tokens"]`), or the token itself where it has none |
| Chinese | One character. A run of Latin letters and digits is one unit |

The term is cut in the same way as the text. 委員会 becomes 委員 + 会 on both sides and is found; the middle split of the tokenizer is not needed. Because a Latin run is one unit, "app" is not found in "WhatsApp".

**A hit counts when**

- the units of the term follow each other in the text, and
- for Chinese, it lies inside a single longer token. This keeps 和服 (kimono) from being found in 产品和服务 (products and services).

A Japanese hit may cross a token edge: 処理技術者 is found in 情報処理 + 技術者 + 試験.

A Japanese hit may also consist of whole tokens. 正社員 is one token alone, but 正 + 社員 in 女性正社員, so the exact pass misses it there. Such a hit is the term itself: it is treated like a hit of the exact pass in every respect, including its replacement and the rules for overlaps and approved terms. Where the exact pass has found the same word, one finding remains. (Added after the final review; the first version dropped these hits.)

| Text | Term | Result |
|---|---|---|
| 選挙管理委員会 | 委員会, 管理委員会 | reported |
| 情報処理技術者試験 | 情報 | reported, marks 情報処理 |
| 情報処理技術者試験 | 処理技術者 | reported, marks 情報処理技術者 |
| 東京都 | 京都 | not reported |
| 总经理 | 经理 | reported |
| 发展中国家 (developing country) | 中国 | reported, an accepted false hit |
| 产品和服务 | 和服 | not reported |
| 委员会 | 委员会 | not a compound hit; the exact pass reports it |

**Which terms take part:** forbidden and deprecated terms that are enforced, have `match_compounds` switched on, and contain neither whitespace nor a hyphen. This is the German condition. A term marked case-sensitive is compared exactly, any other without regard to case. German ignores that setting because a word loses its capital inside a compound; here nothing changes the case.

## 4. Finding

As for German compounds (T2, 6.5), except for a Japanese hit of whole tokens (section 3):

- It marks the whole tokens the hit touches, not only the term.
- The message is `'選挙管理委員会' contains '委員会'.`, followed by the preferred wording, the reason and the definition. There is no one-click replacement; "Suggest fix" remains.
- One term is reported once per marked place, even if it occurs in it twice.

The existing rules apply unchanged:

- **Approved terms.** A preferred or admitted term that equals or contains the marked text protects it. This is how a writer keeps 選挙管理委員会 or 数据库 from being reported.
- **Addresses.** No finding inside a URL or email address.
- **Overlaps.** Among findings of the same severity, an exact or inflected hit wins over a compound hit. An error wins over a warning regardless of the kind of hit: if 情報 is forbidden and 情報処理 only deprecated, the text 情報処理 gives the error for 情報. The issue asked for the term that equals the whole compound to win; I keep the German behaviour, so that a deprecated wording cannot hide a forbidden one.

**Without an installed language model** nothing changes: the checker searches for plain text and finds the term inside longer words with or without the switch, as an exact finding.

## 5. Editor

- The switch is shown for German, Japanese and Chinese (`showsCompounds`). The label exists in all interface languages.
- Term check: `compounds` is `supported` for Japanese and Chinese, with or without a model, because the plain search also matches inside words. No new note is needed.
- The example sentence is searched for a compound hit when the term is not found otherwise. The matched text is the marked word. For Japanese its part of speech is noun when the tokenizer tags the compound as a noun or proper noun, and empty otherwise: the tag describes the compound, not the term (管理 in 在庫管理する is tagged as a verb). For Chinese it stays empty.

No schema change and no migration: the switch is already stored for every language. A term for which it was set through the API or a transfer from another language takes effect with this change.

## 6. Performance

- The pass uses the document the exact pass has already built and requests no analysis. It does nothing when no term in the domain has the switch.
- The matcher for the terms goes into the existing cache (`MATCHERS`), under a key of its own.
- Prototype, 4,000 characters and 2,000 switched-on terms: about 2 ms per check, plus about 60 ms once to build the matcher. Tokenising the same text takes 16 ms (Japanese) and 25 ms (Chinese).

## 7. Known limits, documented for the writer

- **Chinese reports too much.** It cannot tell a compound from a word that merely contains the characters: 数据 in 数据库, 服务 in 服务器 (server), 中国 in 发展中国家. A term of one character matches very often, for example 日 in 26日. The remedy is an approved term for the whole word, or leaving the switch off.
- **Japanese misses compounds that the tokenizer treats as one unit:** 学生 in 大学生 and 留学生, データ in データベース.
- **Chinese misses a term that the tokenizer cuts in two,** such as 订单 in 订 + 单号 (#262). For the same reason an approved Chinese word can fail to protect its text: 数据包 alone is cut into 数据 + 包, but is one token in a sentence. Such a word protects only within its own domain, where its text is compared as well, and not in another domain of the same check.
- **`ja_core_news_sm`,** the lighter alternative to GiNZA, is not installed here and was not measured. spaCy's Japanese tokenizer cuts into the smallest units by default and then reports no finer split. With such a model the exact pass finds 委員会 in 選挙管理委員会 without the switch, and the compound pass finds nothing further.

## 8. Tests

- The pairs in the appendix become test data, with the expected result per pair, including the ones that are missed.
- Every row of the table in section 3, and "app" in "WhatsApp".
- Each condition of section 3 has a test that fails when the condition is removed.
- Whitespace and line breaks before a Japanese hit do not shift the marked place.
- Protection by an approved term, both overlap cases of section 4, and a case-sensitive Latin term.
- A term without the switch gives the same findings as before; the golden data of T2.0 stays unchanged.
- No matcher is built and no analysis requested without a switched-on term.
- Without a model, the findings are the same with the switch on and off.
- Frontend: the switch is shown for `de`, `ja` and `zh` only.

## 9. Delivery

One pull request, including the roadmap, both architecture documents, the README paragraph on Japanese and Chinese matching, and the logbook.

Left to the builder: names, where the unit split lives, and how the matcher groups are arranged.

## Appendix: test pairs

Written as term / compound. Each compound is placed in この…について説明する。 or 请查看…的说明。

**Japanese, found today (7):** 設計 / 設計者, 安全 / 安全保障, 制度 / 社会保障制度, 環境 / 環境問題, 自動車 / 自動車保険, 画面 / ログイン画面, 予約 / 予約者

**Japanese, found with the switch (39):** 委員会 / 選挙管理委員会, 委員会 / 教育委員会, 情報 / 情報処理, 処理 / 情報処理, 技術 / 技術者, 管理 / 管理者, 利用 / 利用者, メール / 電子メール, 大学 / 東京大学, 銀行 / 日本銀行, 保険 / 健康保険, 保険 / 生命保険会社, 契約 / 労働契約法, 会社 / 株式会社, 会社 / 保険会社, 社員 / 正社員, 社長 / 副社長, 会議 / 会議室, 図書 / 図書館, 計算 / 計算機, 開発 / 開発者, 電話 / 携帯電話, 番号 / 電話番号, 番号 / 郵便番号, 交通 / 公共交通機関, 機関 / 金融機関, 教育 / 義務教育, 労働 / 労働組合, 組合 / 労働組合, サーバー / ウェブサーバー, 取引 / 証券取引所, 消費 / 消費税, 研究 / 研究所, 裁判 / 最高裁判所, 放送 / 国営放送局, 経済 / 国際経済学, 製品 / 新製品, 期間 / 有効期間, 検査 / 検査官

**Japanese, not found (4):** 学生 / 大学生, 学生 / 留学生, データ / データベース, ソフト / ソフトウェア (this one is not a compound)

**Chinese, found today (14):** 登录 / 登录页, 用户 / 用户名, 用户 / 用户组, 用户 / 用户端, 数据 / 大数据, 数据 / 元数据, 邮件 / 邮件夹, 邮件 / 电邮件, 委员会 / 选举管理委员会, 保险 / 保险公司, 技术 / 高技术, 汽车 / 电动汽车, 客户 / 大客户, 程序 / 小程序

**Chinese, found with the switch (56):** 合同 / 劳动合同法, 经理 / 总经理, 经理 / 副总经理, 登录 / 登录器, 登录 / 登录名, 服务 / 服务商, 服务 / 服务费, 服务 / 客服服务台, 数据 / 数据源, 数据 / 数据表, 数据 / 数据集, 数据 / 数据包, 软件 / 软件包, 软件 / 软件园, 网络 / 网络版, 管理 / 管理员, 管理 / 管理层, 管理 / 管理费, 管理 / 管理局, 计算 / 云计算, 手机 / 手机号, 手机 / 手机卡, 手机 / 手机壳, 电脑 / 电脑包, 电脑 / 电脑桌, 委员 / 委员会, 委员 / 委员长, 保险 / 保险费, 保险 / 保险单, 银行 / 银行卡, 银行 / 银行业, 学生 / 大学生, 学生 / 留学生, 学生 / 小学生, 教育 / 教育部, 教育 / 教育局, 技术 / 技术员, 汽车 / 汽车站, 机场 / 机场路, 客户 / 客户端, 密码 / 密码锁, 程序 / 程序员, 信息 / 信息化, 信息 / 信息学, 会议 / 会议室, 会议 / 会议厅, 图书 / 图书馆, 办公 / 办公室, 设计 / 设计师, 设计 / 设计院, 开发 / 开发商, 开发 / 开发者, 代理 / 代理商, 代理 / 总代理, 产品 / 产品线, 产品 / 副产品

**Chinese, not found (1):** 订单 / 订单号

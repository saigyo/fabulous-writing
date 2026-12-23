# Terminology: maximum lengths for the texts of a concept

Issue #249. Part of #150.

## Intent

A term that can be saved can also be tried out, and nobody can slow down checks or fill the database by saving very long texts.

Why length matters, from the code and a measurement on 2026-12-23 (Apple-silicon laptop, exact search, a text of 200,000 dashes, a term of dashes separated by spaces):

| Characters in the term | Time |
|---|---|
| about 200 | 0.27 s |
| about 2,000 | 1.25 s |
| about 10,000 | 5.14 s |

- The definition and the status reason are copied into the message of every finding, so a long one is multiplied by the number of findings.
- The change comment is stored once per changed term, so a long one is multiplied by the number of terms in the save.
- An example sentence over 1,000 characters is ignored when inflected forms are computed, and the term check rejects it, so the editor shows no hints and does not say why.

**Not part of this:** limits for the name and description of a domain, for the number of terms in a concept and for the number of findings in a check. The request size limit (5 MB by default) stays as it is.

## 1. The limits

| Field | Characters |
|---|---|
| Term text | 200 |
| Example sentence (`context`) | 1,000 |
| Definition, source, status reason | 2,000 each |
| Change comment | 2,000 |

A character is a Unicode code point, counted on the text as it is stored, including spaces at the ends. The editor counts the same way, not in UTF-16 units.

The constants live in `app/services/terminology/model.py`. `MAX_TERM_TEXT` and `MAX_TERM_CONTEXT` move there from `term_forms.py`, so saving, the term check and the inflected forms use one number. The frontend has its own copy of the values, as it has for the password length.

## 2. The server

The store's `_validate` checks every term and the definition of each section in a save. A text that is too long is refused with the rule `text_too_long` (409, like the other rules) and a message that names the field and its limit. The API and the seed data use this path, and the import (#208) will.

The comment is limited on the request models that carry one (create, save, save one language, merge, move), with the usual 422.

## 3. Texts that are already stored

They stay, and terms among them are still searched. Saving their language section again requires shortening them. Saving another language or the domain links, deleting, moving and merging work without that. The migration of old terms does not go through `_validate` and carries long texts over unchanged.

The two length checks in `term_forms.py` stay, because such terms can still be searched.

## 4. The editor

- A section with a text that is too long shows one line per affected field, for example "Term: at most 200 characters.", and cannot be saved. The line uses the label the field already has, in all seven interface languages. Like the other problems of a section, it appears only once the section has unsaved changes.
- The fields accept longer text, so a pasted text is not cut off without notice.
- The comment is the exception: its input stops at the limit (the browser counts UTF-16 units here, so it can stop earlier than the server would, never later). It is one line, and saving, merging and moving all use it.
- The term check is not called while the term or its example sentence is too long.

## 5. Import (#208)

A term with a text that is too long is skipped and listed in the import report; it does not reject the file. This also applies to restoring a full dump that contains texts from before the limits. The decision is recorded on #208.

## Approaches

- **A limit on `TermInput`:** the shortest change, but the migration of old terms builds the same objects, so one long old term would stop the server from starting. Not chosen.
- **`_validate`, with unchanged long texts let through:** needs a comparison with the stored text in the backend and in the editor, for texts that probably do not exist. Not chosen.
- **`_validate`, for every text in the saved section:** chosen.

## Tests

- Each field: a text at the limit is saved, one character more is refused, through the store and through the API. One case uses characters outside the Basic Multilingual Plane, in the backend and in the editor.
- A stored long term is still found by a check, does not block saving another language, and can be moved, merged and deleted.
- The migration carries a long old term over.
- The editor shows the line for each field, blocks saving and does not call the term check.

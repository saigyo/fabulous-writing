# Terminology view: error messages and domain list under late or failed answers

Issue #218. Approved 2026-12-23. Follow-up to PR #217, which left these three points out because their code is shared with other views.

## Intent

A writer in the terminology view sees every failure, and never loses an open entry because the domain list changed under it.

**Not part of this:** a retry button, a change to the backend, one message per action.

## 1. A success clears only a message that was there when the action started

`useCrudError`'s `run` clears the message on every success. With two actions under way, the success of one removes the failure of the other before anybody has read it.

New rule: when an action succeeds, it clears the message only if no failure was reported since the action started. This holds in both orders: the earlier action fails and the later one succeeds, or the reverse. A retry after a failure still clears the message, because the message was there when the retry started.

A later failure still replaces an earlier one; there is one message slot. The rule applies to every view that uses `run` (terminology, profiles, rules, profile selector). `fail` counts as a reported failure. The admin view uses only `fail` and `clear` and does not change.

## 2. A failed load says so

- **Concept list:** the list shows "Could not load concepts: …" above its table. The rows stay as they were. The message goes away when a load of the list succeeds or another domain is selected; other actions do not touch it. Only the latest load of the active domain counts, for failures as for successes.
- **Domain list:** the fetch when the view opens has no error handling today. Its failure is shown as "Could not load domains: …" in the view's message line, under the rule of section 1.
- Both messages exist in all seven interface languages.

## 3. The domain list and an open entry

**One ordered fetch.** The header and the terminology view fetch the domains through one shared function. Only the answer to the latest request counts; whoever waits for an older request gets the result of the latest, success or failure. An answer from an earlier session is dropped, as today.

**A failed fetch leaves the list alone.** The header no longer empties it. Logout, session expiry and a login as another user already empty it before the next fetch starts.

**An open entry stays open.** When the active domain is no longer in the list, an open entry stays, with or without unsaved changes, under the name its domain had when the entry was opened. The view selects the first remaining domain once the writer has left the entry. Leaving asks the usual question if something is unsaved. With no entry open, the view selects the first remaining domain at once, as today. Deleting a domain in this view closes its entry, as today. A merge, a move or loading the current version from their dialogs closes an entry held this way, because its concept no longer belongs to the domain; nothing is lost, since merge and move are only offered without unsaved changes.

**The entry says what happened.** While its domain is missing from the list, the entry shows: "This domain is no longer available. Changes may not be saved; copy what you need." It disappears if the domain comes back.

"May not", because it depends on the concept. If it was only in this domain, the server has deleted it and saving fails. If it is in other domains too, saving a language works; saving changed domain links fails only if they still name the missing domain. The entry already shows such errors.

## Approaches

- **Error message:** clearing only if no newer action has started (the issue's proposal) misses the order in which the earlier action fails and the later one succeeds. One message per action needs a change in every view. Chosen: compare with the start of the action, which changes only the hook.
- **Open entry:** holding it only while something is unsaved would close it right after a save. Chosen: hold every open entry.
- **List load message:** the shared message line would let an unrelated success clear it. Chosen: its own message at the list.

## Tests

Each late or failed order above has a test that fails without its rule.

# Terminology view: a failed refetch after a domain change, Enter in the new-domain field

Issue #253. Approved 2026-12-23, to be built without a separate plan. Both problems were confirmed in Chromium on a scratch server.

## 1. The change succeeded, only the refetch failed

Renaming, creating and deleting a domain send the change and then fetch the domains again. If only the fetch fails, the view says "Change failed: …" although the server made the change, and after a rename or a creation the list keeps its old state.

- **The list takes over the change.** A rename shows the new name; a new domain appears (at the end, until the next fetch sorts the list) and is selected as usual; a deleted domain goes, as today.
- **The message is "Could not load domains: …".** "Change failed: …" stays for a change that failed itself.
- **A result from an earlier session never enters the list**, because domains belong to a user.

## 2. Enter in the new-domain field

With unsaved changes, Enter opens the leave question. The focus moves to Cancel while the key press is still being handled, and its default action then activates Cancel. The field prevents the default action of Enter.

## Approaches

- **Only another message:** rejected, the list would still be wrong; a writer who does not see the new domain adds it again.
- **Change the list before every refetch:** works too, but a new domain would first appear at the end and then jump. Chosen: only if the refetch fails, as deleting does today.
- **Fix Enter in the shared dialog:** rejected, only this field opens a question on Enter.

No new texts, no change to the backend.

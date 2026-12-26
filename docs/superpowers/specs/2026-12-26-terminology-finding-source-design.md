# Terminology: the finding names its term and links to it

Issue #232. Part of #150. Design approved on 2026-12-26.

## Intent

A writer who looks at a terminology finding sees which entry caused it and gets to that entry with one click. Today the line under the finding shows `terminology.` and a unique id. Since T2 the matched word and the term can differ (an inflected form, a compound), so the message alone does not say which entry it was.

**Not part of this:** a link from a rule finding to its rule, a link from the embed page or the browser extension into the app, a new check after the term was edited, and URLs for single entries.

## 1. The line

```
"Leitung"                                Warnung
Use 'führen' instead of 'Leitung'.
Terminologie · leiten (verboten) · Produktdoku
               └────────── link ─────────────┘
```

- It shows the term as stored, its usage status in the interface language, and the name of the domain. A long term is cut like the quote above it, at 60 characters.
- A finding about capitalisation names the approved term, so its status is "preferred" or "admitted".
- The rule id is not shown for a terminology finding. It stays in the data, and recognising the same finding across checks uses it as before.
- Findings saved with a document before this change have no term. They show "Terminologie" alone until the next check.
- Rule findings keep their readable rule id, without a link.

## 2. Where the data comes from

Every terminology finding gets one additional field; it is `null` for all other findings:

```json
"term": {"uid": "0314281c-…", "text": "leiten", "usage_status": "forbidden", "domain_id": 7}
```

Text and status are those at the time of the check. The domain is the one whose check produced the finding; for a term that two checked domains share, that is the first one. The sidebar takes the domain's name from the list of domains it already has, so a renamed domain shows its current name.

## 3. The link

It opens the terminology screen with the term's concept, scrolls to the term, opens its details and puts the keyboard focus on them. The concept is found by the term's unique id in the current entries of the domain, so the link still works after the term was moved to another concept of that domain or renamed.

| Situation | What happens |
|---|---|
| Global domain, the writer is not an admin | The same screen, read-only as today |
| The term is no longer in the domain | The domain's list opens with the note "The term “leiten” is no longer in the domain “Produktdoku”." |
| The domain is not in the writer's list | The line shows the term and its status, without a domain and without a link |
| The domain turns out to be gone after the click | The first remaining domain opens, with the same note |
| The writer selects another domain or opens an entry before the list has loaded | The writer's choice stays; nothing opens on its own |
| The writer opens the terminology screen again later | It opens as usual, not at the term |

The note disappears when the writer opens an entry or selects a domain.

## 4. Embed page and browser extension

They show the same line without the link: the embed page has no terminology screen, and the app has no URL for a single entry.

## Approaches

- **The checker adds the term to the finding:** chosen. The checker has all of it at hand.
- **The sidebar looks the term up by its id:** needs a new endpoint and a request per finding, and shows nothing once the term is deleted. Not chosen.

## Tests

- Every finding of the golden termbase (exact, inflected, compound and capitalisation findings, in all languages) names the term its rule id belongs to and a checked domain. Rule findings have no term.
- The line with and without a link, for an old finding, for an unknown domain and on the embed page.
- Each row of the table in section 3.

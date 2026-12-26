# Rajasthan Assistant Nerd: pilot plan (one page)

**Goal:** find out whether real people in Rajasthan can use the site to learn which schemes may apply to them and what to carry, before building anything bigger.

## What the pilot site does
- Opens in Hindi on a phone; English one tap away.
- Guided questions give "possible match / needs more information / likely not a match", each with benefits, documents to carry, a "last checked" date and the official link.
- Every scheme has its own shareable link (for WhatsApp).
- Nothing about the visitor is stored. The optional AI chat is limited per visitor and per day.

## Before anyone outside the team sees it
1. A native Hindi reader reviews all Hindi text (all 19 schemes are still machine drafts).
2. Verify the 5 schemes still marked "needs review" (Ayushman Arogya, Janani Shishu Suraksha, Rajshri, Disability Support, Widow Support), or leave them labelled as pointers only.
3. Deploy, set `PUBLIC_URL`, `REPORT_EMAIL`, and a spending cap on the Gemini key (or leave the AI chat off).

## Who and how
- 10 to 20 people, recruited through one NGO, village volunteer or e-Mitra operator.
- Mix of farmers, women with young children, street vendors, and older people.
- 15 minutes each, on their own phones, watched in person. No coaching.

## What to measure
| Question | Good sign |
|---|---|
| Can they finish the guided questions unaided? | 8 of 10 finish |
| Do they understand the result labels? | They can say in their own words what "needs more information" means |
| Do they know what to carry afterwards? | They name 2 or more documents |
| Is anything wrong or outdated? | Count reports; fix every one within a week |
| Would they share it? | At least half would send a link to someone |

## Decide afterwards
- If people finish and trust it: add WhatsApp sharing campaigns, more schemes, a yearly source re-check.
- If they stall on questions: shorten the form, add voice-first flow.
- If they distrust it: involve a local organisation as co-sponsor and add their name to the About page.

## Risks to watch
- Stale scheme rules (re-check sources every quarter; the "last checked" date shows the age).
- Someone mistaking it for an official site (the About page and notice say it is not).
- AI cost (limits are in place; also set a cap with the provider).

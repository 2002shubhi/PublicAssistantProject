# From pilot to production service, with a research purpose

Two goals pull in different directions. A service must be stable, private and boring. Research needs data, comparisons
and publishing. The way to hold both is to decide up front what is measured, with whose consent, and to keep the
research layer separate from the live service.

## A. The research questions (pick two or three, not ten)

Good candidates, each answerable with this system:
1. **Abstain or answer:** how often does a grounded assistant correctly say "not covered" versus inventing an answer, in Hindi, English and Hinglish? (Measured with the test set below.)
2. **Language effect:** does answering from English official pages and translating (CrossRAG-style, arXiv 2504.03616) beat answering directly in Hindi, for government-scheme questions?
3. **Labels and trust:** do evidence labels ("Reviewed", "Official page found", "Could not confirm") change whether people act on wrong or outdated information, compared with a confidence percentage or no label?
4. **Freshness:** how fast do official scheme pages change, and how often would a stale answer have been wrong? (Falls out of the weekly source-hash job.)
5. **Access:** which people can finish the guided questions unaided, and where do they stop?

Question 3 is the most publishable and the most sensitive, because it involves real people. Questions 1, 2 and 4 need no
human participants.

## B. What to build for research (separate from the live service)

- **Benchmark:** 150 to 200 Hindi/Hinglish/English questions with gold answers or "not covered", including trick questions (amounts, deadlines, schemes we lack). Version it, publish it. Start from `data/evaluation/`.
- **Offline evaluation harness:** one command that runs every configuration (catalog only, +gate, +tier 2, direct Hindi vs English-first) and reports answer-or-abstain accuracy, citation correctness, wrong-number rate and Hindi quality (human rated, two raters, agreement reported).
- **Experiment switches:** configuration flags, not code forks, so each variant can be compared on the same questions.
- **Change log of the catalog:** who verified what, against which source, on which date. This is also a dataset.
- **Pre-register** the comparison and metrics before running it.

## C. Using real users' data responsibly

- Ask your university's ethics board (IRB at a US university) before collecting anything from real users. Do this before the pilot, not after. Say exactly what is logged.
- Default to logging nothing. If you log, use opt-in, store only question text with no identifiers, strip phone numbers and ID-like strings, set a retention period, and never log the guided-screening answers.
- Tell users in Hindi, in plain words, what is collected and why. Keep a way to withdraw.
- India's Digital Personal Data Protection Act, 2023 applies to personal data of people in India. Ask counsel what applies and when; I have not assessed it.
- Do not publish raw user questions. Publish aggregates or reviewed, rewritten examples.

## D. What "production grade" needs

**Content (the biggest risk)**
- Every scheme has an owner, a verification date and a source URL. A weekly job hashes every source page and opens a review when it changes. Show "stale" after 90 days.
- A reviewer workflow: draft (crawler or tier 2 question) → human check against the source → verified. Two people for amounts and deadlines.
- Native Hindi review, repeated when content changes.

**Engineering**
- Deploy from a pipeline: tests (including the benchmark thresholds) must pass before release. Staging and production environments.
- Secrets only in the host's secret store; rotate the Gemini key; spending caps at the provider; the per-visitor and per-day limits already in place.
- Move limits and counters out of process memory (they reset on restart and do not work across several instances), for example into a small database or cache.
- Monitoring: uptime check, error alerts, a daily cost figure, and a count of "could not confirm" answers (that count is also your backlog).
- Backups of the catalog and its history. The catalog should live in version control with review, not only on a server.
- Security basics: dependency updates, rate limiting and bot protection at the edge, a security contact, no user data to leak.
- Performance on cheap phones and slow networks: measure on a real low-end Android phone; keep pages light.
- Accessibility: check with a screen reader, large text, and voice in and out.

**Service**
- A named owner, a support inbox answered within a week, a public "last updated" and known-issues page.
- A clear statement that this is not an official service, repeated in Hindi, plus a plan for retiring or handing over the service.
- Partner with an NGO, an e-Mitra operator or a university group in Rajasthan for credibility, testing and correcting content.
- Decide who pays for hosting and API use after the pilot.

## E. Order of work

1. Benchmark and harness (also the best way to tune the retrieval gate). 
2. Weekly source-hash job and the reviewer workflow.
3. Hindi review and verification of the five unverified schemes.
4. Ethics approval, then a 10 to 20 person pilot through one partner.
5. Move limits to shared storage, add monitoring and CI, then launch publicly.
6. Run the pre-registered comparisons; write up.

## F. Honest limits

- I read abstracts and search summaries of the cited papers, not the full texts.
- Tier 2 has been tested with faked search responses, not live Gemini results. Do a live check first.
- The retrieval gate was tuned on 21 questions I wrote. That is a sanity check, not an evaluation.

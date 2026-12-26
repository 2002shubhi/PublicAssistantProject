# Making this a reliable information service

Note on sources: for the papers below I read the abstract or a search summary, not the full text. Treat the
"what to take from it" lines as design ideas to check, not as measured results for this project.

## What the research suggests

| Paper | Idea | What we should do |
|---|---|---|
| [Multilingual RAG for Knowledge-Intensive Tasks, arXiv 2504.03616](https://arxiv.org/abs/2504.03616) (Ranaldi, Haddow, Birch; EACL 2026 Findings) | Translating the question only (tRAG) has limited coverage. Retrieving across languages (MultiRAG) is efficient but the documents disagree across languages. **CrossRAG** translates the retrieved documents into one common language before answering and helped most, including for low-resource languages. | Our users ask in Hindi or Hinglish but official pages are mostly English. For tier 2: search in English and Hindi, answer in English from the pages, then translate the finished answer to Hindi, instead of asking the model to read and write Hindi in one step. Keep the English text as the version we check. Treat Hindi/English disagreement as a signal (we already flag disagreement). |
| [Corrective RAG (CRAG), arXiv 2401.15884](https://arxiv.org/abs/2401.15884) | Score how good the retrieved documents are first. If poor or ambiguous, do not answer from them: fall back to web search and filter irrelevant text. A 2026 reproduction ([arXiv 2603.16169](https://arxiv.org/pdf/2603.16169v1)) found its evaluator leans on named-entity overlap and transfers badly across domains. | Our tier 1 to tier 2 handoff is this idea. Add the missing gate: a minimum retrieval score so a weak, loosely related catalog match becomes "not covered" instead of a confident wrong scheme. Do not rely on one trained scorer; test the gate on our own questions. |
| [PolicyBot, arXiv 2511.13489](https://arxiv.org/html/2511.13489v1) | Citation tracing over policy documents to cut hallucination. | Attribute at sentence level. Tier 2 now reports "N of M statements backed by an official page". Do the same for tier 1: drop any sentence with no `[source:]` marker and verify each marker exists. |
| AdminRo-Eval, LoResLM 2026 ([paper](https://aclanthology.org/2026.loreslm-1.15.pdf)) | Public-administration RAG in a lower-resource language needed its own evaluation set because standard metrics fell short. | Build our own Hindi/Hinglish test set from the scheme sources. See "Evaluation" below. |

## Why there is no confidence percentage

A model saying "85% sure" is not a measured probability, and I found no evidence in these papers that it can be trusted for
this. We show evidence instead: Reviewed / Official page found / Sources disagree / Could not confirm, plus how many
statements an official page backs.

## Evaluation (the most valuable next step)

1. 150 to 200 questions in Hindi, English and Hinglish: scheme lookups, documents, "does X exist", misspellings, questions about schemes we do not cover, and trick questions (amounts, deadlines).
2. For each: the right scheme or "not covered", the facts that must appear, and facts that must not.
3. Measure: answer-or-abstain accuracy, citation correctness, wrong-amount rate (must be zero), Hindi quality (human rated).
4. Run on every change. A drop blocks the release. The repo already has `data/evaluation/`; extend it.

## Keeping information current

- Weekly job: fetch every source URL in the catalog, store a hash of the text, and flag any change for human review. Show a "stale" badge when a scheme has not been re-checked for 90 days.
- Version the catalog with a changelog (what changed, who checked, which source).
- Promote popular tier 2 questions into the reviewed catalog: log the question text only, with a notice and off by default.

## Trust and safety

- Never state eligibility from tier 2. Never output amounts or deadlines unless an official page says so (the prompt requires it, and unconfirmed answers are withheld).
- "Report wrong information" button wired to a real inbox, answered within a week.
- Spending cap on the key; limits already exist per visitor and per day.
- Uptime check and an error alert, a backup of the catalog, and a plain "last updated" line on the site.
- Native Hindi review of all text before launch.

## Built so far from these ideas

- **Minimum-match gate** (`chat_retrieval.py`): a scheme the question does not name must share at least one distinctive word (one found in two schemes or fewer). Checked on 21 probe questions: no covered question lost its scheme, stray extras disappeared (Kusum on a PM-KISAN question, PMUY on a disability question), and the three farm subsidy schemes no longer match "land loan subsidy". It does **not** catch every false match: "Indira Gandhi old age pension" still returns the disability and widow schemes, and "PM Awas Yojana house loan" still returns PM SVANidhi, because one shared distinctive word cannot separate them. Only a larger test set can tune this properly. `RETRIEVAL_REQUIRE_DISTINCTIVE=0` turns the gate off.
- **English-first tier 2** (`web_tier.py`): search and answer in English, then translate for Hindi visitors. The Hindi is used only if it contains Devanagari and keeps exactly the same numbers; otherwise the English text is shown with a note. The English text that was checked stays available in an expander. The number check catches changed or dropped figures, not mistranslated words.

## Known limits of tier 2 today

- The search cannot be restricted to official domains by the API, so we filter afterwards: pages from other domains are discarded, and if nothing official backs the answer we show nothing. The domain check trusts the domain the search service reports for each page.
- The "disagree" flag comes from the model's own report, so it can miss a conflict.
- Sentence matching between the answer and its supporting spans is text based and can undercount support.
- It has been tested with a faked search response, not against live Gemini results yet.

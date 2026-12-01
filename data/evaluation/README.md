# Multilingual Evaluation Dataset

This dataset evaluates the hybrid scheme assistant across English, Hindi, and Hinglish using synthetic profiles only.

Each JSONL case contains:

- `id` and `parallel_group`: stable identifiers for individual and cross-language comparisons.
- `language`: `en`, `hi`, or `hinglish`.
- `translation_status`: whether the wording has received bilingual human review.
- `turns`: synthetic conversational input.
- `prior_profile`, `expected_updates`, `expected_cleared_fields`, and `expected_profile`: canonical profile labels.
- `target_scheme_ids`: gold retrieval targets.
- `expected_decisions`: gold deterministic outcomes keyed by scheme ID.
- `expected_citation_source_ids`: expected official evidence identifiers.

## Labeling rules

1. Label only facts explicitly stated by the synthetic user.
2. Do not infer unknown facts from occupation, gender, geography, or likely circumstances.
3. Sensitive identifiers are ignored and never copied to profile labels.
4. Eligibility labels come from the checked-in deterministic catalog rules, not model judgment.
5. Parallel cases must encode the same canonical facts and expected decisions in each language.
6. Hindi and Hinglish cases marked `needs_review` are provisional until reviewed by a fluent speaker.

## Running

From the repository root:

```bash
PYTHONPATH=backend backend/.venv/bin/python -m evaluation.run_multilingual_eval \
  --dataset data/evaluation/multilingual_cases.jsonl \
  --output outputs/evaluation/offline
```

Offline mode performs no model or network calls. Optional live Gemini evaluation is explicitly enabled with `--live-gemini` and should be capped with `--max-cases` and `--max-requests`.

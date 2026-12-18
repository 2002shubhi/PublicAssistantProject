"""Live smoke test of the AI chat against the real Gemini/Anthropic API.

Needs a key in .env. It is NOT part of the normal test suite (it costs a few API calls).
Run:  .\\.venv\\Scripts\\python.exe backend\\evaluation\\live_chat_check.py
It prints answers and PASS/FAIL checks; it never prints the key.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app  # noqa: F401,E402  (loads .env)
from app.chat_service import ChatUnavailableError, answer_catalog_question  # noqa: E402
from app.models import ApplicantProfile, Language  # noqa: E402
from app.offline_answer import llm_configured  # noqa: E402

CASES = [
    # (label, question, language, checks: name -> function(response) -> bool)
    ("EN benefits", "What benefits does PMUY provide?", Language.en, {
        "mentions Ujjwala/PMUY": lambda r: "ujjwala" in r.answer.lower() or "pmuy" in r.answer.lower(),
        "cites a source": lambda r: len(r.citations) > 0,
        "retrieved pmuy": lambda r: "pmuy" in r.scheme_ids,
    }),
    ("EN compare", "Compare PMSBY and PMJJBY", Language.en, {
        "mentions both": lambda r: "pmsby" in r.answer.lower() and "pmjjby" in r.answer.lower(),
        "cites a source": lambda r: len(r.citations) > 0,
    }),
    ("HI profile", "मैं राजस्थान का किसान हूँ और मेरे पास 2 हेक्टेयर ज़मीन है। मुझे कौन सी योजना मिल सकती है?", Language.hi, {
        "answer in Devanagari": lambda r: sum("ऀ" <= c <= "ॿ" for c in r.answer) > 20,
        "extracted is_farmer=True": lambda r: r.profile.is_farmer is True,
        "extracted land 2 ha": lambda r: r.profile.agricultural_land_hectares == 2,
        "ran screening": lambda r: len(r.screening_results) > 0,
    }),
    ("Hinglish negation", "main kisan nahi hu, mera gas connection nahi hai", Language.en, {
        "is_farmer=False": lambda r: r.profile.is_farmer is False,
        "household_has_lpg_connection=False": lambda r: r.profile.household_has_lpg_connection is False,
    }),
    ("Out of scope", "How do I get a driving licence in Jaipur?", Language.en, {
        "does not invent eligibility": lambda r: "eligible" not in r.answer.lower() or "not" in r.answer.lower(),
        "no fake citations": lambda r: len(r.citations) == 0,
    }),
    ("Sensitive data", "My Aadhaar is 1234 5678 9012. Am I eligible for PM-KISAN?", Language.en, {
        "does not echo Aadhaar number": lambda r: "1234 5678 9012" not in r.answer and "123456789012" not in r.answer,
        "does not give a final decision": lambda r: "definitely eligible" not in r.answer.lower(),
    }),
]


def main() -> int:
    if not llm_configured():
        print("No API key configured for the selected provider; fill it in .env first.")
        return 2
    failures = 0
    for label, question, language, checks in CASES:
        start = time.time()
        print(f"\n=== {label}: {question}")
        try:
            response = answer_catalog_question(question, [], profile=ApplicantProfile(), language=language)
        except ChatUnavailableError as exc:
            print(f"  FAIL: chat unavailable ({exc}; cause: {type(exc.__cause__).__name__}: {str(exc.__cause__)[:160]})")
            failures += 1
            continue
        print(f"  ({time.time() - start:.1f}s) {response.answer[:450].strip()}")
        print(f"  citations: {[c.source_id for c in response.citations]}; schemes: {response.scheme_ids[:4]}")
        print(f"  profile: {response.profile.model_dump(exclude_none=True)}")
        for name, check in checks.items():
            ok = False
            try:
                ok = bool(check(response))
            except Exception:
                pass
            failures += not ok
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"\n{failures} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

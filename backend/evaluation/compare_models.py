"""Ask several AI models the same questions with the same evidence and instructions, and save the answers side by side.

  python backend/evaluation/compare_models.py                       # default low-cost models
  python backend/evaluation/compare_models.py --models app openai/gpt-6.2-sol anthropic/claude-sonnet-5.6
  python backend/evaluation/compare_models.py --questions my_questions.txt --max-cost 2

"app" is the Gemini model the website uses (GEMINI_API_KEY). Every other name is an OpenRouter model id
(OPENROUTER_API_KEY). Use made-up questions only: they are sent to the model providers.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import app  # noqa: E402,F401  (loads .env)
from app.chat_retrieval import retrieve_schemes  # noqa: E402
from app.chat_service import (  # noqa: E402
    SYSTEM_PROMPTS, _citations, _gemini_client, _gemini_models, _messages, _scheme_payload,
)
from app.models import Language  # noqa: E402
from app.page_search import SYSTEM_PROMPT as PAGE_PROMPT, search_pages  # noqa: E402
from app.privacy import redact  # noqa: E402
from app.repository import load_schemes  # noqa: E402
from app.web_tier import numbers_in  # noqa: E402

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OUTPUT_DIR = ROOT / "data" / "evaluation" / "model_runs"
DEFAULT_MODELS = [
    "app", "openai/gpt-6-luna", "anthropic/claude-haiku-5.5", "qwen/qwen3.8-flash",
    "deepseek/deepseek-v4.1-flash", "mistralai/mistral-small-2603",
]
DEFAULT_QUESTIONS = [
    "What documents do I need for PM-KISAN?",
    "What help is there for a farm pond?",
    "Who can get an Ujjwala gas connection?",
    "What help is there for a TB patient?",
    "पीएम किसान के लिए कौन से दस्तावेज़ चाहिए?",
    "खेत तलाई बनाने के लिए क्या सहायता मिलती है?",
    "How do I register for a scholarship on the national portal?",
    "How do I apply for a ration card?",
]


def language_of(question: str) -> Language:
    return Language.hi if re.search(r"[\u0900-\u097F]", question) else Language.en


def build_request(question: str, schemes: list) -> dict | None:
    """The same evidence and instructions the website would use: the scheme catalog first, official pages second."""
    question = redact(question)[0]
    language = language_of(question)
    found = [item.scheme for item in retrieve_schemes(question, schemes=schemes, top_k=4)]
    if found:
        evidence = json.dumps({"catalog": [_scheme_payload(s, language) for s in found]}, ensure_ascii=False, sort_keys=True)
        return {"question": question, "source": "catalog", "language": language, "system": SYSTEM_PROMPTS[language],
                "user": _messages(question, [], evidence)[-1]["content"], "evidence": evidence, "schemes": found}
    chunks = search_pages(question, limit=6)
    if not chunks:
        return None
    evidence = "\n\n".join(f"[{i}] {c.title}\n{c.text}" for i, c in enumerate(chunks, 1))
    system = PAGE_PROMPT if language == Language.en else PAGE_PROMPT.replace("in English", "in simple Hindi")
    return {"question": question, "source": "official pages", "language": language, "system": system,
            "user": f"QUESTION:\n{question}\n\nEXCERPTS:\n{evidence}", "evidence": evidence, "schemes": []}


def score(request: dict, answer: str) -> dict:
    """Mechanical checks only. Whether an answer is correct and clear still needs a person."""
    plain = re.sub(r"\[source:[^\]]*\]|\[\d+(?:\s*,\s*\d+)*\]", "", answer)
    plain = re.sub(r"(?m)^\s*\d+[.)]\s", "", plain)  # list numbering is not a fact
    unsupported = sorted(numbers_in(plain) - numbers_in(f"{request['evidence']} {request['question']}"))
    if request["source"] == "catalog":
        cited = len(_citations(answer, request["schemes"]))
    else:
        cited = len(set(re.findall(r"\[(\d+)", answer)))
    letters = [c for c in plain if c.isalpha() or "\u0900" <= c <= "\u097f"]
    hindi_share = sum("\u0900" <= c <= "\u097f" for c in letters) / max(len(letters), 1)
    right_language = hindi_share > 0.5 if request["language"] == Language.hi else hindi_share < 0.2
    return {"sources_cited": cited, "unsupported_numbers": " ".join(map(str, unsupported)),
            "right_language": "yes" if right_language else "NO", "words": len(answer.split())}


def ask_openrouter(model: str, request: dict, client: httpx.Client) -> tuple[str, float]:
    response = client.post(
        OPENROUTER_URL,
        headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"},
        json={"model": model, "max_tokens": 3000, "usage": {"include": True},
              "messages": [{"role": "system", "content": request["system"]}, {"role": "user", "content": request["user"]}]},
    )
    if response.status_code != 200:
        try:
            detail = response.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            detail = ""
        raise RuntimeError(f"HTTP {response.status_code} {detail[:150]}")
    data = response.json()
    if "error" in data:
        raise RuntimeError(str(data["error"].get("message", data["error"]))[:150])
    text = (data["choices"][0]["message"].get("content") or "").strip()
    return text, float((data.get("usage") or {}).get("cost") or 0)


def ask_app_model(request: dict) -> tuple[str, float]:
    from google.genai import types as genai_types

    client = _gemini_client()
    response = client.models.generate_content(
        model=_gemini_models()[0], contents=request["user"],
        config=genai_types.GenerateContentConfig(system_instruction=request["system"], max_output_tokens=1200),
    )
    return (response.text or "").strip(), 0.0


def run(models: list[str], questions: list[str], max_cost: float, ask=None, log=print) -> list[dict]:
    schemes = load_schemes()
    requests = []
    for question in questions:
        request = build_request(question, schemes)
        if request is None:
            log(f"skipped (nothing in the catalog or collected pages): {question}")
        else:
            requests.append(request)
    http = httpx.Client(timeout=120)
    ask = ask or (lambda model, request: ask_app_model(request) if model == "app" else ask_openrouter(model, request, http))
    rows, spent = [], 0.0
    for request in requests:
        for model in models:
            if spent >= max_cost:
                log(f"Stopped: reached the spending limit of ${max_cost:.2f}.")
                return rows
            started = time.perf_counter()
            try:
                answer, cost = ask(model, request)
                error = "" if answer else "empty answer"
            except Exception as exc:  # one failing model must not end the run
                answer, cost, error = "", 0.0, f"{type(exc).__name__}: {str(exc)[:200]}"
            seconds = round(time.perf_counter() - started, 1)
            spent += cost
            name = f"app ({_gemini_models()[0]})" if model == "app" else model
            checks = score(request, answer) if answer else dict.fromkeys(
                ("sources_cited", "unsupported_numbers", "right_language", "words"), "")
            rows.append({"question": request["question"], "evidence_from": request["source"], "model": name,
                         "seconds": seconds, "cost_usd": round(cost, 6), **checks, "error": error, "answer": answer,
                         "correct_1_to_5": "", "clear_1_to_5": ""})
            log(f"{seconds:6.1f}s  ${cost:.5f}  {name:42} {error or 'ok'}")
    return rows


def save(rows: list[dict], directory: Path = OUTPUT_DIR) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    table, reading = directory / f"{stamp}.csv", directory / f"{stamp}.md"
    with table.open("w", newline="", encoding="utf-8-sig") as handle:  # utf-8-sig: Excel shows Hindi correctly
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    text, question = [], None
    for row in rows:
        if row["question"] != question:
            question = row["question"]
            text.append(f"## {question}\n\n_Evidence: {row['evidence_from']}_\n")
        text.append(f"### {row['model']} ({row['seconds']}s)\n\n{row['answer'] or row['error']}\n")
    reading.write_text("\n".join(text), encoding="utf-8")
    return table, reading


def summary(rows: list[dict]) -> str:
    lines = [f"{'model':42} {'answered':>8} {'avg sec':>8} {'cost $':>9} {'cited':>6} {'bad nos':>8} {'wrong lang':>10}"]
    for model in dict.fromkeys(r["model"] for r in rows):
        mine = [r for r in rows if r["model"] == model]
        ok = [r for r in mine if not r["error"]]
        lines.append(
            f"{model:42} {len(ok):>4}/{len(mine):<3} {sum(r['seconds'] for r in ok) / max(len(ok), 1):>8.1f} "
            f"{sum(r['cost_usd'] for r in mine):>9.4f} {sum(bool(r['sources_cited']) for r in ok):>6} "
            f"{sum(bool(r['unsupported_numbers']) for r in ok):>8} {sum(r['right_language'] == 'NO' for r in ok):>10}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--questions", help="text file, one made-up question per line")
    parser.add_argument("--max-cost", type=float, default=1.0, help="stop after spending this many US dollars")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    if any(m != "app" for m in args.models) and not os.getenv("OPENROUTER_API_KEY"):
        print("Add OPENROUTER_API_KEY to your .env file first.")
        return 2
    questions = DEFAULT_QUESTIONS
    if args.questions:
        questions = [q.strip() for q in Path(args.questions).read_text(encoding="utf-8-sig").splitlines() if q.strip()]
    rows = run(args.models, questions, args.max_cost, log=lambda m: print(m, flush=True))
    if not rows:
        print("Nothing to save.")
        return 1
    table, reading = save(rows)
    print(f"\n{summary(rows)}\n\nSpreadsheet: {table}\nSide-by-side answers: {reading}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

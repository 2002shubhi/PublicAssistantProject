from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import time
from collections import Counter, defaultdict
from pathlib import Path

from app.chat_retrieval import retrieve_schemes
from app.chat_service import _extract_gemini, merge_profile, screen_profile
from app.models import ApplicantProfile, Language, ProfileExtraction
from app.repository import load_schemes
from app.services import evaluate_scheme
from evaluation.metrics import precision_recall_f1, retrieval_metrics


def load_cases(path: Path) -> list[dict]:
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate case IDs")
    scheme_ids = {scheme.id for scheme in load_schemes()}
    for case in cases:
        if case["language"] not in {"en", "hi", "hinglish"}:
            raise ValueError(f"Invalid language in {case['id']}")
        ApplicantProfile.model_validate(case["prior_profile"])
        ApplicantProfile.model_validate(case["expected_profile"])
        if not set(case["target_scheme_ids"]) <= scheme_ids:
            raise ValueError(f"Unknown scheme in {case['id']}")
    return cases


def redact(text: str) -> str:
    import re
    return re.sub(r"\b(?:\d[ -]?){10,16}\b", "[REDACTED]", text)


def run(cases: list[dict], live: bool, max_requests: int) -> tuple[list[dict], dict]:
    schemes = load_schemes()
    rows = []
    requests = 0
    for case in cases:
        expected_extraction = ProfileExtraction(updates=case["expected_updates"], cleared_fields=case["expected_cleared_fields"])
        started = time.perf_counter()
        if live:
            if requests >= max_requests:
                break
            extraction = _extract_gemini(case["turns"][-1], None)
            requests += 1
        else:
            extraction = expected_extraction
        profile, _ = merge_profile(ApplicantProfile(**case["prior_profile"]), extraction)
        results, _ = screen_profile(profile, schemes, Language.en)
        useful_decisions = {result.scheme_id: result.decision.value for result in results}
        all_decisions = {scheme.id: evaluate_scheme(scheme, profile, Language.en).decision.value for scheme in schemes}
        ranked = [item.scheme.id for item in retrieve_schemes(case["turns"][-1], schemes=schemes)]
        predicted_facts = set(extraction.updates.items())
        expected_facts = set(expected_extraction.updates.items())
        fact = precision_recall_f1(predicted_facts, expected_facts)
        retrieval = retrieval_metrics(ranked, set(case["target_scheme_ids"]))
        expected_decisions = case["expected_decisions"]
        decision_correct = sum(all_decisions.get(sid) == value for sid, value in expected_decisions.items())
        rows.append({
            "id": case["id"], "parallel_group": case["parallel_group"], "language": case["language"],
            "translation_status": case["translation_status"], "predicted_profile": profile.model_dump(exclude_none=True),
            "profile_exact": profile.model_dump(exclude_none=True) == case["expected_profile"],
            "fact": fact, "ranked_scheme_ids": ranked, "retrieval": retrieval,
            "decisions": {sid: all_decisions[sid] for sid in expected_decisions}, "screening_top_decisions": useful_decisions, "decision_correct": decision_correct,
            "decision_total": len(expected_decisions), "latency_ms": round((time.perf_counter()-started)*1000, 2),
        })
    metrics = summarize(rows, live, requests)
    return rows, metrics


def summarize(rows: list[dict], live: bool, requests: int) -> dict:
    def aggregate(items):
        total_decisions = sum(row["decision_total"] for row in items)
        return {
            "cases": len(items),
            "profile_exact_accuracy": sum(row["profile_exact"] for row in items) / len(items) if items else 0,
            "fact_precision": sum(row["fact"]["precision"] for row in items) / len(items) if items else 0,
            "fact_recall": sum(row["fact"]["recall"] for row in items) / len(items) if items else 0,
            "fact_f1": sum(row["fact"]["f1"] for row in items) / len(items) if items else 0,
            "decision_accuracy": sum(row["decision_correct"] for row in items) / total_decisions if total_decisions else 1,
            "retrieval_recall_at_4": sum(row["retrieval"]["recall_at_k"] for row in items) / len(items) if items else 0,
            "retrieval_precision_at_4": sum(row["retrieval"]["precision_at_k"] for row in items) / len(items) if items else 0,
            "retrieval_mrr": sum(row["retrieval"]["mrr"] for row in items) / len(items) if items else 0,
        }
    by_language = {lang: aggregate([row for row in rows if row["language"] == lang]) for lang in ("en", "hi", "hinglish")}
    consistency = []
    groups = defaultdict(list)
    for row in rows: groups[row["parallel_group"]].append(row)
    for group in groups.values():
        if len(group) == 3:
            consistency.append(len({json.dumps(row["decisions"], sort_keys=True) for row in group}) == 1)
    return {"mode": "live-gemini" if live else "offline", "requests": requests, "overall": aggregate(rows), "by_language": by_language, "cross_language_decision_consistency": sum(consistency)/len(consistency) if consistency else 0}


def write_report(output: Path, rows: list[dict], metrics: dict, dataset: Path):
    output.mkdir(parents=True, exist_ok=True)
    (output/"results.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False)+"\n" for row in rows), encoding="utf-8")
    metadata={"dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(), "model": os.getenv("GEMINI_MODEL") if metrics["mode"]=="live-gemini" else None}
    payload={"metadata":metadata, **metrics}
    (output/"metrics.json").write_text(json.dumps(payload,indent=2,ensure_ascii=False)+"\n", encoding="utf-8")
    language_rows="".join(f"<tr><td>{lang}</td><td>{v['cases']}</td><td>{v['profile_exact_accuracy']:.3f}</td><td>{v['decision_accuracy']:.3f}</td><td>{v['retrieval_recall_at_4']:.3f}</td><td>{v['retrieval_mrr']:.3f}</td></tr>" for lang,v in metrics["by_language"].items())
    failures=[row for row in rows if not row["profile_exact"] or row["decision_correct"]<row["decision_total"]]
    failure_html="".join(f"<li><strong>{html.escape(row['id'])}</strong>: profile_exact={row['profile_exact']}, decisions={row['decision_correct']}/{row['decision_total']}</li>" for row in failures[:20]) or "<li>None</li>"
    report=f'''<!doctype html><meta charset="utf-8"><title>Multilingual Evaluation</title><style>body{{font:16px system-ui;max-width:1000px;margin:40px auto;padding:0 20px;color:#183229}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccc;padding:9px;text-align:left}}.note{{background:#fff3cd;padding:14px;border-radius:8px}}</style><h1>Multilingual Evaluation Benchmark</h1><p class="note">Mode: <b>{metrics['mode']}</b>. Hindi/Hinglish wording is provisional until bilingual human review. Offline deterministic scores are not model-performance claims.</p><h2>Overall</h2><pre>{html.escape(json.dumps(metrics['overall'],indent=2))}</pre><h2>By language</h2><table><tr><th>Language</th><th>Cases</th><th>Profile exact</th><th>Decision accuracy</th><th>Recall@4</th><th>MRR</th></tr>{language_rows}</table><p>Cross-language decision consistency: {metrics['cross_language_decision_consistency']:.3f}</p><h2>Failures</h2><ul>{failure_html}</ul><h2>Reproducibility</h2><pre>{html.escape(json.dumps(metadata,indent=2))}</pre>'''
    (output/"report.html").write_text(report, encoding="utf-8")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--dataset",type=Path,required=True);parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--live-gemini",action="store_true");parser.add_argument("--max-cases",type=int,default=1000);parser.add_argument("--max-requests",type=int,default=1000)
    args=parser.parse_args();cases=load_cases(args.dataset)[:args.max_cases]
    rows,metrics=run(cases,args.live_gemini,args.max_requests);write_report(args.output,rows,metrics,args.dataset)
    print(json.dumps(metrics,indent=2))

if __name__=="__main__": main()

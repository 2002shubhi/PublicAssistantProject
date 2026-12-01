from pathlib import Path

from evaluation.metrics import error_rate, precision_recall_f1, retrieval_metrics
from evaluation.run_multilingual_eval import load_cases, run

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data/evaluation/multilingual_cases.jsonl"


def test_dataset_has_balanced_parallel_cases():
    cases = load_cases(DATASET)
    assert len(cases) == 45
    groups = {}
    for case in cases:
        groups.setdefault(case["parallel_group"], set()).add(case["language"])
    assert all(languages == {"en", "hi", "hinglish"} for languages in groups.values())


def test_offline_evaluator_is_deterministic_and_network_free():
    cases = load_cases(DATASET)
    rows1, metrics1 = run(cases, live=False, max_requests=0)
    rows2, metrics2 = run(cases, live=False, max_requests=0)
    assert metrics1 == metrics2
    assert metrics1["requests"] == 0
    assert len(rows1) == len(rows2) == 45
    assert metrics1["overall"]["profile_exact_accuracy"] == 1
    assert metrics1["cross_language_decision_consistency"] == 1


def test_metric_helpers():
    result = precision_recall_f1({"a", "b"}, {"b", "c"})
    assert result["precision"] == result["recall"] == result["f1"] == 0.5
    retrieval = retrieval_metrics(["x", "target"], {"target"}, 4)
    assert retrieval["recall_at_k"] == 1
    assert retrieval["mrr"] == 0.5
    assert error_rate(["hello world"], ["hello there"]) == 0.5
    assert error_rate(["नमस्ते"], ["नमस्ते"], character=True) == 0

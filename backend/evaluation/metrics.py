from __future__ import annotations


def precision_recall_f1(predicted: set, expected: set) -> dict[str, float]:
    tp = len(predicted & expected)
    fp = len(predicted - expected)
    fn = len(expected - predicted)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "tp": tp, "fp": fp, "fn": fn}


def retrieval_metrics(ranked: list[str], expected: set[str], k: int = 4) -> dict[str, float]:
    top = ranked[:k]
    overlap = set(top) & expected
    reciprocal_rank = 0.0
    for index, item in enumerate(top, 1):
        if item in expected:
            reciprocal_rank = 1 / index
            break
    return {
        "recall_at_k": len(overlap) / len(expected) if expected else float(not top),
        "precision_at_k": len(overlap) / len(top) if top else float(not expected),
        "mrr": reciprocal_rank if expected else float(not top),
    }


def error_rate(predictions: list[str], references: list[str], character: bool = False) -> float:
    tokenize = list if character else str.split
    pred = tokenize(" ".join(predictions))
    ref = tokenize(" ".join(references))
    previous = list(range(len(pred) + 1))
    for i, expected in enumerate(ref, 1):
        current = [i]
        for j, actual in enumerate(pred, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (expected != actual)))
        previous = current
    return previous[-1] / len(ref) if ref else float(bool(pred))

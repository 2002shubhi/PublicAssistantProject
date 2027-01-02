import csv

from app.repository import load_schemes
from evaluation.compare_models import build_request, run, save, score, summary


def test_every_model_gets_the_same_catalog_evidence():
    request = build_request("What documents do I need for PM-KISAN?", load_schemes())
    assert request["source"] == "catalog" and "pm-kisan" in request["evidence"]
    assert request["evidence"] in request["user"]


def test_checks_flag_invented_numbers_and_wrong_language():
    request = build_request("पीएम किसान के लिए कौन से दस्तावेज़ चाहिए?", load_schemes())
    result = score(request, "You will get 987654 rupees.")
    assert result["unsupported_numbers"] == "987654"
    assert result["right_language"] == "NO"


def test_run_survives_a_failing_model_and_stops_at_the_spending_limit(tmp_path):
    def ask(model, request):
        if model == "broken/model":
            raise RuntimeError("HTTP 404")
        return "Answer [source:nothing]", 0.6

    rows = run(["broken/model", "good/model"], ["What help is there for a farm pond?"] * 3, 1.0, ask=ask, log=lambda *_: None)
    assert rows[0]["error"].startswith("RuntimeError") and rows[1]["answer"]
    assert sum(r["cost_usd"] for r in rows) <= 1.2 and len(rows) < 6
    table, reading = save(rows, tmp_path)
    assert list(csv.DictReader(table.open(encoding="utf-8-sig")))[1]["model"] == "good/model"
    assert "good/model" in reading.read_text(encoding="utf-8") and "good/model" in summary(rows)

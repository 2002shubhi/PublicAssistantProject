"""Guards the scheme catalog against bookkeeping slips that the rule engine would not notice."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = json.loads((ROOT / "data/schemes/initial_catalog.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((ROOT / "data/sources/source_manifest.json").read_text(encoding="utf-8"))


def conditions(rule):
    if rule is None:
        return []
    if "all" in rule or "any" in rule:
        return [c for key in ("all", "any") for part in rule.get(key, []) for c in conditions(part)]
    return [rule]


def test_every_cited_source_is_in_the_manifest():
    known = {s["url"] for s in MANIFEST["sources"]}
    missing = [(s["id"], x["url"]) for s in CATALOG for x in s["sources"] if x["url"] not in known]
    assert not missing


def test_rules_cite_only_sources_of_their_own_scheme():
    for scheme in CATALOG:
        ids = {x["source_id"] for x in scheme["sources"]}
        for cond in conditions(scheme["eligibility"]):
            assert cond["source_ids"], (scheme["id"], cond["field"])
            assert set(cond["source_ids"]) <= ids, (scheme["id"], cond["field"])


def test_required_profile_fields_match_the_rules():
    for scheme in CATALOG:
        ruled = {c["field"] for c in conditions(scheme["eligibility"])}
        assert set(scheme["required_profile_fields"]) == ruled, scheme["id"]


def test_verified_schemes_have_only_verified_sources():
    for scheme in CATALOG:
        if scheme["status"] == "verified":
            assert all(x["verification_status"] == "verified" for x in scheme["sources"]), scheme["id"]


def test_links_use_https():
    for scheme in CATALOG:
        assert scheme["application_url"].startswith("https://"), scheme["id"]
        for x in scheme["sources"]:
            assert x["url"].startswith("https://"), (scheme["id"], x["source_id"])


def _hindi_strings(node):
    if isinstance(node, dict):
        if "en" in node and isinstance(node.get("hi"), str):
            yield node["hi"]
        for value in node.values():
            yield from _hindi_strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from _hindi_strings(item)


def test_hindi_text_is_not_left_half_in_english():
    import re
    bad = [text for scheme in CATALOG for text in _hindi_strings(scheme)
           if re.search(r"[A-Za-z]{4,}", text)]
    assert not bad, bad[:5]

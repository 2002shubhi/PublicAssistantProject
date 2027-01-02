"""Maintainers' screen for checking crawler drafts. Run it on your own computer only; do not deploy it.

    .\\.venv\\Scripts\\python.exe -m streamlit run review_app.py --server.port 8502 --server.address localhost
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from crawler.cli import CANDIDATES, publish  # noqa: E402

st.set_page_config(page_title="Review scheme drafts", layout="wide")
st.title("Review scheme drafts")
st.caption("Open the official page, compare every line with it, then publish or reject. Published drafts stay 'needs review'.")

drafts = sorted(CANDIDATES.glob("*.json"))
if not drafts:
    st.info("No drafts waiting. Create some with:  python -m crawler.cli draft --url <official page>")
    st.stop()

chosen = st.selectbox("Draft", drafts, format_func=lambda p: p.stem)
record = json.loads(chosen.read_text(encoding="utf-8"))
crawl = record.get("crawl", {})
source = record["sources"][0]

if crawl.get("possible_duplicate_of"):
    st.warning(f"This looks like the scheme already in the catalog: {crawl['possible_duplicate_of']}. Usually you should reject it.")
if crawl.get("text_read_by") == "ocr":
    st.warning("The page was a scanned PDF read by AI. Check every figure against the original.")

st.link_button("Open the official page", source["url"])
left, right = st.columns(2)
with left:
    st.subheader(record["name"]["en"])
    st.write(record["name"].get("hi", ""))
    st.write(record["summary"]["en"])
    st.write(record["summary"].get("hi", ""))
    for heading, key in (("Benefits", "benefits"), ("Documents", "required_documents")):
        st.markdown(f"**{heading}**")
        for item in record.get(key, []):
            st.markdown(f"- {item['en']}" + (f"  \n  {item['hi']}" if item.get("hi") else ""))
with right:
    st.markdown("**Quoted from the page**")
    st.info(source["evidence"])
    st.caption(f"Fetched {source['retrieved_at']} · {crawl.get('facts_dropped_for_missing_evidence', 0)} unsupported facts were dropped · Hindi is a machine draft")

reviewer = st.text_input("Your name")
read_it = st.checkbox("I opened the official page and every line above matches it")
publish_column, reject_column = st.columns(2)
if publish_column.button("Publish to catalog", type="primary", disabled=not (read_it and reviewer.strip())):
    try:
        st.success(f"Published to {publish(record['id'], reviewer)}. Restart the website to load it.")
    except ValueError as exc:
        st.error(str(exc))
if reject_column.button("Reject (delete this draft)"):
    chosen.unlink()
    st.rerun()

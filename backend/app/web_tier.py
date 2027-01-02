"""Tier 2: answers from official government websites found by a live search.

These answers are NOT reviewed. They are only ever shown with an evidence label that says how much of the
answer an official page backs, and never with an eligibility verdict. The label is computed from the search
grounding data (which sentences are backed by which pages), not from the model's own opinion of itself.

Labels
  official_found       at least half of the statements are backed by a page on an official domain
  sources_disagree     the model reported that the official pages contradict each other
  unconfirmed          too little is backed, so no answer is shown; official pages found, if any, are offered as links

The answer is shown whole or not at all: Google's terms do not allow editing a grounded result.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from google.genai import errors as genai_errors
from google.genai import types as genai_types

from .chat_service import ChatUnavailableError, _gemini_client, _gemini_generate
from .models import Language
from .privacy import redact

# A page counts as official only if its host is, or ends with, one of these.
OFFICIAL_SUFFIXES = (".gov.in", ".nic.in", ".india.gov.in")
OFFICIAL_EXACT = ("gov.in", "nic.in", "india.gov.in")

PROMPTS = {
    Language.en: (
        "You help people in Rajasthan, India learn about government schemes. Search the web and answer ONLY from official "
        "Indian government websites (domains ending in .gov.in or .nic.in). Ignore news sites, blogs and agents.\n"
        "Rules: describe the scheme, its benefits, who it is meant for, documents and how to apply. Do NOT say whether the "
        "person qualifies. Do not invent amounts, dates or deadlines: give a figure only if an official page states it, and "
        "mention the page's date if it shows one. If you cannot find an official page, say so in one sentence.\n"
        "Keep it short and plain. Answer in English.\n"
        "On the very last line write exactly one of: AGREEMENT: single  |  AGREEMENT: agree  |  AGREEMENT: disagree "
        "(disagree only if official pages give conflicting facts)."
    ),
    Language.hi: (
        "आप राजस्थान के लोगों को सरकारी योजनाओं की जानकारी देते हैं। वेब पर खोजें और केवल भारत सरकार या राज्य सरकार की आधिकारिक "
        "वेबसाइटों (.gov.in या .nic.in) से उत्तर दें। समाचार साइटों, ब्लॉग और एजेंटों को अनदेखा करें।\n"
        "नियम: योजना, लाभ, किनके लिए है, दस्तावेज़ और आवेदन का तरीका बताएँ। यह न कहें कि व्यक्ति पात्र है या नहीं। राशि, तारीख या अंतिम तिथि "
        "तभी बताएँ जब आधिकारिक पेज में लिखी हो, और पेज की तारीख दिखे तो बताएँ। आधिकारिक पेज न मिले तो एक वाक्य में यही कहें।\n"
        "उत्तर छोटा और सरल हिंदी (देवनागरी) में दें।\n"
        "अंतिम पंक्ति में ठीक एक लिखें: AGREEMENT: single  |  AGREEMENT: agree  |  AGREEMENT: disagree "
        "(disagree केवल तब जब आधिकारिक पेज आपस में विरोधी तथ्य दें)।"
    ),
}

SEARCH_REQUESTS = (
    "Question about Indian government schemes (it may be in Hindi or Hinglish; search with English and Hindi terms): {question}\n"
    "Search official sites such as rajasthan.gov.in, myscheme.gov.in, india.gov.in.",
    "{question} (Rajasthan government official website)\nSearch in Hindi as well as English, using the official Hindi "
    "name of the service, and prefer department websites ending in rajasthan.gov.in.",
)


@dataclass
class WebSource:
    title: str
    url: str
    domain: str
    official: bool


TRANSLATE_PROMPT = (
    "Translate the text below into simple, clear Hindi (Devanagari). Translate faithfully: keep every number, amount, date, "
    "percentage and unit exactly as written, keep scheme names and website names as they are, and add or remove nothing. "
    "Output only the translation."
)
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def numbers_in(text: str) -> set[str]:
    """Every number in a text as plain digits, ignoring commas (so 4,00,000 equals 400,000)."""
    text = text.translate(_DEVANAGARI_DIGITS)
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def numbers_preserved(english: str, translated: str) -> bool:
    return numbers_in(english) == numbers_in(translated)


@dataclass
class WebAnswer:
    label: str                      # official_found | sources_disagree | unconfirmed
    answer: str                     # shown text, in the visitor's language when the translation passed its checks
    answer_en: str = ""             # the English text that was checked against the official pages
    translated: bool = False        # True when `answer` is a Hindi translation of `answer_en`
    sources: list[WebSource] = field(default_factory=list)
    backed: int = 0                 # statements backed by an official page
    total: int = 0                  # statements in the answer
    searches: list[str] = field(default_factory=list)
    collected_on: str = ""          # set for answers from pages collected earlier (page_search.py)
    search_suggestions: str = ""    # Google's own HTML; its terms require showing it, unchanged, with a grounded answer


def is_official_domain(host: str) -> bool:
    host = (host or "").lower().strip().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return host in OFFICIAL_EXACT or host.endswith(OFFICIAL_SUFFIXES)


def _domain_of(title: str | None, uri: str | None) -> str:
    """Grounding chunks title the page with its domain; fall back to the link's host when they do not."""
    title = (title or "").strip().lower()
    if title and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", title):
        return title
    return (urlparse(uri or "").hostname or "").lower()


def _split_agreement(text: str) -> tuple[str, str]:
    match = re.search(r"\n?\s*AGREEMENT:\s*(single|agree|disagree)\s*$", text.strip(), re.I)
    if not match:
        return text.strip(), "single"
    return text.strip()[: match.start()].strip(), match.group(1).lower()


def _grounding(response: Any) -> tuple[list[WebSource], list[tuple[str, set[int]]], list[str]]:
    candidates = getattr(response, "candidates", None) or []
    meta = getattr(candidates[0], "grounding_metadata", None) if candidates else None
    if meta is None:
        return [], [], []
    sources: list[WebSource] = []
    for chunk in getattr(meta, "grounding_chunks", None) or []:
        web = getattr(chunk, "web", None)
        domain = _domain_of(getattr(web, "title", None), getattr(web, "uri", None))
        sources.append(WebSource(
            title=getattr(web, "title", None) or domain,
            url=getattr(web, "uri", None) or "",
            domain=domain,
            official=is_official_domain(domain),
        ))
    supports: list[tuple[str, set[int]]] = []
    for support in getattr(meta, "grounding_supports", None) or []:
        segment = getattr(support, "segment", None)
        text = getattr(segment, "text", "") or ""
        supports.append((text, set(getattr(support, "grounding_chunk_indices", None) or [])))
    queries = list(getattr(meta, "web_search_queries", None) or [])
    return sources, supports, queries


def _search_suggestions(response: Any) -> str:
    candidates = getattr(response, "candidates", None) or []
    meta = getattr(candidates[0], "grounding_metadata", None) if candidates else None
    return getattr(getattr(meta, "search_entry_point", None), "rendered_content", None) or ""


def _sentences(text: str) -> list[str]:
    """The statements in an answer. Headings ("Documents required:", "### Benefits") claim nothing and are skipped."""
    parts = re.split(r"(?<=[.!?।])\s+|\n+", text)
    return [p for p in parts
            if len(p.strip(" *#-:•")) > 3 and not p.strip().startswith("#") and not p.strip().rstrip("*").endswith(":")]


def build_web_answer(response: Any) -> WebAnswer:
    """Turn a grounded Gemini response into a labelled WebAnswer. Pure function so it can be tested without the network."""
    text, agreement = _split_agreement(getattr(response, "text", "") or "")
    sources, supports, queries = _grounding(response)
    official_idx = {i for i, source in enumerate(sources) if source.official}
    sentences = _sentences(text)
    backed_sentences = 0
    for sentence in sentences:
        for seg_text, indices in supports:
            # a cited stretch can start or end mid-sentence or cover several, so compare it piece by piece
            if indices & official_idx and any(part.strip() in sentence or sentence in part for part in _sentences(seg_text)):
                backed_sentences += 1
                break
    official_sources = [s for s in sources if s.official]
    # de-duplicate by link
    seen: set[str] = set()
    official_sources = [s for s in official_sources if not (s.url in seen or seen.add(s.url))]
    share = float(os.getenv("WEB_MIN_BACKED_SHARE", "0.5"))
    if not text or not official_sources or backed_sentences == 0 or backed_sentences < share * len(sentences):
        return WebAnswer(
            label="unconfirmed", answer="", sources=official_sources, searches=queries, backed=backed_sentences,
            total=len(sentences), search_suggestions=_search_suggestions(response) if official_sources else "",
        )
    label = "sources_disagree" if agreement == "disagree" else "official_found"
    return WebAnswer(
        label=label, answer=text, answer_en=text, sources=official_sources,
        backed=backed_sentences, total=len(sentences), searches=queries,
        search_suggestions=_search_suggestions(response),
    )


def _translate_to_hindi(api_client: Any, english: str) -> str:
    response = _gemini_generate(
        api_client,
        contents=english,
        config=genai_types.GenerateContentConfig(
            system_instruction=TRANSLATE_PROMPT,
            max_output_tokens=int(os.getenv("WEB_TIER_MAX_OUTPUT_TOKENS", "1200")),
        ),
    )
    return (response.text or "").strip()


def search_official_web(question: str, language: Language = Language.en, client: Any | None = None) -> WebAnswer:
    """Run one grounded search. Raises ChatUnavailableError if the provider is not set up or fails.

    English first: official pages are mostly English, so the search and the answer are in English (this is what gets
    checked against the pages). For Hindi visitors the finished answer is then translated, and the translation is used
    only if it keeps every number; otherwise the English text is shown. This follows the CrossRAG finding in
    arXiv 2504.03616 that answering from documents in one common language beats mixing languages in one step.
    """
    if client is None and not os.getenv("GEMINI_API_KEY"):
        raise ChatUnavailableError("Gemini is not configured")
    api_client = client or _gemini_client()
    question = redact(question)[0]
    # Which pages Google returns varies a lot between runs and wordings, so a weak result gets one more try.
    answer = None
    for request in SEARCH_REQUESTS[: max(1, int(os.getenv("WEB_SEARCH_ATTEMPTS", "2")))]:
        try:
            response = _gemini_generate(
                api_client,
                contents=request.format(question=question),
                config=genai_types.GenerateContentConfig(
                    system_instruction=PROMPTS[Language.en],
                    tools=[genai_types.Tool(google_search=genai_types.GoogleSearch())],
                    max_output_tokens=int(os.getenv("WEB_TIER_MAX_OUTPUT_TOKENS", "1200")),
                ),
            )
        except genai_errors.APIError as exc:
            if answer is None:
                raise ChatUnavailableError("Web search request failed") from exc
            break
        result = build_web_answer(response)
        if answer is None or result.label != "unconfirmed" or len(result.sources) > len(answer.sources):
            answer = result
        if answer.label != "unconfirmed":
            break
    if language == Language.hi and answer.label != "unconfirmed":
        try:
            hindi = _translate_to_hindi(api_client, answer.answer_en)
        except genai_errors.APIError:
            hindi = ""
        if hindi and re.search(r"[\u0900-\u097F]", hindi) and numbers_preserved(answer.answer_en, hindi):
            answer.answer, answer.translated = hindi, True
    return answer

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Scheme
from .repository import load_schemes

ALIASES = {
    "ujjwala": "pmuy",
    "suraksha bima": "pmsby",
    "jeevan jyoti": "pmjjby",
    "svanidhi": "pm-svanidhi",
    "kisan samman": "pm-kisan",
    "fasal bima": "pmfby-rajasthan-2026",
    "nikshay": "nikshay-poshan",
    "kusum": "pm-kusum-rajasthan",
    "ayushman": "maa-health-insurance",
    "rajshri": "mukhyamantri-rajshri",
    # Hindi (Devanagari) names and common spellings
    "उज्ज्वला": "pmuy",
    "उज्जवला": "pmuy",
    "सुरक्षा बीमा": "pmsby",
    "जीवन ज्योति": "pmjjby",
    "स्वनिधि": "pm-svanidhi",
    "किसान सम्मान": "pm-kisan",
    "फसल बीमा": "pmfby-rajasthan-2026",
    "निक्षय": "nikshay-poshan",
    "कुसुम": "pm-kusum-rajasthan",
    "आयुष्मान": "maa-health-insurance",
    "राजश्री": "mukhyamantri-rajshri",
    "जननी": "janani-shishu-suraksha",
}
STOP_WORDS = {
    "a", "about", "and", "are", "can", "do", "for", "how", "i", "in", "is", "me", "of",
    "on", "or", "scheme", "schemes", "tell", "the", "to", "what", "which", "with",
    # common Hindi function words
    "क्या", "है", "हैं", "के", "की", "का", "को", "में", "और", "से", "मुझे", "मेरे", "बताएं", "बताइए",
    "बताओ", "कौन", "योजना", "योजनाएं", "योजनाएँ", "लिए", "पर", "कि", "या", "भी", "बारे",
}
BROAD_TERMS = {"all", "available", "catalog", "compare", "comparison", "options", "schemes"}


@dataclass(frozen=True)
class RetrievedScheme:
    scheme: Scheme
    score: float


def normalize(value: str) -> str:
    # keep Latin letters, digits and Devanagari so Hindi questions can be matched too
    return re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", value.lower()).strip()


def searchable_text(scheme: Scheme) -> str:
    parts = [
        scheme.id,
        scheme.name.en,
        scheme.summary.en,
        scheme.category,
        scheme.department,
        *(item.en for item in scheme.benefits),
        *(item.en for item in scheme.required_documents),
        *(item.en for item in scheme.unresolved_conditions),
        scheme.name.hi or "",
        scheme.summary.hi or "",
        *(item.hi or "" for item in scheme.benefits),
        *(item.hi or "" for item in scheme.required_documents),
        *(source.title for source in scheme.sources),
        *(source.evidence for source in scheme.sources),
    ]
    return normalize(" ".join(parts))


def retrieve_schemes(question: str, schemes: list[Scheme] | None = None, top_k: int = 4) -> list[RetrievedScheme]:
    catalog = schemes if schemes is not None else load_schemes()
    query = normalize(question)
    query_tokens = {token for token in query.split() if token not in STOP_WORDS and len(token) > 1}
    alias_ids = {scheme_id for alias, scheme_id in ALIASES.items() if alias in query}
    broad = "compare" in query_tokens or (query_tokens and query_tokens <= BROAD_TERMS)

    ranked: list[RetrievedScheme] = []
    for scheme in catalog:
        text = searchable_text(scheme)
        name = normalize(scheme.name.en)
        score = 0.0
        if scheme.id in alias_ids:
            score += 20
        hindi_name = normalize(scheme.name.hi or "")
        if query and (query in name or name in query):
            score += 16
        elif query and hindi_name and (query in hindi_name or hindi_name in query):
            score += 16
        if normalize(scheme.id) in query:
            score += 14
        overlap = query_tokens & set(text.split())
        score += len(overlap) * 1.5
        if scheme.category in query_tokens:
            score += 3
        if broad:
            score = max(score, 1)
        if score >= 3 or broad:
            ranked.append(RetrievedScheme(scheme=scheme, score=score))

    ranked.sort(key=lambda item: (-item.score, item.scheme.name.en))
    return ranked[: max(1, min(top_k, 8))]

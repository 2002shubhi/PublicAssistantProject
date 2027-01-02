from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .models import Scheme
from .repository import load_schemes

ALIASES = {
    "ujjwala": "pmuy",
    "ration card": "nfsa-ration-card",
    "राशन कार्ड": "nfsa-ration-card",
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
    "पीएम किसान": "pm-kisan",
    "प्रधानमंत्री किसान": "pm-kisan",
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
    # Automatically collected records list many everyday papers ("caste certificate", "bank passbook"). Matching on
    # those would answer "how do I get a caste certificate" with a scholarship, so only their topic is searched.
    documents = [] if scheme.confidence else scheme.required_documents
    sources = [] if scheme.confidence else scheme.sources
    parts = [
        scheme.id,
        scheme.name.en,
        scheme.summary.en,
        scheme.category,
        scheme.department,
        *(item.en for item in scheme.benefits),
        *(item.en for item in documents),
        *(item.en for item in scheme.unresolved_conditions),
        scheme.name.hi or "",
        scheme.summary.hi or "",
        *(item.hi or "" for item in scheme.benefits),
        *(item.hi or "" for item in documents),
        *(source.title for source in sources),
        *(source.evidence for source in sources),
    ]
    return normalize(" ".join(parts))


def retrieve_schemes(question: str, schemes: list[Scheme] | None = None, top_k: int = 4) -> list[RetrievedScheme]:
    catalog = schemes if schemes is not None else load_schemes()
    gate_on = os.getenv("RETRIEVAL_REQUIRE_DISTINCTIVE", "1") != "0"
    query = normalize(question)
    query_tokens = {token for token in query.split() if token not in STOP_WORDS and len(token) > 1}
    alias_ids = {scheme_id for alias, scheme_id in ALIASES.items() if alias in query}
    broad = "compare" in query_tokens or (query_tokens and query_tokens <= BROAD_TERMS)

    texts = {scheme.id: searchable_text(scheme) for scheme in catalog}
    word_sets = {scheme_id: set(text.split()) for scheme_id, text in texts.items()}

    def is_distinctive(token: str) -> bool:
        """A word found in at most two schemes ("tb", "solar", "disability") points at a specific scheme; "documents" or "subsidy" do not."""
        return sum(1 for words in word_sets.values() if token in words) <= 2

    ranked: list[RetrievedScheme] = []
    for scheme in catalog:
        text = texts[scheme.id]
        name = normalize(scheme.name.en)
        score = 0.0
        named = False  # the question names this scheme (alias, full name, or id): always a strong match
        if scheme.id in alias_ids:
            score += 20
            named = True
        hindi_name = normalize(scheme.name.hi or "")
        if query and (query in name or name in query):
            score += 16
            named = True
        elif query and hindi_name and (query in hindi_name or hindi_name in query):
            score += 16
            named = True
        if normalize(scheme.id) in query:
            score += 14
            named = True
        overlap = query_tokens & word_sets[scheme.id]
        score += len(overlap) * 1.5
        if scheme.category in query_tokens:
            score += 3
        if broad:
            score = max(score, 1)
        # Minimum-match gate: a scheme the question does not name must share at least one distinctive word with it (as well as
        # the usual two-word overlap). Questions made only of generic words, such as "land loan subsidy", now count as
        # "not covered" instead of pulling in loosely related schemes, so the app can say so or offer the live official-site search.
        # Tune with RETRIEVAL_REQUIRE_DISTINCTIVE=0 to switch the gate off.
        distinctive = any(is_distinctive(token) for token in overlap)
        if named or broad or (score >= 3 and (distinctive or not gate_on)):
            ranked.append(RetrievedScheme(scheme=scheme, score=score))

    ranked.sort(key=lambda item: (-item.score, item.scheme.name.en))
    return ranked[: max(1, min(top_k, 8))]

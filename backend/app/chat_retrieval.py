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
}
STOP_WORDS = {
    "a", "about", "and", "are", "can", "do", "for", "how", "i", "in", "is", "me", "of",
    "on", "or", "scheme", "schemes", "tell", "the", "to", "what", "which", "with",
}
BROAD_TERMS = {"all", "available", "catalog", "compare", "comparison", "options", "schemes"}


@dataclass(frozen=True)
class RetrievedScheme:
    scheme: Scheme
    score: float


def normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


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
        if query and (query in name or name in query):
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

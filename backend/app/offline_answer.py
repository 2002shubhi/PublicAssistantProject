"""Catalog-only answers that need no API key.

Used when no Gemini/Anthropic key is configured (or the AI service fails). It never
decides eligibility: it only shows what the reviewed catalog says about the schemes
that best match the question, with their official sources.
"""
from __future__ import annotations

import os

from .chat_retrieval import retrieve_schemes
from .models import ChatCitation, ChatResponse, Language, Scheme
from .repository import load_schemes
from .scheme_labels import DETAIL_SECTIONS, LABELS

TEXT = {
    Language.en: {
        "intro": "AI chat is not switched on, so here is what the reviewed catalog says about the closest schemes.",
        "benefits": "Possible benefits",
        "documents": "Documents mentioned in the record",
        "review": "Still awaiting official verification",
        "apply": "Official application information",
        "none": (
            "I could not find a matching scheme in the catalog. Try a scheme name (for example "
            "PM-KISAN, Ujjwala, Fasal Bima), or ask about benefits, documents or how to apply."
        ),
        "footer": "This is not an eligibility decision. Use the Guided screening form above to check a profile.",
    },
    Language.hi: {
        "intro": "AI चैट चालू नहीं है, इसलिए समीक्षित सूची में सबसे मिलती-जुलती योजनाओं की जानकारी यहाँ है।",
        "benefits": "संभावित लाभ",
        "documents": "रिकॉर्ड में उल्लिखित दस्तावेज़",
        "review": "आधिकारिक सत्यापन बाकी है",
        "apply": "आधिकारिक आवेदन जानकारी",
        "none": (
            "सूची में कोई मेल खाती योजना नहीं मिली। योजना का नाम (जैसे पीएम-किसान, उज्ज्वला, फसल बीमा) "
            "लिखें, या लाभ, दस्तावेज़ या आवेदन के बारे में पूछें।"
        ),
        "footer": "यह पात्रता का निर्णय नहीं है। प्रोफ़ाइल जाँचने के लिए ऊपर के मार्गदर्शित फ़ॉर्म का उपयोग करें।",
    },
}


def llm_configured(provider: str | None = None) -> bool:
    """True when an API key for the selected chat provider is present (the key itself is never read out)."""
    selected = (provider or os.getenv("LLM_PROVIDER", "gemini")).lower()
    if selected == "anthropic":
        return bool(os.getenv("ANTHROPIC_API_KEY"))
    return bool(os.getenv("GEMINI_API_KEY"))


def _describe(scheme: Scheme, language: Language) -> str:
    labels = TEXT[language]
    lines = [f"**{scheme.name.resolve(language)}** — {scheme.summary.resolve(language)}"]
    if scheme.confidence:
        lines.append(f"- {LABELS[scheme.label][language.value]['meaning']}")
    if scheme.benefits:
        lines.append(f"- {labels['benefits']}: " + "; ".join(item.resolve(language) for item in scheme.benefits))
    if scheme.required_documents:
        lines.append(f"- {labels['documents']}: " + "; ".join(item.resolve(language) for item in scheme.required_documents))
    if scheme.unresolved_conditions:
        lines.append(f"- {labels['review']}: " + "; ".join(item.en for item in scheme.unresolved_conditions))
    for field, headings in DETAIL_SECTIONS:
        if getattr(scheme, field):
            lines.append(f"- {headings[language.value]}: " + "; ".join(item.resolve(language) for item in getattr(scheme, field)))
    lines.append(f"- {labels['apply']}: {scheme.application_url}")
    return "\n".join(lines)


def answer_offline(question: str, language: Language = Language.en, schemes: list[Scheme] | None = None, top_k: int = 3) -> ChatResponse:
    catalog = schemes if schemes is not None else load_schemes()
    labels = TEXT[language]
    matches = [item.scheme for item in retrieve_schemes(question, schemes=catalog, top_k=top_k)]
    if not matches:
        return ChatResponse(answer=labels["none"], citations=[], scheme_ids=[])
    body = "\n\n".join(_describe(scheme, language) for scheme in matches)
    citations = [
        ChatCitation(
            source_id=source.source_id,
            title=source.title,
            url=source.url,
            authority=source.authority,
            retrieved_at=source.retrieved_at,
            verification_status=source.verification_status,
        )
        for scheme in matches
        for source in scheme.sources[:1]
    ]
    return ChatResponse(
        answer=f"{labels['intro']}\n\n{body}\n\n_{labels['footer']}_",
        citations=citations,
        scheme_ids=[scheme.id for scheme in matches],
    )

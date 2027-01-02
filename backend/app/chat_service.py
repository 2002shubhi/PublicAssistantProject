from __future__ import annotations

import json
import os
import re
from typing import Any

import anthropic
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from .chat_retrieval import RetrievedScheme, retrieve_schemes
from .models import (
    ApplicantProfile,
    ChatCitation,
    ChatMessage,
    ChatResponse,
    Decision,
    EligibilityResult,
    Language,
    ProfileExtraction,
    Relevance,
    Scheme,
    SourceReference,
)
from .privacy import redact
from .repository import load_schemes
from .scheme_labels import DETAIL_SECTIONS, screenable
from .services import evaluate_scheme

SYSTEM_PROMPT = """You answer questions about a curated government-scheme catalog.
Use only the catalog and deterministic screening evidence supplied in the current request. Do not use prior knowledge.
Never independently decide eligibility or change a deterministic decision. Use these exact evidence labels: verified potentially_eligible means "Possible match under verified rules"; a needs_review scheme relevant to the profile means "Relevant to your profile, rules awaiting verification"; verified likely_ineligible means "Likely not a match under verified rules"; verified records with missing facts mean "More information needed".
If the evidence does not answer the question, say so plainly. Preserve needs-review caveats.
Never request Aadhaar, Jan Aadhaar, account numbers, or uploaded documents.
Cite factual claims using source markers exactly like [source:SOURCE_ID]. Keep the answer concise and practical.
A scheme with record_label "official_page" or "incomplete" was collected automatically from official pages: say that it has not been checked by our team, state its conditions only as the page states them, and never say whether the person qualifies.
"""
EXTRACTION_PROMPT = """Understand Devanagari Hindi, English, and conversational Hinglish. Extract only profile facts explicitly stated in the latest user message.
Return JSON with `updates` and `cleared_fields`. Never infer unstated facts.
Use only the allowed field names in the schema. Put a field in cleared_fields only when the user explicitly asks to forget, remove, or clear it.
Handle Hindi/English negation accurately (for example, "मैं किसान नहीं हूँ" means is_farmer=false), preserve explicit numbers and units, and support corrections or forget/remove commands.
Ignore Aadhaar, Jan Aadhaar, account numbers, document numbers, names, phone numbers, addresses, and other identifiers.
Normalize gender and enum-like strings to lowercase snake_case. Use booleans only for explicit yes/no facts.
"""
NO_MATCH_ANSWERS = {Language.en: "I could not find enough relevant information in the current scheme catalog. Try asking about a scheme by name, its benefits, required documents, or application process.", Language.hi: "मौजूदा योजना सूची में पर्याप्त संबंधित जानकारी नहीं मिली। योजना का नाम, लाभ, आवश्यक दस्तावेज़ या आवेदन प्रक्रिया पूछकर देखें।"}
SENSITIVE_PATTERN = re.compile(r"\b(aadhaar|jan aadhaar|account number|bank number|phone number|document number)\b", re.I)
PROFILE_FIELDS = frozenset(ApplicantProfile.model_fields)
FOLLOW_UP_LABELS_EN = {
    "resident_state": "Which state do you live in?",
    "age": "What is your age?",
    "gender": "What gender should be used where a scheme requires it?",
    "is_farmer": "Are you a farmer?",
    "owns_or_leases_agricultural_land": "Do you own or lease agricultural land?",
    "owns_cultivable_land": "Does your family own cultivable land recorded in land records?",
    "has_pmkisan_exclusion": "Does a PM-KISAN exclusion category apply to your family?",
    "has_irrigation_source": "Do you have an irrigation source?",
    "agricultural_land_hectares": "How many hectares of agricultural land do you own?",
    "irrigated_land_hectares": "How many hectares of irrigated agricultural land do you have?",
    "farm_pond_capacity_m3": "What capacity in cubic metres is the proposed farm pond?",
    "fencing_group_farmers": "How many farmers are in the fencing group?",
    "fencing_group_land_hectares": "How many hectares does the fencing group cover?",
    "diggi_capacity_litres": "What capacity in litres is the proposed diggi?",
    "is_in_canal_command_area": "Is the proposed diggi in a canal command area?",
    "uses_required_micro_irrigation": "Will you use the required drip or sprinkler water-saving system?",
    "micro_irrigation_component": "Are you applying for drip or sprinkler assistance?",
    "machinery_is_tractor_driven": "Is the requested machinery tractor-driven?",
    "tractor_registered_to_applicant": "If tractor-driven, is the tractor registered to you?",
    "received_same_machinery_subsidy_within_3_years": "Have you received subsidy for the same machinery type in the last three years?",
    "received_sprinkler_subsidy_within_7_years": "Have you received sprinkler assistance in the last seven years?",
    "has_agricultural_electricity_connection": "Do you have an agricultural electricity connection?",
    "solar_pump_requested_hp": "What solar-pump horsepower are you requesting: 3, 5, 7.5, or 10 HP?",
    "has_participating_bank_account": "Do you have an account at a participating bank or post office?",
    "is_street_vendor": "Are you a street vendor or hawker?",
    "has_vendor_certificate_or_lor": "Do you have a vendor certificate, ID, or approved Letter of Recommendation?",
    "household_has_lpg_connection": "Does your household already have an OMC LPG connection?",
    "is_poor_household": "Can you submit the prescribed poor-household declaration?",
    "is_pregnant": "Are you currently pregnant?",
    "is_lactating": "Are you currently lactating?",
    "has_disability": "Do you have a disability?",
    "is_widowed": "Are you widowed?",
    "is_notified_tb_patient": "Are you registered as a notified TB patient in Nikshay?",
    "is_on_tb_treatment": "Are you currently on anti-TB treatment?",
}
FOLLOW_UP_LABELS_HI = {field: label for field, label in FOLLOW_UP_LABELS_EN.items()}
FOLLOW_UP_LABELS_HI.update({
    "resident_state": "आप किस राज्य में रहते हैं?",
    "age": "आपकी आयु क्या है?",
    "gender": "जहाँ योजना के लिए आवश्यक हो, वहाँ कौन-सा लिंग दर्ज किया जाए?",
    "is_farmer": "क्या आप किसान हैं?",
    "owns_or_leases_agricultural_land": "क्या आपके पास कृषि भूमि का स्वामित्व या पट्टा है?",
    "agricultural_land_hectares": "आपके पास कितने हेक्टेयर कृषि भूमि है?",
    "irrigated_land_hectares": "आपके पास कितने हेक्टेयर सिंचित कृषि भूमि है?",
    "has_irrigation_source": "क्या आपके पास सिंचाई का स्रोत है?",
    "is_pregnant": "क्या आप वर्तमान में गर्भवती हैं?",
    "has_disability": "क्या आपको दिव्यांगता है?",
    "is_widowed": "क्या आप विधवा हैं?",
})
SYSTEM_PROMPTS = {
    Language.en: SYSTEM_PROMPT + "\nAnswer only in English.",
    Language.hi: SYSTEM_PROMPT + "\nकेवल सरल, स्पष्ट हिंदी (देवनागरी) में उत्तर दें। आधिकारिक योजना नाम और संक्षिप्त नाम यथावत रख सकते हैं।",
}


class ChatUnavailableError(RuntimeError):
    pass


def _source_payload(source: SourceReference) -> dict[str, str | None]:
    return {
        "source_id": source.source_id,
        "title": source.title,
        "authority": source.authority,
        "retrieved_at": source.retrieved_at,
        "verification_status": source.verification_status,
        "locator": source.locator,
        "evidence": source.evidence,
        "url": source.url,
    }


def _scheme_payload(scheme: Scheme, language: Language) -> dict[str, Any]:
    return {
        "id": scheme.id,
        "name": scheme.name.resolve(language),
        "status": scheme.status,
        "summary": scheme.summary.resolve(language),
        "category": scheme.category,
        "department": scheme.department,
        "benefits": [item.resolve(language) for item in scheme.benefits],
        "required_documents": [item.resolve(language) for item in scheme.required_documents],
        "application_url": scheme.application_url,
        "unresolved_conditions": [item.en for item in scheme.unresolved_conditions],
        "record_label": scheme.label,
        **{field: [item.resolve(language) for item in getattr(scheme, field)] for field, _ in DETAIL_SECTIONS},
        "sources": [_source_payload(source) for source in scheme.sources],
    }


def _messages(question: str, history: list[ChatMessage], evidence: str) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for item in history[-6:]:
        if not messages and item.role == "assistant":
            continue
        if messages and messages[-1]["role"] == item.role:
            messages[-1]["content"] += "\n" + item.content
        else:
            messages.append({"role": item.role, "content": item.content})
    if messages and messages[-1]["role"] == "user":
        question = f"{messages.pop()['content']}\n{question}"
    messages.append({"role": "user", "content": f"GROUNDED EVIDENCE:\n{evidence}\n\nQUESTION:\n{question}"})
    return messages


def _citations(answer: str, schemes: list[Scheme]) -> list[ChatCitation]:
    # models sometimes write "[source: id]" or "[source:id1, id2]"; accept those too
    source_ids: set[str] = set()
    for group in re.findall(r"\[source:\s*([^\]]+)\]", answer):
        source_ids.update(re.findall(r"[A-Za-z0-9._-]+", group))
    available = {source.source_id: source for scheme in schemes for source in scheme.sources}
    return [
        ChatCitation(
            source_id=source.source_id,
            title=source.title,
            url=source.url,
            authority=source.authority,
            retrieved_at=source.retrieved_at,
            verification_status=source.verification_status,
        )
        for source_id, source in available.items()
        if source_id in source_ids
    ]


def _profile_schema() -> dict[str, Any]:
    schema = ApplicantProfile.model_json_schema()
    properties = schema["properties"]
    return {
        "type": "object",
        "properties": {
            "updates": {
                "type": "object",
                "properties": properties,
                "additionalProperties": False,
            },
            "cleared_fields": {
                "type": "array",
                "items": {"type": "string", "enum": sorted(PROFILE_FIELDS)},
            },
        },
        "required": ["updates", "cleared_fields"],
        "additionalProperties": False,
    }


def _validate_extraction(payload: dict[str, Any]) -> ProfileExtraction:
    extraction = ProfileExtraction.model_validate(payload)
    unknown = set(extraction.updates) - PROFILE_FIELDS
    if unknown:
        raise ChatUnavailableError("Profile extraction returned unsupported fields")
    ApplicantProfile.model_validate(extraction.updates)
    extraction.cleared_fields = [field for field in extraction.cleared_fields if field in PROFILE_FIELDS]
    return extraction


def _extract_anthropic(question: str, client: Any | None) -> ProfileExtraction:
    if client is None and not os.getenv("ANTHROPIC_API_KEY"):
        raise ChatUnavailableError("Anthropic is not configured")
    api_client = client or anthropic.Anthropic(timeout=float(os.getenv("ANTHROPIC_TIMEOUT_SECONDS", "30")), max_retries=2)
    try:
        response = api_client.messages.create(
            model=os.getenv("ANTHROPIC_MODEL", "claude-opus-4-7"),
            max_tokens=700,
            cache_control={"type": "ephemeral"},
            system=EXTRACTION_PROMPT,
            messages=[{"role": "user", "content": question}],
            output_config={"format": {"type": "json_schema", "schema": _profile_schema()}},
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        return _validate_extraction(json.loads(text))
    except (anthropic.APIError, ValueError, json.JSONDecodeError) as exc:
        raise ChatUnavailableError("Anthropic profile extraction failed") from exc


def _gemini_client() -> Any:
    timeout_ms = int(float(os.getenv("GEMINI_TIMEOUT_SECONDS", "15")) * 1000)
    return genai.Client(api_key=os.getenv("GEMINI_API_KEY"), http_options=genai_types.HttpOptions(timeout=timeout_ms))


def _gemini_models() -> list[str]:
    """Primary model first, then backups used when the primary is overloaded."""
    primary = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    backups = [m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.1-flash-lite,gemini-3.6-flash").split(",") if m.strip()]
    return list(dict.fromkeys([primary, *backups]))


def _gemini_generate(api_client: Any, **kwargs: Any) -> Any:
    """generate_content with automatic fallback to backup models on temporary errors (429/5xx)."""
    last_error: Exception | None = None
    for model in _gemini_models():
        try:
            return api_client.models.generate_content(model=model, **kwargs)
        except genai_errors.APIError as exc:
            last_error = exc
            # temporary overload (429/5xx) or a model this key cannot use (404): try the next model
            if getattr(exc, "code", None) not in (404, 429, 500, 502, 503, 504):
                raise
    assert last_error is not None
    raise last_error


def _extract_gemini(question: str, client: Any | None) -> ProfileExtraction:
    if client is None and not os.getenv("GEMINI_API_KEY"):
        raise ChatUnavailableError("Gemini is not configured")
    api_client = client or _gemini_client()
    try:
        response = _gemini_generate(
            api_client,
            contents=question,
            config=genai_types.GenerateContentConfig(
                system_instruction=EXTRACTION_PROMPT,
                response_mime_type="application/json",
                response_json_schema=_profile_schema(),
                max_output_tokens=700,
            ),
        )
        return _validate_extraction(json.loads(response.text or "{}"))
    except (genai_errors.APIError, ValueError, json.JSONDecodeError) as exc:
        raise ChatUnavailableError("Gemini profile extraction failed") from exc


def merge_profile(profile: ApplicantProfile, extraction: ProfileExtraction) -> tuple[ApplicantProfile, list[str]]:
    values = profile.model_dump(exclude_none=True)
    changed: list[str] = []
    for field in extraction.cleared_fields:
        if field in values:
            values.pop(field)
            changed.append(field)
    for field, value in extraction.updates.items():
        if value is not None and values.get(field) != value:
            values[field] = value
            changed.append(field)
    return ApplicantProfile.model_validate(values), sorted(set(changed))


def screen_profile(profile: ApplicantProfile, schemes: list[Scheme], language: Language) -> tuple[list[EligibilityResult], list[str]]:
    results = [evaluate_scheme(scheme, profile, language) for scheme in schemes]
    priority = {
        (Decision.potentially_eligible, Relevance.relevant_unverified): 0,
        (Decision.insufficient_information, Relevance.relevant_unverified): 1,
        (Decision.insufficient_information, Relevance.more_information_required): 2,
        (Decision.likely_ineligible, Relevance.probably_not_relevant): 4,
    }
    results.sort(key=lambda result: (priority.get((result.decision, result.relevance), 3), result.scheme_name))
    useful = results[:6]
    follow_up: list[str] = []
    for result in useful:
        if result.relevance == Relevance.probably_not_relevant:
            continue
        for field in result.missing_fields:
            if field in FOLLOW_UP_LABELS_EN and field not in follow_up:
                follow_up.append(field)
            if len(follow_up) == 3:
                return useful, follow_up
    return useful, follow_up


def _anthropic_answer(messages: list[dict[str, str]], client: Any | None, language: Language) -> str:
    api_client = client or anthropic.Anthropic(timeout=float(os.getenv("ANTHROPIC_TIMEOUT_SECONDS", "30")), max_retries=2)
    try:
        response = api_client.messages.create(
            model=os.getenv("ANTHROPIC_MODEL", "claude-opus-4-7"),
            max_tokens=int(os.getenv("ANTHROPIC_MAX_TOKENS", "1200")),
            cache_control={"type": "ephemeral"},
            system=SYSTEM_PROMPTS[language],
            messages=messages,
        )
    except anthropic.APIError as exc:
        raise ChatUnavailableError("Anthropic request failed") from exc
    return "".join(block.text for block in response.content if block.type == "text").strip()


def _gemini_answer(messages: list[dict[str, str]], client: Any | None, language: Language) -> str:
    api_client = client or _gemini_client()
    contents = [
        genai_types.Content(
            role="model" if message["role"] == "assistant" else "user",
            parts=[genai_types.Part.from_text(text=message["content"])],
        )
        for message in messages
    ]
    try:
        response = _gemini_generate(
            api_client,
            contents=contents,
            config=genai_types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPTS[language],
                max_output_tokens=int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "1200")),
            ),
        )
    except genai_errors.APIError as exc:
        raise ChatUnavailableError("Gemini request failed") from exc
    return (response.text or "").strip()


def answer_catalog_question(
    question: str,
    history: list[ChatMessage] | None = None,
    client: Any | None = None,
    schemes: list[Scheme] | None = None,
    provider: str | None = None,
    profile: ApplicantProfile | None = None,
    language: Language = Language.en,
) -> ChatResponse:
    # never send ID or phone numbers to the AI provider
    question = redact(question)[0]
    history = [item.model_copy(update={"content": redact(item.content)[0]}) for item in history or []]
    catalog = schemes if schemes is not None else load_schemes()
    selected_provider = (provider or os.getenv("LLM_PROVIDER", "gemini")).lower()
    if selected_provider == "gemini":
        extraction = _extract_gemini(question, client)
    elif selected_provider == "anthropic":
        extraction = _extract_anthropic(question, client)
    else:
        raise ChatUnavailableError("Unsupported chat provider")

    merged_profile, changed_fields = merge_profile(profile or ApplicantProfile(), extraction)
    has_profile = bool(merged_profile.model_dump(exclude_none=True))
    screening_results, follow_up_fields = screen_profile(merged_profile, screenable(catalog), language) if has_profile else ([], [])

    retrieved = retrieve_schemes(question, schemes=catalog, top_k=int(os.getenv("CHAT_RETRIEVAL_LIMIT", "4")))
    evidence_schemes = {item.scheme.id: item.scheme for item in retrieved}
    for result in screening_results:
        scheme = next(scheme for scheme in catalog if scheme.id == result.scheme_id)
        evidence_schemes[scheme.id] = scheme
    if not evidence_schemes and not changed_fields:
        return ChatResponse(answer=NO_MATCH_ANSWERS[language], citations=[], scheme_ids=[], profile=merged_profile)

    evidence = json.dumps(
        {
            "catalog": [_scheme_payload(scheme, language) for scheme in evidence_schemes.values()],
            "profile_facts": merged_profile.model_dump(exclude_none=True),
            "deterministic_screening": [result.model_dump(mode="json") for result in screening_results],
            "follow_up_questions": [(FOLLOW_UP_LABELS_HI if language == Language.hi else FOLLOW_UP_LABELS_EN)[field] for field in follow_up_fields],
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    messages = _messages(question, history or [], evidence)
    answer = _gemini_answer(messages, client, language) if selected_provider == "gemini" else _anthropic_answer(messages, client, language)
    if not answer:
        raise ChatUnavailableError("Chat provider returned no answer")
    schemes_used = list(evidence_schemes.values())
    return ChatResponse(
        answer=answer,
        citations=_citations(answer, schemes_used),
        scheme_ids=[scheme.id for scheme in schemes_used],
        profile=merged_profile,
        changed_fields=changed_fields,
        screening_results=screening_results,
        follow_up_fields=follow_up_fields,
    )

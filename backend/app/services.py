from __future__ import annotations

from .models import ApplicantProfile, Decision, EligibilityResult, Language, Relevance, Scheme, SchemeStatus
from .rules import TruthValue, evaluate_rule


def evaluate_relevance(scheme: Scheme, profile: ApplicantProfile, language: Language = Language.en) -> tuple[Relevance, list]:
    if scheme.relevance is None:
        return Relevance.more_information_required, []
    evaluation = evaluate_rule(scheme.relevance, profile, language)
    relevance = {
        TruthValue.true: Relevance.relevant_unverified,
        TruthValue.false: Relevance.probably_not_relevant,
        TruthValue.unknown: Relevance.more_information_required,
    }[evaluation.value]
    return relevance, evaluation.conditions


def evaluate_scheme(scheme: Scheme, profile: ApplicantProfile, language: Language = Language.en) -> EligibilityResult:
    relevance, relevance_reasons = evaluate_relevance(scheme, profile, language)
    if scheme.status != SchemeStatus.verified or scheme.unresolved_conditions or scheme.eligibility is None:
        missing = sorted(set(scheme.required_profile_fields)) if scheme.eligibility is None else []
        return EligibilityResult(
            scheme_id=scheme.id,
            scheme_name=scheme.name.resolve(language),
            scheme_status=scheme.status,
            relevance=relevance,
            relevance_reasons=relevance_reasons,
            decision=Decision.insufficient_information,
            passed=[],
            failed=[],
            unknown=[],
            missing_fields=missing,
            benefits=[item.resolve(language) for item in scheme.benefits],
            required_documents=[item.resolve(language) for item in scheme.required_documents],
            application_url=scheme.application_url,
            sources=scheme.sources,
            disclaimer=scheme.disclaimer.resolve(language),
        )

    evaluation = evaluate_rule(scheme.eligibility, profile, language)
    decision = {
        TruthValue.true: Decision.potentially_eligible,
        TruthValue.false: Decision.likely_ineligible,
        TruthValue.unknown: Decision.insufficient_information,
    }[evaluation.value]
    return EligibilityResult(
        scheme_id=scheme.id,
        scheme_name=scheme.name.resolve(language),
        scheme_status=scheme.status,
        relevance=relevance,
        relevance_reasons=relevance_reasons,
        decision=decision,
        passed=[condition for condition in evaluation.conditions if condition.outcome == "pass"],
        failed=[condition for condition in evaluation.conditions if condition.outcome == "fail"],
        unknown=[condition for condition in evaluation.conditions if condition.outcome == "unknown"],
        missing_fields=sorted(evaluation.missing_fields),
        benefits=[item.resolve(language) for item in scheme.benefits],
        required_documents=[item.resolve(language) for item in scheme.required_documents],
        application_url=scheme.application_url,
        sources=scheme.sources,
        disclaimer=scheme.disclaimer.resolve(language),
    )

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class Language(str, Enum):
    en = "en"
    hi = "hi"


class SchemeStatus(str, Enum):
    verified = "verified"
    needs_review = "needs_review"
    draft = "draft"
    retired = "retired"


class Decision(str, Enum):
    potentially_eligible = "potentially_eligible"
    likely_ineligible = "likely_ineligible"
    insufficient_information = "insufficient_information"


class Relevance(str, Enum):
    relevant_unverified = "relevant_unverified"
    probably_not_relevant = "probably_not_relevant"
    more_information_required = "more_information_required"


class LocalizedText(BaseModel):
    en: str
    hi: str | None = None
    quote: str | None = None  # exact line on the official page (automatically collected records)
    url: str | None = None

    def resolve(self, language: Language = Language.en) -> str:
        return self.hi if language == Language.hi and self.hi else self.en


class SourceReference(BaseModel):
    source_id: str
    title: str
    url: str
    authority: str
    retrieved_at: str
    locator: str | None = None
    evidence: str
    verification_status: Literal["verified", "needs_review"]


class Rule(BaseModel):
    all: list[Rule] | None = None
    any: list[Rule] | None = None
    not_: Rule | None = Field(default=None, alias="not")
    field: str | None = None
    operator: Literal["eq", "neq", "in", "not_in", "gte", "lte", "gt", "lt", "truthy", "falsy"] | None = None
    value: Any = None
    source_ids: list[str] = Field(default_factory=list)
    description: LocalizedText | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def exactly_one_rule_type(self) -> Rule:
        kinds = [self.all is not None, self.any is not None, self.not_ is not None, self.field is not None]
        if sum(kinds) != 1:
            raise ValueError("A rule must define exactly one of all, any, not, or field")
        if self.field and not self.operator:
            raise ValueError("Leaf rules require an operator")
        return self


class Scheme(BaseModel):
    id: str
    version: str
    status: SchemeStatus
    name: LocalizedText
    summary: LocalizedText
    category: Literal["health", "agriculture", "social"]
    department: str
    geography: dict[str, str]
    valid_from: str | None = None
    valid_to: str | None = None
    benefits: list[LocalizedText]
    required_documents: list[LocalizedText]
    application_url: str
    required_profile_fields: list[str]
    unresolved_conditions: list[LocalizedText] = Field(default_factory=list)
    relevance: Rule | None = None
    eligibility: Rule | None = None
    sources: list[SourceReference]
    disclaimer: LocalizedText
    # extra details; "official_page" marks records collected automatically and not yet checked by a person
    confidence: Literal["official_page"] | None = None
    stated_conditions: list[LocalizedText] = Field(default_factory=list)
    how_to_apply: list[LocalizedText] = Field(default_factory=list)
    where_to_apply: list[LocalizedText] = Field(default_factory=list)
    contacts: list[LocalizedText] = Field(default_factory=list)
    fee: list[LocalizedText] = Field(default_factory=list)
    time_taken: list[LocalizedText] = Field(default_factory=list)
    problem_help: list[LocalizedText] = Field(default_factory=list)
    status_url: str | None = None  # where to check an application; written by hand from an official page
    kind: Literal["scheme", "service"] = "scheme"  # a service is a certificate, ID or complaint route

    @property
    def label(self) -> str:
        """checked | official_page | incomplete: says where the information came from."""
        if self.status == SchemeStatus.verified:
            return "checked"
        if self.kind == "service":
            complete = bool(self.how_to_apply and self.required_documents)
        else:
            complete = bool(self.benefits and self.required_documents)
        if self.confidence == "official_page" and complete:
            return "official_page"
        return "incomplete"


class ApplicantProfile(BaseModel):
    resident_state: str | None = None
    district: str | None = None
    age: int | None = Field(default=None, ge=0, le=125)
    gender: str | None = None
    annual_household_income: float | None = Field(default=None, ge=0)
    occupation: str | None = None
    is_farmer: bool | None = None
    owns_or_leases_agricultural_land: bool | None = None
    has_irrigation_source: bool | None = None
    is_pregnant: bool | None = None
    has_disability: bool | None = None
    is_widowed: bool | None = None
    social_category: str | None = None
    owns_cultivable_land: bool | None = None
    has_pmkisan_exclusion: bool | None = None
    pmfby_farmer_type: str | None = None
    crop_is_notified: bool | None = None
    area_is_notified: bool | None = None
    applying_before_deadline: bool | None = None
    is_notified_tb_patient: bool | None = None
    is_on_tb_treatment: bool | None = None
    is_lactating: bool | None = None
    socially_economically_disadvantaged: bool | None = None
    regular_government_or_psu_employee: bool | None = None
    receives_similar_maternity_benefit: bool | None = None
    living_child_number: int | None = Field(default=None, ge=1)
    second_child_is_girl: bool | None = None
    household_has_lpg_connection: bool | None = None
    is_poor_household: bool | None = None
    has_participating_bank_account: bool | None = None
    is_street_vendor: bool | None = None
    has_vendor_certificate_or_lor: bool | None = None
    agricultural_land_hectares: float | None = Field(default=None, ge=0)
    irrigated_land_hectares: float | None = Field(default=None, ge=0)
    farm_pond_capacity_m3: float | None = Field(default=None, ge=0)
    fencing_group_farmers: int | None = Field(default=None, ge=1)
    fencing_group_land_hectares: float | None = Field(default=None, ge=0)
    diggi_capacity_litres: float | None = Field(default=None, ge=0)
    uses_required_micro_irrigation: bool | None = None
    micro_irrigation_component: str | None = None
    is_in_canal_command_area: bool | None = None
    machinery_is_tractor_driven: bool | None = None
    tractor_registered_to_applicant: bool | None = None
    received_same_machinery_subsidy_within_3_years: bool | None = None
    received_sprinkler_subsidy_within_7_years: bool | None = None
    has_agricultural_electricity_connection: bool | None = None
    solar_pump_requested_hp: float | None = Field(default=None, ge=0)

    model_config = {"extra": "forbid"}

    @field_validator("resident_state", mode="before")
    @classmethod
    def _canonical_state(cls, value):
        # Rules compare the state exactly ("Rajasthan"); an AI may return "rajasthan" or " RAJASTHAN ".
        return value.strip().title() if isinstance(value, str) and value.strip() else value


class ConditionResult(BaseModel):
    description: str
    outcome: Literal["pass", "fail", "unknown"]
    source_ids: list[str]


class EligibilityResult(BaseModel):
    scheme_id: str
    scheme_name: str
    scheme_status: SchemeStatus
    relevance: Relevance
    relevance_reasons: list[ConditionResult]
    decision: Decision
    passed: list[ConditionResult]
    failed: list[ConditionResult]
    unknown: list[ConditionResult]
    missing_fields: list[str]
    benefits: list[str]
    required_documents: list[str]
    application_url: str
    sources: list[SourceReference]
    disclaimer: str


class ScreenRequest(BaseModel):
    profile: ApplicantProfile
    categories: list[Literal["health", "agriculture", "social"]] | None = None
    language: Language = Language.en


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=6)
    profile: ApplicantProfile = Field(default_factory=ApplicantProfile)
    language: Language = Language.en


class ProfileExtraction(BaseModel):
    updates: dict[str, Any] = Field(default_factory=dict)
    cleared_fields: list[str] = Field(default_factory=list)

    model_config = {"extra": "forbid"}


class ChatCitation(BaseModel):
    source_id: str
    title: str
    url: str
    authority: str
    retrieved_at: str
    verification_status: Literal["verified", "needs_review"]


class ChatResponse(BaseModel):
    answer: str
    citations: list[ChatCitation]
    scheme_ids: list[str]
    profile: ApplicantProfile = Field(default_factory=ApplicantProfile)
    changed_fields: list[str] = Field(default_factory=list)
    screening_results: list[EligibilityResult] = Field(default_factory=list)
    follow_up_fields: list[str] = Field(default_factory=list)

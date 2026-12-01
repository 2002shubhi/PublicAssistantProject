from fastapi.testclient import TestClient

from app.main import app
from app.models import ApplicantProfile, Relevance
from app.repository import get_scheme, load_schemes
from app.services import evaluate_scheme

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_all_scheme_files_validate():
    schemes = load_schemes()
    assert len(schemes) >= 19


def test_screen_returns_three_state_results():
    response = client.post(
        "/api/screen",
        json={"profile": {"resident_state": "Rajasthan", "is_farmer": True, "owns_or_leases_agricultural_land": True}},
    )
    assert response.status_code == 200
    assert {item["decision"] for item in response.json()} <= {
        "potentially_eligible",
        "likely_ineligible",
        "insufficient_information",
    }


def test_unknown_scheme_is_404():
    assert client.get("/api/schemes/missing").status_code == 404


def test_disability_scheme_is_relevant_when_disability_reported():
    scheme = get_scheme("rajasthan-disability-support")
    result = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", has_disability=True))
    assert result.relevance == Relevance.relevant_unverified
    assert result.decision.value == "insufficient_information"


def test_pregnancy_scheme_is_probably_not_relevant_when_not_pregnant():
    scheme = get_scheme("janani-shishu-suraksha")
    result = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_pregnant=False))
    assert result.relevance == Relevance.probably_not_relevant
    assert result.decision.value == "insufficient_information"


def test_general_health_scheme_requires_more_relevance_information():
    scheme = get_scheme("maa-health-insurance")
    result = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan"))
    assert result.relevance == Relevance.more_information_required


def test_relevance_is_unknown_when_profile_field_is_missing():
    scheme = get_scheme("rajasthan-widow-support")
    result = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan"))
    assert result.relevance == Relevance.more_information_required


def test_verified_pm_kisan_profile_is_potentially_eligible():
    scheme = get_scheme("pm-kisan")
    result = evaluate_scheme(
        scheme,
        ApplicantProfile(
            resident_state="Rajasthan",
            owns_cultivable_land=True,
            has_pmkisan_exclusion=False,
        ),
    )
    assert result.relevance == Relevance.relevant_unverified
    assert result.decision.value == "potentially_eligible"


def test_pm_kisan_exclusion_produces_likely_ineligible():
    scheme = get_scheme("pm-kisan")
    result = evaluate_scheme(
        scheme,
        ApplicantProfile(
            resident_state="Rajasthan",
            owns_cultivable_land=True,
            has_pmkisan_exclusion=True,
        ),
    )
    assert result.decision.value == "likely_ineligible"


def test_verified_nikshay_profile_is_potentially_eligible():
    scheme = get_scheme("nikshay-poshan")
    result = evaluate_scheme(
        scheme,
        ApplicantProfile(is_notified_tb_patient=True, is_on_tb_treatment=True),
    )
    assert result.decision.value == "potentially_eligible"


def test_pmfby_requires_current_season_context():
    scheme = get_scheme("pmfby-rajasthan-2026")
    result = evaluate_scheme(
        scheme,
        ApplicantProfile(resident_state="Rajasthan", pmfby_farmer_type="non_loanee"),
    )
    assert result.decision.value == "insufficient_information"
    assert set(result.missing_fields) == {"crop_is_notified", "area_is_notified", "applying_before_deadline"}


def test_verified_sources_have_locators_and_evidence():
    verified = [scheme for scheme in load_schemes() if scheme.status.value == "verified"]
    assert len(verified) >= 3
    for scheme in verified:
        assert not scheme.unresolved_conditions
        assert all(source.verification_status == "verified" for source in scheme.sources)
        assert all(source.locator and source.evidence for source in scheme.sources)


def test_social_scheme_catalog_contains_requested_schemes():
    response = client.get("/api/schemes", params={"category": "social"})
    assert response.status_code == 200
    assert {scheme["id"] for scheme in response.json()} == {"pmuy", "pmsby", "pmjjby", "pm-svanidhi"}


def test_social_screen_filter_excludes_other_categories():
    response = client.post(
        "/api/screen",
        json={"profile": {"age": 30}, "categories": ["social"]},
    )
    assert response.status_code == 200
    assert {result["scheme_id"] for result in response.json()} == {"pmuy", "pmsby", "pmjjby", "pm-svanidhi"}


def test_pmuy_qualifying_profile_is_potentially_eligible():
    result = evaluate_scheme(
        get_scheme("pmuy"),
        ApplicantProfile(
            age=30,
            gender="female",
            household_has_lpg_connection=False,
            is_poor_household=True,
        ),
    )
    assert result.decision.value == "potentially_eligible"


def test_pmuy_existing_lpg_connection_is_likely_ineligible():
    result = evaluate_scheme(
        get_scheme("pmuy"),
        ApplicantProfile(
            age=30,
            gender="female",
            household_has_lpg_connection=True,
            is_poor_household=True,
        ),
    )
    assert result.decision.value == "likely_ineligible"


def test_pmsby_age_boundary_and_bank_account():
    eligible = evaluate_scheme(
        get_scheme("pmsby"), ApplicantProfile(age=70, has_participating_bank_account=True)
    )
    too_old = evaluate_scheme(
        get_scheme("pmsby"), ApplicantProfile(age=71, has_participating_bank_account=True)
    )
    assert eligible.decision.value == "potentially_eligible"
    assert too_old.decision.value == "likely_ineligible"


def test_pmjjby_age_boundary_and_bank_account():
    eligible = evaluate_scheme(
        get_scheme("pmjjby"), ApplicantProfile(age=50, has_participating_bank_account=True)
    )
    too_old = evaluate_scheme(
        get_scheme("pmjjby"), ApplicantProfile(age=51, has_participating_bank_account=True)
    )
    assert eligible.decision.value == "potentially_eligible"
    assert too_old.decision.value == "likely_ineligible"


def test_pm_svanidhi_vendor_profile_is_potentially_eligible():
    result = evaluate_scheme(
        get_scheme("pm-svanidhi"),
        ApplicantProfile(age=18, is_street_vendor=True, has_vendor_certificate_or_lor=True),
    )
    assert result.decision.value == "potentially_eligible"


def test_pm_svanidhi_missing_vendor_document_is_unknown():
    result = evaluate_scheme(
        get_scheme("pm-svanidhi"), ApplicantProfile(age=25, is_street_vendor=True)
    )
    assert result.decision.value == "insufficient_information"
    assert result.missing_fields == ["has_vendor_certificate_or_lor"]


def test_chat_request_validation():
    assert client.post("/api/chat", json={"question": "x"}).status_code == 422
    history = [{"role": "user", "content": "question"}] * 7
    assert client.post("/api/chat", json={"question": "Tell me about PMUY", "history": history}).status_code == 422


def test_chat_rejects_extra_profile_fields():
    response = client.post(
        "/api/chat",
        json={"question": "What applies?", "profile": {"aadhaar": "do-not-store"}},
    )
    assert response.status_code == 422


def test_chat_returns_503_when_provider_is_unconfigured(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    response = client.post("/api/chat", json={"question": "What benefits does PMUY provide?"})
    assert response.status_code == 503
    assert response.json()["detail"] == "Scheme chat is temporarily unavailable"


VERIFIED_AGRICULTURE_IDS = {
    "farm-pond-subsidy",
    "irrigation-pipeline-subsidy",
    "agricultural-fencing-subsidy",
    "diggi-water-storage-subsidy",
    "micro-irrigation-assistance",
    "agricultural-machinery-assistance",
    "pm-kusum-rajasthan",
}


def test_seven_agriculture_records_are_source_verified():
    schemes = [get_scheme(scheme_id) for scheme_id in VERIFIED_AGRICULTURE_IDS]
    assert all(scheme.status.value == "verified" for scheme in schemes)
    assert all(not scheme.unresolved_conditions for scheme in schemes)
    assert all(source.locator and source.evidence for scheme in schemes for source in scheme.sources)
    assert all(source.verification_status == "verified" for scheme in schemes for source in scheme.sources)


def test_farm_pond_thresholds():
    scheme = get_scheme("farm-pond-subsidy")
    eligible = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_farmer=True, owns_or_leases_agricultural_land=True, agricultural_land_hectares=0.3, farm_pond_capacity_m3=400))
    below = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_farmer=True, owns_or_leases_agricultural_land=True, agricultural_land_hectares=0.29, farm_pond_capacity_m3=400))
    assert eligible.decision.value == "potentially_eligible"
    assert below.decision.value == "likely_ineligible"


def test_pipeline_and_fencing_verified_rules():
    pipeline = evaluate_scheme(get_scheme("irrigation-pipeline-subsidy"), ApplicantProfile(resident_state="Rajasthan", is_farmer=True, owns_or_leases_agricultural_land=True, has_irrigation_source=True))
    fencing = evaluate_scheme(get_scheme("agricultural-fencing-subsidy"), ApplicantProfile(resident_state="Rajasthan", is_farmer=True, owns_or_leases_agricultural_land=True, fencing_group_farmers=3, fencing_group_land_hectares=5))
    assert pipeline.decision.value == "potentially_eligible"
    assert fencing.decision.value == "potentially_eligible"


def test_diggi_thresholds_and_missing_micro_irrigation():
    scheme = get_scheme("diggi-water-storage-subsidy")
    incomplete = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_farmer=True, is_in_canal_command_area=True, irrigated_land_hectares=0.5, diggi_capacity_litres=400000))
    eligible = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_farmer=True, is_in_canal_command_area=True, irrigated_land_hectares=0.5, diggi_capacity_litres=400000, uses_required_micro_irrigation=True))
    assert incomplete.decision.value == "insufficient_information"
    assert incomplete.missing_fields == ["uses_required_micro_irrigation"]
    assert eligible.decision.value == "potentially_eligible"


def test_micro_irrigation_component_rules():
    drip = evaluate_scheme(get_scheme("micro-irrigation-assistance"), ApplicantProfile(resident_state="Rajasthan", is_farmer=True, micro_irrigation_component="drip", irrigated_land_hectares=0.2))
    sprinkler_repeat = evaluate_scheme(get_scheme("micro-irrigation-assistance"), ApplicantProfile(resident_state="Rajasthan", is_farmer=True, micro_irrigation_component="sprinkler", owns_or_leases_agricultural_land=True, received_sprinkler_subsidy_within_7_years=True))
    assert drip.decision.value == "potentially_eligible"
    assert sprinkler_repeat.decision.value == "likely_ineligible"


def test_machinery_repeat_and_tractor_rules():
    scheme = get_scheme("agricultural-machinery-assistance")
    eligible = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_farmer=True, owns_or_leases_agricultural_land=True, received_same_machinery_subsidy_within_3_years=False, machinery_is_tractor_driven=True, tractor_registered_to_applicant=True))
    repeat = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_farmer=True, owns_or_leases_agricultural_land=True, received_same_machinery_subsidy_within_3_years=True, machinery_is_tractor_driven=False))
    assert eligible.decision.value == "potentially_eligible"
    assert repeat.decision.value == "likely_ineligible"


def test_pm_kusum_hp_land_mapping():
    scheme = get_scheme("pm-kusum-rajasthan")
    eligible = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_farmer=True, has_agricultural_electricity_connection=False, uses_required_micro_irrigation=True, solar_pump_requested_hp=5, agricultural_land_hectares=0.75))
    below = evaluate_scheme(scheme, ApplicantProfile(resident_state="Rajasthan", is_farmer=True, has_agricultural_electricity_connection=False, uses_required_micro_irrigation=True, solar_pump_requested_hp=5, agricultural_land_hectares=0.74))
    assert eligible.decision.value == "potentially_eligible"
    assert below.decision.value == "likely_ineligible"

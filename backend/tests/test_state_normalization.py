from app.models import ApplicantProfile


def test_state_is_canonicalised():
    assert ApplicantProfile(resident_state="rajasthan").resident_state == "Rajasthan"
    assert ApplicantProfile(resident_state="  RAJASTHAN ").resident_state == "Rajasthan"
    assert ApplicantProfile(resident_state="Other").resident_state == "Other"
    assert ApplicantProfile().resident_state is None

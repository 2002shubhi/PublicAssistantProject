from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.chat_service import ChatUnavailableError, answer_catalog_question  # noqa: E402
from app.models import ApplicantProfile, ChatMessage, Language, Relevance  # noqa: E402
from app.repository import load_schemes  # noqa: E402
from app.services import evaluate_scheme
from app.speech_service import SpeechUnavailableError, synthesize_text, transcribe_audio  # noqa: E402

UI = {
    Language.en: {"language": "Language", "title": "Find schemes worth checking", "guided": "Guided screening", "chat": "Ask what may apply to you", "clear": "Clear chat and profile", "audio": "Speak your question", "transcript": "Review transcript before sending"},
    Language.hi: {"language": "भाषा", "title": "उपयोगी योजनाएँ खोजें", "guided": "मार्गदर्शित प्रारंभिक जाँच", "chat": "पूछें कि आपके लिए क्या लागू हो सकता है", "clear": "चैट और प्रोफ़ाइल साफ़ करें", "audio": "अपना प्रश्न बोलें", "transcript": "भेजने से पहले लिखित प्रश्न जाँचें"},
}

RELEVANCE_LABELS = {
    Relevance.relevant_unverified: "Relevant to your profile",
    Relevance.probably_not_relevant: "Likely not a match under verified rules",
    Relevance.more_information_required: "More information needed",
}
RELEVANCE_ICONS = {
    Relevance.relevant_unverified: "🔎",
    Relevance.probably_not_relevant: "➖",
    Relevance.more_information_required: "❓",
}


def optional_bool(label: str, key: str) -> bool | None:
    answer = st.selectbox(label, ["Unknown / skip", "Yes", "No"], key=key)
    return {"Yes": True, "No": False}.get(answer)


def build_profile(category: str) -> ApplicantProfile:
    values: dict[str, object] = {"resident_state": st.selectbox("State", ["Rajasthan", "Other"])}
    if category in {"All", "Agriculture"}:
        values["is_farmer"] = optional_bool("Are you a farmer?", "is_farmer")
        values["owns_or_leases_agricultural_land"] = optional_bool(
            "Do you own or lease agricultural land?", "land"
        )
        values["owns_cultivable_land"] = optional_bool(
            "Does your family own cultivable land recorded in land records?", "cultivable_land"
        )
        values["has_pmkisan_exclusion"] = optional_bool(
            "Does anyone in the farmer family fall under a PM-KISAN exclusion category?", "pmkisan_exclusion"
        )
        values["has_irrigation_source"] = optional_bool("Do you have an irrigation source?", "irrigation")
        for field, label in [
            ("agricultural_land_hectares", "Agricultural land owned, in hectares"),
            ("irrigated_land_hectares", "Irrigated agricultural land, in hectares"),
            ("farm_pond_capacity_m3", "Proposed farm pond capacity, in cubic metres"),
            ("fencing_group_farmers", "Farmers in the fencing group"),
            ("fencing_group_land_hectares", "Land covered by the fencing group, in hectares"),
            ("diggi_capacity_litres", "Proposed diggi capacity, in litres"),
        ]:
            value = st.number_input(label, min_value=0.0, value=None, key=field)
            if value is not None:
                values[field] = int(value) if field == "fencing_group_farmers" else value
        values["is_in_canal_command_area"] = optional_bool("Is the proposed diggi in a canal command area?", "canal_area")
        values["uses_required_micro_irrigation"] = optional_bool("Will you use the required drip or sprinkler water-saving system?", "required_micro_irrigation")
        component = st.selectbox("Micro-irrigation component", ["Unknown / skip", "Drip", "Sprinkler"])
        if component != "Unknown / skip":
            values["micro_irrigation_component"] = component.lower()
        values["received_sprinkler_subsidy_within_7_years"] = optional_bool("Have you received sprinkler assistance in the last seven years?", "sprinkler_prior")
        values["machinery_is_tractor_driven"] = optional_bool("Is the requested machinery tractor-driven?", "tractor_driven")
        values["tractor_registered_to_applicant"] = optional_bool("Is that tractor registered to you?", "tractor_registered")
        values["received_same_machinery_subsidy_within_3_years"] = optional_bool("Have you received subsidy for the same machinery type in the last three years?", "machinery_prior")
        values["has_agricultural_electricity_connection"] = optional_bool("Do you have an agricultural electricity connection?", "agri_electricity")
        pump_hp = st.selectbox("Requested solar-pump horsepower", ["Unknown / skip", "3", "5", "7.5", "10"])
        if pump_hp != "Unknown / skip":
            values["solar_pump_requested_hp"] = float(pump_hp)
        values["pmfby_farmer_type"] = st.selectbox(
            "PMFBY farmer type, if relevant",
            ["Unknown / skip", "Loanee", "Non-loanee", "Eligible sharecropper"],
        )
        if values["pmfby_farmer_type"] == "Unknown / skip":
            values["pmfby_farmer_type"] = None
        else:
            values["pmfby_farmer_type"] = str(values["pmfby_farmer_type"]).lower().replace("-", "_").replace(" ", "_")
        values["crop_is_notified"] = optional_bool("Is the crop notified for the current PMFBY season?", "notified_crop")
        values["area_is_notified"] = optional_bool("Is the farm in a notified PMFBY area?", "notified_area")
        values["applying_before_deadline"] = optional_bool("Are you applying before the current enrollment deadline?", "deadline")
    if category in {"All", "Health"}:
        values["is_pregnant"] = optional_bool("Are you currently pregnant?", "pregnant")
        values["is_lactating"] = optional_bool("Are you currently lactating?", "lactating")
        values["has_disability"] = optional_bool("Do you have a disability?", "disability")
        values["is_widowed"] = optional_bool("Are you widowed?", "widowed")
        values["is_notified_tb_patient"] = optional_bool("Are you a notified TB patient registered in Nikshay?", "tb_notified")
        values["is_on_tb_treatment"] = optional_bool("Are you currently on anti-TB treatment?", "tb_treatment")
        gender = st.selectbox("Gender, if relevant", ["Unknown / skip", "Female", "Male", "Other"])
        if gender != "Unknown / skip":
            values["gender"] = gender.lower()
    if category in {"All", "Social"}:
        age = st.number_input("Age, if relevant", min_value=0, max_value=125, value=None, step=1)
        if age is not None:
            values["age"] = age
        if "gender" not in values:
            gender = st.selectbox("Gender, if relevant", ["Unknown / skip", "Female", "Male", "Other"], key="social_gender")
            if gender != "Unknown / skip":
                values["gender"] = gender.lower()
        values["household_has_lpg_connection"] = optional_bool(
            "Does your household already have an LPG connection from an Oil Marketing Company?", "household_lpg"
        )
        values["is_poor_household"] = optional_bool(
            "Can you submit the prescribed declaration that your household is poor/deprived?", "poor_household"
        )
        values["has_participating_bank_account"] = optional_bool(
            "Do you have an individual account at a participating bank or post office?", "participating_account"
        )
        values["is_street_vendor"] = optional_bool("Are you a street vendor or hawker?", "street_vendor")
        values["has_vendor_certificate_or_lor"] = optional_bool(
            "Do you have a Certificate of Vending, vendor ID, or approved Letter of Recommendation?", "vendor_document"
        )
    return ApplicantProfile(**values)


def show_scheme(scheme) -> None:
    with st.container(border=True):
        left, right = st.columns([4, 1])
        left.subheader(scheme.name.resolve(language))
        right.caption(scheme.status.value.replace("_", " ").upper())
        st.write(scheme.summary.resolve(language))
        st.caption(f"{scheme.category.title()} · {scheme.department} · Version {scheme.version}")
        if scheme.unresolved_conditions:
            with st.expander("Why this scheme still needs review"):
                for condition in scheme.unresolved_conditions:
                    st.markdown(f"- {condition.en}")
        for source in scheme.sources:
            st.link_button(f"Official source: {source.title}", source.url)


def show_result(result) -> None:
    with st.container(border=True):
        st.subheader(f"{RELEVANCE_ICONS[result.relevance]} {result.scheme_name}")
        if result.decision.value == "potentially_eligible":
            evidence_label = "Possible match under verified rules"
        elif result.decision.value == "likely_ineligible":
            evidence_label = "Likely not a match under verified rules"
        elif result.scheme_status.value == "needs_review" and result.relevance == Relevance.relevant_unverified:
            evidence_label = "Relevant to your profile, rules awaiting verification"
        else:
            evidence_label = "More information needed"
        st.markdown(f"**{evidence_label}**")
        if result.relevance_reasons:
            with st.expander("Why this relevance label was selected"):
                for condition in result.relevance_reasons:
                    icon = {"pass": "✅", "fail": "➖", "unknown": "❓"}[condition.outcome]
                    st.markdown(f"{icon} {condition.description}")
        if result.missing_fields:
            st.write("Formal eligibility information still needed: " + ", ".join(field.replace("_", " ") for field in result.missing_fields))
        if result.benefits:
            st.write("Possible benefit: " + "; ".join(result.benefits))
        if result.required_documents:
            with st.expander("Documents mentioned in the current record"):
                for document in result.required_documents:
                    st.markdown(f"- {document}")
        if result.passed or result.failed or result.unknown:
            with st.expander("Rule evaluation"):
                for condition in result.passed:
                    st.markdown(f"✅ {condition.description}")
                for condition in result.failed:
                    st.markdown(f"❌ {condition.description}")
                for condition in result.unknown:
                    st.markdown(f"❓ {condition.description}")
        st.write(result.disclaimer)
        st.link_button("Check official application information", result.application_url)
        with st.expander("Evidence sources"):
            for source in result.sources:
                st.markdown(f"- [{source.title}]({source.url}) — {source.authority}; reviewed {source.retrieved_at}")


st.set_page_config(page_title="Rajasthan Assistant Nerd", page_icon="🧭", layout="wide")
language_label = st.sidebar.selectbox("Language / भाषा", ["English", "हिंदी"]); language = Language.hi if language_label == "हिंदी" else Language.en; ui = UI[language]
st.title("Rajasthan Assistant Nerd")
st.subheader("Find health, agriculture, and social schemes worth checking")
st.info(
    "This is a research prototype, not an official eligibility decision. Use synthetic information only. "
    "Never enter Aadhaar, Jan Aadhaar, or upload personal documents."
)

schemes = load_schemes()
category = st.radio("Scheme area", ["All", "Health", "Agriculture", "Social"], horizontal=True)
category_value = None if category == "All" else category.lower()
visible_schemes = [scheme for scheme in schemes if category_value is None or scheme.category == category_value]

screening, catalog = st.tabs(["Guided screening", f"Scheme catalog ({len(visible_schemes)})"])
with screening:
    st.write("Answer only the questions you are comfortable using in this synthetic demonstration.")
    with st.form("screening"):
        profile = build_profile(category)
        submitted = st.form_submit_button("Check possible schemes", type="primary")
    if submitted:
        results = [evaluate_scheme(scheme, profile, language) for scheme in visible_schemes]
        grouped = {
            relevance: [result for result in results if result.relevance == relevance]
            for relevance in Relevance
        }
        for relevance in [
            Relevance.relevant_unverified,
            Relevance.more_information_required,
            Relevance.probably_not_relevant,
        ]:
            st.header(
                f"{RELEVANCE_ICONS[relevance]} {RELEVANCE_LABELS[relevance]} "
                f"({len(grouped[relevance])})"
            )
            if not grouped[relevance]:
                st.caption("No schemes in this group.")
            for result in grouped[relevance]:
                show_result(result)

with catalog:
    st.write(
        "The initial catalog is intentionally conservative: a record stays under review until every decisive rule "
        "has page-level official evidence."
    )
    for scheme in visible_schemes:
        show_scheme(scheme)

st.divider()
st.header(ui["chat"])
st.caption("Share only non-sensitive facts. Matches come from the same deterministic rules as Guided Screening.")
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []
if "chat_profile" not in st.session_state:
    st.session_state.chat_profile = {}
if "chat_results" not in st.session_state:
    st.session_state.chat_results = []
if st.button(ui["clear"], disabled=not st.session_state.chat_messages and not st.session_state.chat_profile):
    st.session_state.chat_messages = []
    st.session_state.chat_profile = {}
    st.session_state.chat_results = []
if st.session_state.chat_profile:
    st.write("**What I understood**")
    for field, value in list(st.session_state.chat_profile.items()):
        left, right = st.columns([5, 1])
        left.write(f"{field.replace('_', ' ')}: {value}")
        if right.button("Remove", key=f"remove_chat_{field}"):
            st.session_state.chat_profile.pop(field)
            st.rerun()
if st.session_state.chat_results:
    with st.expander("Current deterministic screening", expanded=True):
        for result in st.session_state.chat_results[:4]:
            st.markdown(f"**{result['scheme_name']}** — {result['decision'].replace('_', ' ')}")
            if result["missing_fields"]:
                st.caption("Still needed: " + ", ".join(field.replace("_", " ") for field in result["missing_fields"]))
for message in st.session_state.chat_messages:
    with st.chat_message(message["role"]):
        st.write(message["content"])
        for citation in message.get("citations", []):
            st.markdown(f"- [{citation['title']}]({citation['url']}) — {citation['authority']}; reviewed {citation['retrieved_at']}")
audio_value = st.audio_input(ui["audio"])
if audio_value is not None and st.button(ui["transcript"]):
    try:
        st.session_state.voice_transcript = transcribe_audio(audio_value.getvalue(), audio_value.type, language)
    except SpeechUnavailableError:
        st.error("Speech service is temporarily unavailable." if language == Language.en else "वाक् सेवा अस्थायी रूप से उपलब्ध नहीं है।")
if st.session_state.get("voice_transcript"):
    st.session_state.voice_transcript = st.text_area(ui["transcript"], st.session_state.voice_transcript)
question = st.chat_input("For example: I live in Rajasthan and I am a farmer. What may apply?" if language == Language.en else "उदाहरण: मैं राजस्थान का किसान हूँ। मेरे लिए कौन-सी योजना लागू हो सकती है?")
if not question and st.session_state.get("voice_transcript") and st.button("Send transcript" if language == Language.en else "लिखित प्रश्न भेजें"):
    question = st.session_state.pop("voice_transcript")
if question:
    history = [ChatMessage(role=item["role"], content=item["content"]) for item in st.session_state.chat_messages[-6:]]
    st.session_state.chat_messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        try:
            response = answer_catalog_question(
                question,
                history,
                profile=ApplicantProfile(**st.session_state.chat_profile),
                language=language,
            )
            st.write(response.answer)
            if st.button("Listen" if language == Language.en else "सुनें", key=f"listen_{len(st.session_state.chat_messages)}"):
                try:
                    st.audio(synthesize_text(response.answer, language), format="audio/wav")
                except SpeechUnavailableError:
                    st.error("Speech service is temporarily unavailable." if language == Language.en else "वाक् सेवा अस्थायी रूप से उपलब्ध नहीं है।")
            citations = [citation.model_dump() for citation in response.citations]
            for citation in citations:
                st.markdown(f"- [{citation['title']}]({citation['url']}) — {citation['authority']}; reviewed {citation['retrieved_at']}")
            st.session_state.chat_profile = response.profile.model_dump(exclude_none=True)
            st.session_state.chat_results = [result.model_dump(mode="json") for result in response.screening_results]
            st.session_state.chat_messages.append({"role": "assistant", "content": response.answer, "citations": citations})
        except ChatUnavailableError:
            message = "Scheme chat is temporarily unavailable. Please try again later."
            st.error(message)
            st.session_state.chat_messages.append({"role": "assistant", "content": message})
st.caption("Do not share Aadhaar, account numbers, or other sensitive identifiers. The responsible authority makes every final eligibility decision.")

st.divider()
st.caption("No profile data is stored. The responsible government department makes every final eligibility decision.")

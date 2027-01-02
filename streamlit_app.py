from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.chat_service import ChatUnavailableError, answer_catalog_question  # noqa: E402
from app.models import ApplicantProfile, ChatMessage, Language, Relevance  # noqa: E402
from app.repository import load_schemes  # noqa: E402
from app.scheme_labels import DETAIL_SECTIONS, LABELS, screenable  # noqa: E402
from app.services import evaluate_scheme
from app import answer_cache  # noqa: E402
from app.freshness import freshness_warning, load_health  # noqa: E402
from app.offline_answer import answer_offline, llm_configured  # noqa: E402
from app.page_search import answer_from_pages, load_index  # noqa: E402
from app.privacy import redact  # noqa: E402
from app.usage_limits import DAILY, WEB_DAILY, session_allows, web_session_allows  # noqa: E402
from app.web_tier import WebAnswer, search_official_web  # noqa: E402
from ui_hindi import HI  # noqa: E402
from app.speech_service import SpeechUnavailableError, synthesize_text, transcribe_audio  # noqa: E402
from voice_widget import render_voice_bar  # noqa: E402

UI = {
    Language.en: {
        "language": "Language", "title": "Find health, agriculture, and social schemes worth checking",
        "hero": "Ask in Hindi or English, by voice or typing. Or answer a few questions to see which schemes may apply to you.",
        "ask_tab": "Ask", "welcome": "Namaste! Ask me about Rajasthan and central schemes: who can get them, what you receive, and what to carry. Tap a question below, speak, or type your own.",
        "try_asking": "Try asking:", "examples": [
            ("👵 Old age pension", "How do I get the old age pension?"),
            ("🍚 Ration card", "How do I get a ration card?"),
            ("🌾 Money for farmers", "What documents do I need for PM-KISAN?"),
            ("🏥 Free treatment", "How do I get the Ayushman health insurance card?"),
            ("🪪 Jan Aadhaar card", "How do I get a Jan Aadhaar card?"),
            ("👶 Birth certificate", "How do I get a birth certificate?"),
            ("🛵 Driving licence", "How do I get a learner driving licence?"),
            ("📢 Make a complaint", "My pension has stopped. Where do I complain?"),
        ],
        "voice_more": "More voice options (Gemini)", "mic_tip": "Tap the microphone, speak, check the words in the box below, then press Enter.",
        "sum_match": "May apply", "sum_more": "Need more answers", "sum_no": "Likely not",
        "results_hint": "Results are below. Open a card to see what to carry and the official link.",
        "search_schemes": "Search schemes (for example: pension, farm pond, TB)", "details": "Details", "no_results": "No scheme matches your search.",
        "shown": "schemes shown", "empty_hint": "Tip: you have not answered any questions yet, so every scheme says more information is needed. Open the sections above (for example Farming and water), answer what you know, and check again.",
        "notice": "This is an information pilot, not an official government service and not a final eligibility decision. Never enter Aadhaar, Jan Aadhaar, bank details, or upload documents.",
        "area": "Scheme area", "guided": "Check for me", "catalog": "Schemes",
        "guided_help": "Answer only the questions you are comfortable using in this synthetic demonstration. Skipped answers are treated as unknown.",
        "submit": "Check possible schemes", "checking": "Checking schemes...",
        "chat": "Ask what may apply to you", "clear": "Clear chat and profile",
        "chat_help": "Share only non-sensitive facts. Matches come from the same rules as the 'Check for me' tab.",
        "voice": "Voice", "voice_help": "Press the microphone, speak, then check the text that appears in the chat box and press Enter. Works in Chrome or Edge.",
        "audio": "Record with the Gemini speech service (needs a Gemini key)", "transcript": "Review transcript before sending", "get_transcript": "Transcribe recording", "send": "Send transcript",
        "thinking": "Looking through the reviewed catalog...", "no_key": "AI chat is off because no API key is set, so answers come straight from the reviewed catalog. See the README (Voice and keys) to turn it on.",
        "ai_failed": "The AI service did not respond, so this answer comes straight from the reviewed catalog.",
        "invalid": "Some answers are out of range: ", "placeholder": "For example: I live in Rajasthan and I am a farmer. What may apply?",
        "about": "About you", "farm": "Farming and water", "health": "Health", "social": "Social welfare and livelihoods",
        "none_group": "No schemes in this group.", "footer": "Do not share Aadhaar, account numbers, or other sensitive identifiers. The responsible authority makes every final eligibility decision.",
        "stored": "No profile data is stored. The responsible government department makes every final eligibility decision.",
        "web_button": "Search official government websites for more (unreviewed)",
        "redacted": "For your safety, an ID, phone or account number was removed from your message.",
        "collected": "Taken from official pages collected on {d}",
        "changed": "The official page has changed since we last checked this. Confirm the details at the official link.",
        "stale": "This has not been re-checked recently. Confirm the details at the official link.",
        "web_searching": "Searching official government websites...",
        "web_label_official_found": "Unreviewed: found on an official government website. Not checked by our team. Confirm at the link before acting.",
        "web_label_sources_disagree": "Unreviewed: official pages disagree with each other. Confirm in person at the office or e-Mitra counter.",
        "web_label_unconfirmed": "We could not confirm this on an official government website, so we are not giving an answer. Try the official links below or ask at an e-Mitra counter.",
        "web_backed": "{b} of {t} statements are backed by an official page",
        "web_pages": "Official pages used", "web_links": "Official pages you can check",
        "web_limit": "The live search limit has been reached for now.",
        "web_failed": "The live search did not work this time.",
        "web_help": "Official places to ask: rajasthan.gov.in, myscheme.gov.in, your nearest e-Mitra counter.",
        "web_english_note": "This is the English text from the official pages. A Hindi translation could not be checked safely.",
        "web_english_original": "English text checked against the official pages",
        "about_tab": "About", "ask_here": "Ask your question", "tap_picture": "Or tap one",
        "new_question": "Ask a new question", "earlier": "Show earlier questions", "where_from": "Where this is from",
        "call_help": "📞 Call 181: government help line", "safe_line": "🔒 Never say or type your Aadhaar or bank number.", "report": "Report wrong or outdated information",
        "report_missing": "To report a problem, contact the person who shared this site with you.",
        "limit": "The AI chat limit for now has been reached, so this answer comes straight from the reviewed catalog.",
        "about_text": (
            "### About this service\n"
            "This is **not an official government service**. It helps you find Rajasthan and central schemes that may apply to you "
            "and shows what to carry. The responsible department always makes the final decision.\n\n"
            "### What the labels mean\n"
            "- **Rules checked**: the rules were checked against an official source, with the date shown.\n"
            "- **From the official page**: collected automatically, each item linked to its page. Not checked by a person, and the site does not decide whether you qualify.\n"
            "- **Incomplete: confirm first**: only part of the information was found.\n\n"
            "### Your privacy\n"
            "Your answers stay in this browser session and are not saved. Do not enter Aadhaar, Jan Aadhaar, bank details or documents. "
            "If the optional AI chat is on, your typed question is sent to the AI provider to produce an answer.\n\n"
            "### Hindi and accuracy\n"
            "The Hindi text is a draft awaiting review by a native reader. Schemes change often; tell us if something is wrong."
        ),
    },
    Language.hi: {
        "language": "भाषा", "title": "स्वास्थ्य, कृषि और सामाजिक योजनाएँ खोजें",
        "hero": "हिंदी या अंग्रेज़ी में, बोलकर या लिखकर पूछें। या कुछ सवालों के जवाब दें और देखें कि कौन-सी योजनाएँ आपके लिए लागू हो सकती हैं।",
        "ask_tab": "पूछें", "welcome": "नमस्ते! राजस्थान और केंद्र की योजनाओं के बारे में पूछें: किसे मिलती हैं, क्या मिलता है और साथ क्या ले जाना है। नीचे कोई सवाल दबाएँ, बोलें या अपना सवाल लिखें।",
        "try_asking": "ये पूछकर देखें:", "examples": [
            ("👵 बुढ़ापा पेंशन", "वृद्धावस्था पेंशन कैसे मिलेगी?"),
            ("🍚 राशन कार्ड", "राशन कार्ड कैसे बनवाएँ?"),
            ("🌾 किसान को पैसा", "पीएम किसान के लिए कौन से दस्तावेज चाहिए?"),
            ("🏥 मुफ़्त इलाज", "आयुष्मान स्वास्थ्य बीमा कार्ड कैसे बनवाएँ?"),
            ("🪪 जन आधार कार्ड", "जन आधार कार्ड कैसे बनवाएँ?"),
            ("👶 जन्म प्रमाण पत्र", "जन्म प्रमाण पत्र कैसे बनवाएँ?"),
            ("🛵 ड्राइविंग लाइसेंस", "लर्नर ड्राइविंग लाइसेंस कैसे बनवाएँ?"),
            ("📢 शिकायत करें", "मेरी पेंशन बंद हो गई है। शिकायत कहाँ करें?"),
        ],
        "voice_more": "और आवाज़ विकल्प (Gemini)", "mic_tip": "माइक्रोफ़ोन दबाएँ, बोलें, नीचे बॉक्स में शब्द जाँचें, फिर Enter दबाएँ।",
        "sum_match": "लागू हो सकती हैं", "sum_more": "और जानकारी चाहिए", "sum_no": "संभवतः नहीं",
        "results_hint": "नतीजे नीचे हैं। साथ क्या ले जाना है और आधिकारिक लिंक देखने के लिए कार्ड खोलें।",
        "search_schemes": "योजना खोजें (जैसे: पेंशन, खेत तलाई, टीबी)", "details": "विवरण", "no_results": "आपकी खोज से कोई योजना नहीं मिली।",
        "shown": "योजनाएँ दिखाई गईं", "empty_hint": "सुझाव: आपने अभी कोई सवाल नहीं भरा, इसलिए हर योजना में 'और जानकारी चाहिए' दिख रही है। ऊपर के हिस्से (जैसे खेती और पानी) खोलें, जो पता है वह भरें और फिर से जाँचें।",
        "notice": "यह एक जानकारी पायलट है, सरकारी सेवा नहीं और अंतिम पात्रता निर्णय भी नहीं। आधार, जन आधार, बैंक विवरण कभी न डालें और दस्तावेज़ अपलोड न करें।",
        "area": "योजना क्षेत्र", "guided": "जाँच करें", "catalog": "योजनाएँ",
        "guided_help": "केवल वही प्रश्न भरें जिन्हें आप इस काल्पनिक प्रदर्शन में उपयोग करना चाहें। छोड़े गए उत्तर 'अज्ञात' माने जाते हैं।",
        "submit": "संभावित योजनाएँ जाँचें", "checking": "योजनाएँ जाँची जा रही हैं...",
        "chat": "पूछें कि आपके लिए क्या लागू हो सकता है", "clear": "चैट और प्रोफ़ाइल साफ़ करें",
        "chat_help": "केवल संवेदनशील न होने वाली जानकारी दें। परिणाम 'जाँच करें' टैब के समान नियमों से आते हैं।",
        "voice": "आवाज़", "voice_help": "माइक्रोफ़ोन दबाएँ, बोलें, फिर चैट बॉक्स में आए पाठ को जाँचकर Enter दबाएँ। Chrome या Edge में काम करता है।",
        "audio": "Gemini वाक् सेवा से रिकॉर्ड करें (Gemini कुंजी चाहिए)", "transcript": "भेजने से पहले लिखित प्रश्न जाँचें", "get_transcript": "रिकॉर्डिंग को लिखित में बदलें", "send": "लिखित प्रश्न भेजें",
        "thinking": "समीक्षित सूची में खोज रहे हैं...", "no_key": "API कुंजी न होने से AI चैट बंद है, इसलिए उत्तर सीधे समीक्षित सूची से आते हैं। चालू करने के लिए README देखें।",
        "ai_failed": "AI सेवा ने उत्तर नहीं दिया, इसलिए यह उत्तर सीधे समीक्षित सूची से है।",
        "invalid": "कुछ उत्तर सीमा से बाहर हैं: ", "placeholder": "उदाहरण: मैं राजस्थान का किसान हूँ। मेरे लिए कौन-सी योजना लागू हो सकती है?",
        "about": "आपके बारे में", "farm": "खेती और पानी", "health": "स्वास्थ्य", "social": "सामाजिक कल्याण और आजीविका",
        "none_group": "इस समूह में कोई योजना नहीं।", "footer": "आधार, खाता संख्या या अन्य संवेदनशील पहचान जानकारी साझा न करें। अंतिम पात्रता निर्णय संबंधित प्राधिकरण करता है।",
        "stored": "कोई प्रोफ़ाइल डेटा सहेजा नहीं जाता। अंतिम पात्रता निर्णय संबंधित सरकारी विभाग करता है।",
        "web_button": "सरकारी वेबसाइटों पर और खोजें (असमीक्षित)",
        "redacted": "आपकी सुरक्षा के लिए संदेश से पहचान, फ़ोन या खाता संख्या हटा दी गई है।",
        "collected": "{d} को इकट्ठे किए गए सरकारी पेजों से",
        "changed": "हमारी पिछली जाँच के बाद सरकारी पेज बदल गया है। आधिकारिक लिंक पर जानकारी की पुष्टि करें।",
        "stale": "इसे हाल में दोबारा नहीं जाँचा गया है। आधिकारिक लिंक पर जानकारी की पुष्टि करें।",
        "web_searching": "सरकारी वेबसाइटों पर खोज रहे हैं...",
        "web_label_official_found": "असमीक्षित: यह जानकारी सरकारी वेबसाइट पर मिली। हमारी टीम ने इसे जाँचा नहीं है। कार्रवाई से पहले लिंक पर पुष्टि करें।",
        "web_label_sources_disagree": "असमीक्षित: सरकारी पेज आपस में अलग बातें कहते हैं। कार्यालय या ई-मित्र काउंटर पर जाकर पुष्टि करें।",
        "web_label_unconfirmed": "यह जानकारी हमें किसी सरकारी वेबसाइट पर पक्की नहीं मिली, इसलिए हम उत्तर नहीं दे रहे। नीचे दिए आधिकारिक लिंक देखें या ई-मित्र काउंटर पर पूछें।",
        "web_backed": "{t} में से {b} कथन सरकारी पेज से समर्थित हैं",
        "web_pages": "उपयोग किए गए सरकारी पेज", "web_links": "ये सरकारी पेज देखें",
        "web_limit": "फ़िलहाल लाइव खोज की सीमा पूरी हो गई है।",
        "web_failed": "इस बार लाइव खोज नहीं हो सकी।",
        "web_help": "पूछने की आधिकारिक जगहें: rajasthan.gov.in, myscheme.gov.in, आपका नज़दीकी ई-मित्र काउंटर।",
        "web_english_note": "यह सरकारी पेजों का अंग्रेज़ी पाठ है। हिंदी अनुवाद सुरक्षित रूप से जाँचा नहीं जा सका।",
        "web_english_original": "सरकारी पेजों से जाँचा गया अंग्रेज़ी पाठ",
        "about_tab": "जानकारी", "ask_here": "अपना सवाल पूछें", "tap_picture": "या एक दबाएँ",
        "new_question": "नया सवाल पूछें", "earlier": "पिछले सवाल देखें", "where_from": "यह जानकारी कहाँ से है",
        "call_help": "📞 181 पर फ़ोन करें: सरकारी हेल्पलाइन", "safe_line": "🔒 अपना आधार या बैंक नंबर कभी न बोलें, न लिखें।", "report": "गलत या पुरानी जानकारी बताएँ",
        "report_missing": "कोई समस्या बताने के लिए उस व्यक्ति से संपर्क करें जिसने आपको यह साइट भेजी है।",
        "limit": "फ़िलहाल AI चैट की सीमा पूरी हो गई है, इसलिए यह उत्तर सीधे समीक्षित सूची से है।",
        "about_text": (
            "### इस सेवा के बारे में\n"
            "यह **सरकारी सेवा नहीं है**। यह आपको राजस्थान और केंद्र की वे योजनाएँ खोजने में मदद करती है जो आपके लिए लागू हो सकती हैं, "
            "और बताती है कि साथ क्या ले जाना है। अंतिम निर्णय हमेशा संबंधित विभाग करता है।\n\n"
            "### लेबल का मतलब\n"
            "- **नियम जाँचे गए**: नियम आधिकारिक स्रोत से मिलाकर जाँचे गए हैं, तारीख के साथ।\n"
            "- **सरकारी पेज से**: अपने-आप इकट्ठा, हर बात के साथ पेज का लिंक। किसी व्यक्ति ने नहीं जाँचा, और साइट पात्रता तय नहीं करती।\n"
            "- **अधूरी जानकारी**: जानकारी का केवल एक हिस्सा मिला है।\n\n"
            "### आपकी गोपनीयता\n"
            "आपके उत्तर केवल इस ब्राउज़र सत्र में रहते हैं और सहेजे नहीं जाते। आधार, जन आधार, बैंक विवरण या दस्तावेज़ न डालें। "
            "यदि वैकल्पिक AI चैट चालू है, तो आपका लिखा प्रश्न उत्तर बनाने के लिए AI प्रदाता को भेजा जाता है।\n\n"
            "### हिंदी और सटीकता\n"
            "हिंदी पाठ मसौदा है और किसी हिंदी भाषी द्वारा जाँचा जाना बाकी है। योजनाएँ अक्सर बदलती हैं; कुछ गलत हो तो बताएँ।"
        ),
    },
}

CUSTOM_CSS = """
<style>
  :root { --teal: #0e6b5c; --teal-dark: #0a5246; --teal-tint: #e4f1ee; --saffron: #f59e0b; --ink: #13211c; --line: #dfe8e5; }
  html { font-size: 17px; }
  .stApp { background: #f3f6f5; }
  header[data-testid="stHeader"] { background: transparent; }
  [data-testid="stAppDeployButton"], .stDeployButton { display: none; }
  .block-container { max-width: 980px; padding-top: 1rem; }
  [data-testid="stCaptionContainer"], .stCaption { color: #3d4a42 !important; }
  .stButton > button, .stFormSubmitButton > button, .stLinkButton a { min-height: 44px; border-radius: 12px; }
  button:focus-visible, a:focus-visible, input:focus-visible, textarea:focus-visible,
  [role="tab"]:focus-visible, [role="radio"]:focus-visible, [data-baseweb="select"]:focus-within {
    outline: 3px solid #0b3d91 !important; outline-offset: 2px;
  }

  /* header band */
  .st-key-hero { background: linear-gradient(135deg, #0a5246 0%, #0e6b5c 60%, #15806d 100%); border-radius: 22px;
                 padding: 1.1rem 1.5rem 1.3rem; box-shadow: inset 0 -6px 0 var(--saffron), 0 6px 18px rgba(10,82,70,.18); margin-bottom: .8rem; }
  .st-key-hero h1, .st-key-hero h3, .st-key-hero p, .st-key-hero label, .st-key-hero span { color: #fff !important; }
  .st-key-hero h1 { font-size: 2.1rem !important; line-height: 1.15 !important; margin: .5rem 0 0 !important; padding: 0 !important; }
  .st-key-hero h3 { font-size: 1.2rem !important; font-weight: 500 !important; opacity: .95; padding: .45rem 0 .15rem !important; }
  .hero { font-size: 1.02rem; margin: .5rem 0 .4rem; opacity: .92; line-height: 1.5; }

  /* language switch as two pills (sits on the header band) */
  .st-key-language_choice [role="radiogroup"] label > div:first-child { display: none; }
  .st-key-language_choice [role="radiogroup"] { gap: .4rem; }
  .st-key-language_choice [role="radiogroup"] label { background: rgba(255,255,255,.14); border: 1.5px solid rgba(255,255,255,.55); border-radius: 999px;
                                  padding: .15rem .9rem; margin: 0; cursor: pointer; }
  .st-key-language_choice [role="radiogroup"] label:has(input:checked) { background: #fff; border-color: #fff; }
  .st-key-language_choice [role="radiogroup"] label:has(input:checked) * { color: var(--teal-dark) !important; font-weight: 700; }
  .st-key-language_choice [data-testid="stWidgetLabel"] { display: none; }

  /* scheme-area filter as chips */
  .st-key-area_screening [role="radiogroup"] label > div:first-child, .st-key-area_catalog [role="radiogroup"] label > div:first-child { display: none; }
  .st-key-area_screening [role="radiogroup"] label, .st-key-area_catalog [role="radiogroup"] label { background: #fff; border: 1.5px solid var(--line); border-radius: 999px;
                                                            padding: .15rem .9rem; margin: 0 .35rem .2rem 0; cursor: pointer; }
  .st-key-area_screening [role="radiogroup"] label:has(input:checked), .st-key-area_catalog [role="radiogroup"] label:has(input:checked) { background: var(--teal); border-color: var(--teal); }
  .st-key-area_screening [role="radiogroup"] label:has(input:checked) *, .st-key-area_catalog [role="radiogroup"] label:has(input:checked) * { color: #fff !important; font-weight: 600; }

  /* visible edges on inputs, which are white on white cards */
  [data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="textarea"] { background: #fff !important; }
  [data-baseweb="input"] { border: 1.5px solid #c9d8d3 !important; border-radius: 10px !important; }
  [data-baseweb="select"] > div { border: 1.5px solid #c9d8d3 !important; border-radius: 10px !important; background: #fff !important; }
  [data-testid="stChatInput"] { border: 1.5px solid #c9d8d3; border-radius: 14px; background: #fff; }

  /* safety notice: calm amber bar instead of a blue alert */
  .notice { background: #fff7e0; border-left: 5px solid var(--saffron); color: #5a4300; border-radius: 12px; padding: .7rem 1rem;
            font-size: .95rem; margin: 0 0 1rem; }

  /* tabs as a clean segmented bar */
  .stTabs [data-baseweb="tab-list"] { background: #fff; border-radius: 16px; padding: 6px; gap: 6px; border: 1px solid var(--line);
                                      box-shadow: 0 1px 3px rgba(16,40,34,.06); margin-bottom: .6rem; }
  .stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display: none; }
  .stTabs [data-baseweb="tab"] { flex: 1 1 0; justify-content: center; height: auto; padding: .65rem .4rem; border-radius: 11px;
                                 background: transparent; color: #35504a; }
  .stTabs [data-baseweb="tab"] p { font-size: 1.02rem; font-weight: 600; color: inherit; white-space: nowrap; }
  .stTabs [data-baseweb="tab"]:hover { background: var(--teal-tint); }
  .stTabs [data-baseweb="tab"][aria-selected="true"] { background: var(--teal); color: #fff; }

  /* white cards */
  [data-testid="stVerticalBlockBorderWrapper"]:not(.st-key-hero) { background: #fff; border: 1px solid var(--line); border-radius: 16px;
                                                                   box-shadow: 0 1px 3px rgba(16,40,34,.05); }
  [data-testid="stForm"] { background: #fff; border: 1px solid var(--line); border-radius: 16px; }
  [data-testid="stExpander"] { background: #fff; border: 1px solid var(--line); border-radius: 14px; }
  [data-testid="stChatMessage"] { background: #fff; border: 1px solid var(--line); border-radius: 16px; }
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background: var(--teal-tint); }
  [data-testid="stMetric"] { background: #fff; border: 1px solid var(--line); border-radius: 14px; padding: .6rem .9rem; }

  /* example questions as tappable pills */
  [class*="st-key-example_"] button { background: #fff; border: 1.5px solid var(--teal); color: var(--teal-dark); border-radius: 999px;
                                      justify-content: flex-start; text-align: left; font-weight: 600; padding: .4rem 1.1rem; }
  [class*="st-key-example_"] button:hover { background: var(--teal-tint); border-color: var(--teal-dark); }
  .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primaryFormSubmit"] { background: var(--teal); border-color: var(--teal); }


  /* large, plain and touch friendly: for older people and people who read little */
  html { font-size: 19px; }
  .stButton > button, .stLinkButton a { min-height: 58px; }
  [class*="st-key-example_"] button { justify-content: center; border-width: 2px; min-height: 68px; border-radius: 18px; }
  [class*="st-key-example_"] button p { font-size: 1.2rem; font-weight: 700; }
  .st-key-askbox { background: #fff; border: 2px solid var(--teal); border-radius: 20px; padding: .9rem 1rem; }
  .st-key-askbox [data-testid="stChatInput"] { border: 2px solid var(--teal); }
  [data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li { font-size: 1.1rem; line-height: 1.65; }

  .st-key-pictures [data-testid="stHorizontalBlock"] { flex-wrap: nowrap; gap: .6rem; }
  .st-key-pictures [data-testid="stColumn"] { min-width: 0; flex: 1 1 0; }

  /* the four pages as big buttons in one bar */
  [class*="st-key-nav_"], [class*="st-key-nav_"] [data-testid="stRadio"], [class*="st-key-nav_"] [data-testid="stRadio"] > div { width: 100% !important; }
  [class*="st-key-nav_"] [role="radiogroup"] { background: #fff; border: 1px solid var(--line); border-radius: 16px; padding: 6px; gap: 6px; width: 100%; }
  [class*="st-key-nav_"] [role="radiogroup"] label { flex: 1 1 0; justify-content: center; margin: 0; padding: .55rem .3rem; border-radius: 11px; cursor: pointer; }
  [class*="st-key-nav_"] [role="radiogroup"] label > div:first-child { display: none; }
  [class*="st-key-nav_"] [role="radiogroup"] label p { font-weight: 700; text-align: center; }
  [class*="st-key-nav_"] [role="radiogroup"] label:has(input:checked) { background: var(--teal); }
  [class*="st-key-nav_"] [role="radiogroup"] label:has(input:checked) * { color: #fff !important; }
  [class*="st-key-nav_"] [data-testid="stWidgetLabel"] { display: none; }

  @media (max-width: 640px) {
    .hero { display: none; }
    .block-container { padding: .5rem .6rem 6rem; }
    .st-key-hero { padding: .8rem 1rem 1rem; border-radius: 18px; }
    .st-key-hero h1 { font-size: 1.55rem !important; }
    .st-key-hero h3 { font-size: 1.02rem !important; }
    .stTabs [data-baseweb="tab"] { padding: .55rem .15rem; }
    .stTabs [data-baseweb="tab"] p { font-size: .9rem; }
    h2, h3 { font-size: 1.25rem !important; }
    .st-key-hero h3 { display: none; }
    .st-key-hero h1 { font-size: 1.35rem !important; }
    [class*="st-key-nav_"] [role="radiogroup"] { gap: 2px; padding: 4px; }
    [class*="st-key-nav_"] [role="radiogroup"] label { padding: .4rem .1rem; min-width: 0; }
    [class*="st-key-nav_"] [role="radiogroup"] label p { font-size: .72rem; line-height: 1.5; overflow-wrap: normal; word-break: keep-all; }
    .st-key-askbox h4 { font-size: 1.15rem !important; }
  }
  @media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
</style>
"""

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


def clean_answer(text: str) -> str:
    """Hide the machine-readable [source: id] tags; the readable source links are shown under each answer."""
    return re.sub(r"\s*\[(?:sources?|स्रोत)\s*:[^\]]*\]", "", text)


def report_link() -> str:
    """Where to report a mistake: a form (REPORT_URL) or else an email draft (REPORT_EMAIL); empty if neither is set."""
    form, email = os.getenv("REPORT_URL", ""), os.getenv("REPORT_EMAIL", "")
    if form.startswith("https://"):
        return form
    return f"mailto:{email}?subject=Rajasthan%20Assistant%20Nerd%20-%20wrong%20or%20outdated%20information" if email else ""


def t(text: str) -> str:
    """Hindi version of an English UI string when Hindi is selected (falls back to English)."""
    return HI.get(text, text) if language == Language.hi else text


def choose(label: str, options: list[str], key: str | None = None) -> str:
    """A dropdown whose labels follow the chosen language but whose returned value is always the English option."""
    return st.selectbox(t(label), options, key=key, format_func=t)


def optional_bool(label: str, key: str) -> bool | None:
    answer = choose(label, ["Unknown / skip", "Yes", "No"], key=key)
    return {"Yes": True, "No": False}.get(answer)


KEPT_ANSWERS = (
    "resident_state age gender is_farmer land cultivable_land pmkisan_exclusion irrigation agricultural_land_hectares "
    "irrigated_land_hectares farm_pond_capacity_m3 fencing_group_farmers fencing_group_land_hectares diggi_capacity_litres "
    "canal_area required_micro_irrigation sprinkler_prior tractor_driven tractor_registered machinery_prior agri_electricity "
    "notified_crop notified_area deadline pregnant lactating disability widowed tb_notified tb_treatment household_lpg "
    "poor_household participating_account street_vendor vendor_document catalog_search"
).split()


def build_profile(category: str, ui: dict) -> ApplicantProfile:
    values: dict[str, object] = {}
    with st.expander(ui["about"], expanded=True):
        values["resident_state"] = choose("State", ["Rajasthan", "Other"], key="resident_state")
        age = st.number_input(t("Age, if relevant"), min_value=0, max_value=125, value=None, step=1, key="age")
        if age is not None:
            values["age"] = int(age)
        gender = choose("Gender, if relevant", ["Unknown / skip", "Female", "Male", "Other"], key="gender")
        if gender != "Unknown / skip":
            values["gender"] = gender.lower()
    if category in {"All", "Agriculture"}:
        with st.expander(ui["farm"], expanded=(category != "All")):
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
                # a fencing group needs at least one farmer (the profile model rejects 0)
                value = st.number_input(t(label), min_value=1.0 if field == "fencing_group_farmers" else 0.0, value=None, key=field)
                if value is not None:
                    values[field] = int(value) if field == "fencing_group_farmers" else value
            values["is_in_canal_command_area"] = optional_bool("Is the proposed diggi in a canal command area?", "canal_area")
            values["uses_required_micro_irrigation"] = optional_bool("Will you use the required drip or sprinkler water-saving system?", "required_micro_irrigation")
            component = choose("Micro-irrigation component", ["Unknown / skip", "Drip", "Sprinkler"])
            if component != "Unknown / skip":
                values["micro_irrigation_component"] = component.lower()
            values["received_sprinkler_subsidy_within_7_years"] = optional_bool("Have you received sprinkler assistance in the last seven years?", "sprinkler_prior")
            values["machinery_is_tractor_driven"] = optional_bool("Is the requested machinery tractor-driven?", "tractor_driven")
            values["tractor_registered_to_applicant"] = optional_bool("Is that tractor registered to you?", "tractor_registered")
            values["received_same_machinery_subsidy_within_3_years"] = optional_bool("Have you received subsidy for the same machinery type in the last three years?", "machinery_prior")
            values["has_agricultural_electricity_connection"] = optional_bool("Do you have an agricultural electricity connection?", "agri_electricity")
            pump_hp = choose("Requested solar-pump horsepower", ["Unknown / skip", "3", "5", "7.5", "10"])
            if pump_hp != "Unknown / skip":
                values["solar_pump_requested_hp"] = float(pump_hp)
            values["pmfby_farmer_type"] = choose(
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
        with st.expander(ui["health"], expanded=(category != "All")):
            values["is_pregnant"] = optional_bool("Are you currently pregnant?", "pregnant")
            values["is_lactating"] = optional_bool("Are you currently lactating?", "lactating")
            values["has_disability"] = optional_bool("Do you have a disability?", "disability")
            values["is_widowed"] = optional_bool("Are you widowed?", "widowed")
            values["is_notified_tb_patient"] = optional_bool("Are you a notified TB patient registered in Nikshay?", "tb_notified")
            values["is_on_tb_treatment"] = optional_bool("Are you currently on anti-TB treatment?", "tb_treatment")
    if category in {"All", "Social"}:
        with st.expander(ui["social"], expanded=(category != "All")):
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


PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")


def last_checked(scheme) -> str:
    return max((source.retrieved_at for source in scheme.sources), default="")


def show_scheme(scheme, standalone: bool = False) -> None:
    label = LABELS[scheme.label][language.value]
    with st.container(border=True):
        left, right = st.columns([4, 1])
        left.subheader(scheme.name.resolve(language))
        right.caption(f"{label['icon']} {label['short']}")
        st.write(scheme.summary.resolve(language))
        category_name = {"health": "स्वास्थ्य", "agriculture": "कृषि", "social": "सामाजिक"}.get(scheme.category, scheme.category) if language == Language.hi else scheme.category.title()
        st.caption(f"{category_name} · {scheme.department} · Version {scheme.version}")
        {"checked": st.success, "official_page": st.info, "incomplete": st.warning}[scheme.label](label["meaning"])
        st.caption(f"{t('Last checked against official sources')}: {last_checked(scheme)}")
        warning = freshness_warning(scheme, load_health())
        if warning:
            st.warning(ui[warning])
        if scheme.benefits:
            st.markdown(f"**{t('What you may get')}**")
            for benefit in scheme.benefits:
                st.markdown(f"- {benefit.resolve(language)}")
        if scheme.required_documents:
            with st.expander(t("What to carry"), expanded=standalone):
                for document in scheme.required_documents:
                    st.markdown(f"- {document.resolve(language)}")
        for field, headings in DETAIL_SECTIONS:
            items = getattr(scheme, field)
            if items:
                with st.expander(headings[language.value], expanded=standalone):
                    for item in items:
                        link = f" [↗]({item.url})" if item.url else ""
                        st.markdown(f"- {item.resolve(language)}{link}")
        if scheme.unresolved_conditions:
            with st.expander(t("Why this scheme still needs review")):
                for condition in scheme.unresolved_conditions:
                    st.markdown(f"- {condition.resolve(language)}")
        st.link_button(t("Check official application information"), scheme.application_url)
        if scheme.id != "complaint-help" and any(s.id == "complaint-help" for s in load_schemes()):
            st.markdown(f"[{LABELS['complain'][language.value]}](?scheme=complaint-help&lang={language.value})")
        if scheme.status_url:
            st.link_button(LABELS["status"][language.value], scheme.status_url)
        if report_link():
            st.caption(f"[{LABELS['report'][language.value]}]({report_link()}) · {scheme.id}")
        for source in scheme.sources:
            st.link_button(f"{t('Official source: ')}{source.title}", source.url)
        with st.expander(t("Share this scheme")):
            st.write(t("Copy this link to send it to someone:"))
            st.code(f"{PUBLIC_URL}/?scheme={scheme.id}&lang={language.value}" if PUBLIC_URL else f"?scheme={scheme.id}&lang={language.value}")


def open_scheme(scheme_id: str) -> None:
    st.query_params["scheme"] = scheme_id


def show_scheme_row(scheme) -> None:
    """A compact catalog row: name, status, one-line summary and a Details button."""
    label = LABELS[scheme.label][language.value]
    with st.container(border=True):
        left, right = st.columns([5, 1])
        left.markdown(f"**{label['icon']} {scheme.name.resolve(language)}**")
        category_name = {"health": "स्वास्थ्य", "agriculture": "कृषि", "social": "सामाजिक"}.get(scheme.category, scheme.category) if language == Language.hi else scheme.category.title()
        left.caption(f"{category_name} · {label['short']}")
        summary = scheme.summary.resolve(language)
        left.write(summary if len(summary) <= 170 else summary[:167].rsplit(" ", 1)[0] + "…")
        right.button(ui["details"], key=f"details_{scheme.id}", on_click=open_scheme, args=(scheme.id,), use_container_width=True)


def show_result(result) -> None:
    with st.container(border=True):
        st.subheader(f"{RELEVANCE_ICONS[result.relevance]} {result.scheme_name}")
        if result.decision.value == "potentially_eligible":
            evidence_label = t("Possible match under verified rules")
        elif result.decision.value == "likely_ineligible":
            evidence_label = t("Likely not a match under verified rules")
        elif result.scheme_status.value == "needs_review" and result.relevance == Relevance.relevant_unverified:
            evidence_label = t("Relevant to your profile, rules awaiting verification")
        else:
            evidence_label = t("More information needed")
        st.markdown(f"**{evidence_label}**")
        if result.relevance_reasons:
            with st.expander(t("Why this relevance label was selected")):
                for condition in result.relevance_reasons:
                    icon = {"pass": "✅", "fail": "➖", "unknown": "❓"}[condition.outcome]
                    st.markdown(f"{icon} {condition.description}")
        if result.missing_fields:
            st.write(t("Formal eligibility information still needed: ") + ", ".join(field.replace("_", " ") for field in result.missing_fields))
        if result.benefits:
            st.write(t("Possible benefit: ") + "; ".join(result.benefits))
        if result.required_documents:
            with st.expander(t("Documents mentioned in the current record")):
                for document in result.required_documents:
                    st.markdown(f"- {document}")
        if result.passed or result.failed or result.unknown:
            with st.expander(t("Rule evaluation")):
                for condition in result.passed:
                    st.markdown(f"✅ {condition.description}")
                for condition in result.failed:
                    st.markdown(f"❌ {condition.description}")
                for condition in result.unknown:
                    st.markdown(f"❓ {condition.description}")
        st.write(result.disclaimer)
        st.link_button(t("Check official application information"), result.application_url)
        with st.expander(t("Evidence sources")):
            for source in result.sources:
                st.markdown(f"- [{source.title}]({source.url}) — {source.authority}; read {source.retrieved_at}")


def search_official(last: dict) -> None:
    """Look at saved official pages, then official websites, and add what is found under the latest answer."""
    last["searched"] = True  # set first, so a failed search is not repeated on every rerun
    messages = st.session_state.chat_messages
    original = next((m["content"] for m in reversed(messages[:-1]) if m["role"] == "user"), "")
    found, limited = None, False
    try:
        with st.spinner(ui["web_searching"]):
            # pages we already collected: instant, and the AI part is optional and counted like chat
            use_ai = llm_configured() and session_allows(st.session_state.get("ai_used", 0)) and DAILY.try_use()
            if use_ai:
                st.session_state.ai_used = st.session_state.get("ai_used", 0) + 1
            found = answer_from_pages(original, language, use_ai=use_ai)
            if (found is None or found.label == "unconfirmed") and os.getenv("GEMINI_API_KEY"):
                if not (web_session_allows(st.session_state.get("web_used", 0)) and WEB_DAILY.try_use()):
                    limited = True
                    st.warning(ui["web_limit"])
                else:
                    st.session_state.web_used = st.session_state.get("web_used", 0) + 1
                    try:
                        found = search_official_web(original, language)
                    except Exception:
                        if found is None:
                            raise
                        logging.getLogger(__name__).warning("live search unavailable; showing related pages")
    except Exception:  # provider/network problem: never show a stack trace to a citizen
        logging.getLogger(__name__).exception("web tier failed")
        st.error(ui["web_failed"])
        return
    if found is None and not limited:
        found = WebAnswer(label="unconfirmed", answer="")
    if found is not None:
        messages.append({
            "role": "assistant", "content": found.answer, "citations": [], "notice": "",
            "web_label": found.label, "web_backed": found.backed, "web_total": found.total,
            "web_en": found.answer_en, "web_translated": found.translated,
            "web_collected": found.collected_on,
            "web_suggestions": found.search_suggestions,
            "web_sources": [{"domain": s.domain, "url": s.url} for s in found.sources],
        })
        st.rerun()


def show_message(message: dict) -> None:
    with st.chat_message(message["role"]):
        st.markdown(clean_answer(message["content"]))
        if message.get("web_suggestions"):
            # directly under the answer, as Google's terms ask; links open in a new tab because Google refuses frames
            components.html(f'<base target="_blank">{message["web_suggestions"]}', height=70, scrolling=True)
        label = message.get("web_label")
        if label:
            box = st.warning if label != "unconfirmed" else st.info
            box(ui[f"web_label_{label}"])
            if label == "unconfirmed":
                st.caption(ui["web_help"])
        if message.get("notice"):
            st.caption(message["notice"])
        if label and label != "unconfirmed":
            if language == Language.hi and not message.get("web_translated"):
                st.caption(ui["web_english_note"])
            elif message.get("web_translated"):
                with st.expander(ui["web_english_original"]):
                    st.markdown(message["web_en"])
        links = [f"- [{source['domain']}]({source['url']})" for source in message.get("web_sources") or []]
        links += [f"- [{c['title']}]({c['url']}) — {c['authority']}; read {c['retrieved_at']}" for c in message.get("citations", [])]
        if links and label == "unconfirmed":
            st.markdown(f"**{ui['web_links']}**\n" + "\n".join(links))
        elif links:
            with st.expander(f"🔗 {ui['where_from']}"):
                if message.get("web_total"):
                    st.caption(ui["web_backed"].format(b=message["web_backed"], t=message["web_total"]))
                if message.get("web_collected"):
                    st.caption(ui["collected"].format(d=message["web_collected"]))
                st.markdown("\n".join(links))


def show_turn(turn: list) -> None:
    """One question with its answers. A "not in our catalog" reply is dropped once the search has added something."""
    for index, message in enumerate(turn):
        if message.get("no_match") and index + 1 < len(turn):
            continue
        show_message(message)


st.set_page_config(page_title="Rajasthan Assistant Nerd", page_icon="🧭", layout="wide", initial_sidebar_state="collapsed")
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
# Language choice sits in the main page (the sidebar is hidden on phones)
# Hindi is the default; ?lang=en opens English
if "language_choice" not in st.session_state:
    st.session_state.language_choice = "English" if st.query_params.get("lang") == "en" else "हिंदी"
with st.container(key="hero"):
    language_label = st.radio("Language / भाषा", ["English", "हिंदी"], horizontal=True, key="language_choice")
    language = Language.hi if language_label == "हिंदी" else Language.en
    ui = UI[language]
    st.title("Rajasthan Assistant Nerd")
    st.subheader(ui["title"])
try:
    schemes = load_schemes()
except Exception:  # missing/invalid data files: say so plainly instead of a stack trace
    st.error("The scheme catalog could not be loaded. Check the files in data/schemes and restart the app.")
    st.stop()
shared = st.query_params.get("scheme")
if shared:
    match = next((s for s in schemes if s.id == shared), None)
    if st.button("← " + t("Back to all schemes")):
        st.query_params.clear()
        st.rerun()
    if match is None:
        st.error(t("Scheme not found"))
    else:
        show_scheme(match, standalone=True)
    st.caption(ui["footer"])
    st.stop()
AREA_LABELS = lambda c: {"All": "सभी", "Health": "स्वास्थ्य", "Agriculture": "कृषि", "Social": "सामाजिक"}[c] if language == Language.hi else c  # noqa: E731

PAGES = {"ask": f"💬 {ui['ask_tab']}", "check": f"📝 {ui['guided']}", "schemes": f"📚 {ui['catalog']}", "about": f"ℹ️ {ui['about_tab']}"}
# answers typed on another page are kept although its boxes are not drawn now
for key in KEPT_ANSWERS:
    if key in st.session_state:
        st.session_state[key] = st.session_state[key]
current = st.session_state.get("page", "ask")
page = st.radio("page", list(PAGES), index=list(PAGES).index(current), format_func=PAGES.get, horizontal=True, key=f"nav_{language.value}")
st.session_state.page = page
if page == "check":
    category = st.radio(ui["area"], ["All", "Health", "Agriculture", "Social"], horizontal=True, format_func=AREA_LABELS, key="area_screening")
    category_value = None if category == "All" else category.lower()
    visible_schemes = [scheme for scheme in schemes if category_value is None or scheme.category == category_value]
    st.write(ui["guided_help"])
    with st.form("screening"):
        profile_error = None
        try:
            profile = build_profile(category, ui)
        except ValidationError as exc:
            profile = None
            profile_error = "; ".join(f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors())
        submitted = st.form_submit_button(ui["submit"], type="primary")
    if submitted:
        if profile is None:
            st.error(ui["invalid"] + str(profile_error))
        else:
            with st.spinner(ui["checking"]):
                st.session_state.screen_results = [evaluate_scheme(scheme, profile, language) for scheme in screenable(visible_schemes)]
                st.session_state.screen_profile_fields = list(profile.model_dump(exclude_none=True))
    # keep the last screening on screen even when the chat below reruns the page
    results = st.session_state.get("screen_results")
    if results:
        grouped = {
            relevance: [result for result in results if result.relevance == relevance]
            for relevance in Relevance
        }
        st.divider()
        c1, c2, c3 = st.columns(3)
        c1.metric(ui["sum_match"], len(grouped[Relevance.relevant_unverified]))
        c2.metric(ui["sum_more"], len(grouped[Relevance.more_information_required]))
        c3.metric(ui["sum_no"], len(grouped[Relevance.probably_not_relevant]))
        if not any(k != "resident_state" for k in st.session_state.get("screen_profile_fields", [])):
            st.info(ui["empty_hint"])
        st.caption(ui["results_hint"])
        for relevance in [
            Relevance.relevant_unverified,
            Relevance.more_information_required,
            Relevance.probably_not_relevant,
        ]:
            heading = f"{RELEVANCE_ICONS[relevance]} {t(RELEVANCE_LABELS[relevance])} ({len(grouped[relevance])})"
            if relevance == Relevance.probably_not_relevant:
                # the least useful group stays folded away so the useful matches are not buried
                with st.expander(heading, expanded=False):
                    if not grouped[relevance]:
                        st.caption(ui["none_group"])
                    for result in grouped[relevance]:
                        show_result(result)
                continue
            st.subheader(heading)
            if not grouped[relevance]:
                st.caption(ui["none_group"])
            for result in grouped[relevance]:
                show_result(result)

if page == "schemes":
    area = st.radio(ui["area"], ["All", "Health", "Agriculture", "Social"], horizontal=True, format_func=AREA_LABELS, key="area_catalog")
    needle = st.text_input(ui["search_schemes"], key="catalog_search").strip().lower()
    listed = [
        scheme for scheme in schemes
        if (area == "All" or scheme.category == area.lower())
        and (not needle or needle in f"{scheme.name.en} {scheme.name.hi or ''} {scheme.summary.en} {scheme.summary.hi or ''} {scheme.category}".lower())
    ]
    st.caption(f"{len(listed)} {ui['shown']}")
    for scheme in listed:
        show_scheme_row(scheme)
    if not listed:
        st.info(ui["no_results"])

if page == "about":
    st.markdown(ui["about_text"])
    if report_link():
        st.link_button(ui["report"], report_link())
    else:
        st.caption(ui["report_missing"])

if page == "ask":
    ai_on = llm_configured()
    for key, default in (("chat_messages", []), ("chat_profile", {}), ("chat_results", [])):
        if key not in st.session_state:
            st.session_state[key] = default

    # ---- 1. asking comes first: type, or press the microphone ----
    with st.container(key="askbox"):
        st.markdown(f"#### {ui['ask_here']}")
        typed = st.chat_input(ui["placeholder"], max_chars=1000)  # inside a container it stays here, not at the page bottom
        last_answer = next((clean_answer(m["content"]) for m in reversed(st.session_state.chat_messages) if m["role"] == "assistant"), "")
        render_voice_bar(language.value, last_answer)
        st.caption(ui["safe_line"])
    if st.session_state.pop("masked_notice", False):
        st.warning(ui["redacted"])

    # ---- 2. answer a new question ----
    question = typed or st.session_state.pop("queued_question", None)
    if question:
        question, was_masked = redact(question.strip()[:1000])
        if was_masked:
            st.session_state.masked_notice = True
    if question and len(question) >= 2:
        history = [ChatMessage(role=item["role"], content=item["content"][:2000]) for item in st.session_state.chat_messages[-6:]]
        first = not st.session_state.chat_messages and not st.session_state.chat_profile
        st.session_state.chat_messages.append({"role": "user", "content": question})
        with st.spinner(ui["thinking"]):
            notice = ""
            response = None
            cached = answer_cache.get(question, language) if ai_on and first else None
            if cached is not None:
                response = cached
            elif ai_on and not (session_allows(st.session_state.get("ai_used", 0)) and DAILY.try_use()):
                notice = ui["limit"]
            elif ai_on:
                st.session_state.ai_used = st.session_state.get("ai_used", 0) + 1
                try:
                    response = answer_catalog_question(
                        question,
                        history,
                        profile=ApplicantProfile(**st.session_state.chat_profile),
                        language=language,
                    )
                    st.session_state.chat_profile = response.profile.model_dump(exclude_none=True)
                    st.session_state.chat_results = [result.model_dump(mode="json") for result in response.screening_results]
                    if first:
                        answer_cache.put(question, language, response)
                except ChatUnavailableError:
                    notice = ui["ai_failed"]
                except Exception:  # unexpected provider/network problem: never show a stack trace to a citizen
                    logging.getLogger(__name__).exception("chat failed")
                    notice = ui["ai_failed"]
            if response is None:
                response = answer_offline(question, language)
        citations = [citation.model_dump() for citation in response.citations]
        st.session_state.chat_messages.append(
            {"role": "assistant", "content": response.answer, "citations": citations, "notice": notice,
             "no_match": not response.scheme_ids and not response.citations and not response.changed_fields}
        )
        st.rerun()  # redraw from saved history so the voice bar can read the newest answer

    # ---- 3. unreviewed search of official websites: by itself when the catalog had no match, otherwise on request ----
    messages = st.session_state.chat_messages
    last = messages[-1] if messages else None
    can_search = bool(
        last and last["role"] == "assistant" and not last.get("web_label") and not last.get("searched")
        and (load_index()[0] or (last.get("no_match") and os.getenv("GEMINI_API_KEY")))
    )
    if can_search and (last.get("no_match") or st.session_state.pop("search_now", False)):
        search_official(last)

    # ---- 4. newest question and answer directly under the box; older ones stay out of the way ----
    turns = []
    for message in messages:
        if message["role"] == "user" or not turns:
            turns.append([])
        turns[-1].append(message)

    if not turns:
        st.markdown(f"#### {ui['tap_picture']}")
        with st.container(key="pictures"):
            for start in range(0, len(ui["examples"]), 2):  # row by row, so the order is the same on a phone
                for column, index in zip(st.columns(2), (start, start + 1)):
                    label, example = ui["examples"][index]
                    if column.button(label, key=f"example_{index}", use_container_width=True):
                        st.session_state.queued_question = example
                        st.rerun()
    else:
        show_turn(turns[-1])
        if can_search and not last.get("no_match"):
            st.button(ui["web_button"], key=f"web_{len(messages)}", on_click=lambda: st.session_state.update(search_now=True),
                      use_container_width=True)
        if st.button(f"🔄 {ui['new_question']}", key="new_question", type="primary", use_container_width=True):
            st.session_state.chat_messages = []
            st.session_state.chat_profile = {}
            st.session_state.chat_results = []
            st.rerun()

    st.link_button(ui["call_help"], "tel:181", use_container_width=True)

    if st.session_state.chat_profile or st.session_state.chat_results:
        with st.expander(t("What I understood")):
            for field, value in list(st.session_state.chat_profile.items()):
                left, right = st.columns([5, 1])
                left.write(f"{field.replace('_', ' ')}: {value}")
                if right.button(t("Remove"), key=f"remove_chat_{field}", help=f"Forget {field.replace('_', ' ')}"):
                    st.session_state.chat_profile.pop(field)
                    st.rerun()
            for result in st.session_state.chat_results[:4]:
                st.markdown(f"**{result['scheme_name']}** — {result['decision'].replace('_', ' ')}")
                if result["missing_fields"]:
                    st.caption(t("Still needed: ") + ", ".join(field.replace("_", " ") for field in result["missing_fields"]))
    if len(turns) > 1 and st.toggle(ui["earlier"], key="show_earlier"):
        for turn in reversed(turns[:-1]):
            show_turn(turn)
    if turns and report_link():
        st.caption(f"[{ui['report']}]({report_link()})")

    # ---- optional Gemini speech, for browsers without built-in voice ----
    if os.getenv("GEMINI_API_KEY"):
        if st.toggle(ui["voice_more"], key="voice_more"):
            audio_value = st.audio_input(ui["audio"])
            if audio_value is not None and st.button(ui["get_transcript"]):
                try:
                    with st.spinner(ui["thinking"]):
                        st.session_state.voice_transcript = transcribe_audio(audio_value.getvalue(), audio_value.type, language)
                except (SpeechUnavailableError, ValueError):
                    st.error("Speech service is temporarily unavailable." if language == Language.en else "वाक् सेवा अस्थायी रूप से उपलब्ध नहीं है।")
            if st.session_state.get("voice_transcript"):
                st.session_state.voice_transcript = st.text_area(ui["transcript"], st.session_state.voice_transcript)
                if st.button(ui["send"]):
                    st.session_state.queued_question = st.session_state.pop("voice_transcript")
                    st.rerun()
            if last_answer and st.button("Listen with Gemini voice" if language == Language.en else "Gemini आवाज़ में सुनें"):
                try:
                    with st.spinner(ui["thinking"]):
                        st.audio(synthesize_text(last_answer[:3000], language), format="audio/wav", autoplay=True)
                except (SpeechUnavailableError, ValueError):
                    st.error("Speech service is temporarily unavailable." if language == Language.en else "वाक् सेवा अस्थायी रूप से उपलब्ध नहीं है।")

st.markdown(f'<div class="notice" role="note">{ui["notice"]}</div>', unsafe_allow_html=True)
st.caption(ui["footer"])
st.caption(ui["stored"])

"""Visitor-facing labels that say where a scheme's information came from, and the extra detail sections."""
from __future__ import annotations

from .models import Scheme

LABELS = {
    "checked": {
        "en": {"icon": "✅", "short": "Rules checked", "meaning": "Rules checked against an official source."},
        "hi": {"icon": "✅", "short": "नियम जाँचे गए", "meaning": "नियम आधिकारिक स्रोत से मिलाकर जाँचे गए हैं।"},
    },
    "official_page": {
        "en": {"icon": "📄", "short": "From the official page",
               "meaning": "Collected automatically from official pages and not checked by a person. Open the links to confirm."},
        "hi": {"icon": "📄", "short": "सरकारी पेज से",
               "meaning": "सरकारी पेजों से अपने-आप इकट्ठा किया गया है, किसी व्यक्ति ने नहीं जाँचा। लिंक खोलकर पुष्टि करें।"},
    },
    "incomplete": {
        "en": {"icon": "⚠️", "short": "Incomplete: confirm first",
               "meaning": "Only part of the information was found. Confirm at the official office or website first."},
        "hi": {"icon": "⚠️", "short": "अधूरी जानकारी: पहले पुष्टि करें",
               "meaning": "जानकारी का केवल एक हिस्सा मिला है। पहले सरकारी कार्यालय या वेबसाइट पर पुष्टि करें।"},
    },
    "status": {"en": "Check your application status", "hi": "अपने आवेदन की स्थिति देखें"},
    "complain": {"en": "Stopped, rejected or stuck? See how to complain (helpline 181)",
                 "hi": "बंद, अस्वीकार या अटका हुआ? शिकायत करने का तरीका देखें (हेल्पलाइन 181)"},
    "report": {"en": "Spotted a mistake? Report it", "hi": "कोई गलती दिखी? हमें बताएँ"},
}
DETAIL_SECTIONS = (
    ("stated_conditions", {"en": "Conditions stated on the official pages", "hi": "सरकारी पेज पर लिखी शर्तें"}),
    ("how_to_apply", {"en": "How to apply", "hi": "आवेदन कैसे करें"}),
    ("where_to_apply", {"en": "Where to go", "hi": "कहाँ जाएँ"}),
    ("fee", {"en": "Fee", "hi": "शुल्क"}),
    ("time_taken", {"en": "How long it takes", "hi": "कितना समय लगता है"}),
    ("contacts", {"en": "Helplines and contacts", "hi": "हेल्पलाइन और संपर्क"}),
    ("problem_help", {"en": "If something goes wrong", "hi": "कोई समस्या हो तो"}),
)


def screenable(schemes: list[Scheme]) -> list[Scheme]:
    """Automatically collected records have no rules, so they stay out of eligibility screening."""
    return [s for s in schemes if s.confidence is None or s.relevance is not None]

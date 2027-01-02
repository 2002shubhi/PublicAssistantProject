"""Mask personal identifiers in typed or spoken text before it is stored in the chat or sent to an AI provider."""
from __future__ import annotations

import re

MASK = "[removed]"
_PATTERNS = (
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),                                  # email
    re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b"),                              # PAN
    re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"),                  # Aadhaar (12 digits)
    re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"),        # Indian mobile number
    re.compile(r"(?<![\d,.])\d{9,18}(?![\d,.]\d)(?!\d)"),                     # account / other long numbers
)


def redact(text: str) -> tuple[str, bool]:
    """Return (masked text, whether anything was masked). Amounts written with commas are left alone."""
    masked = text
    for pattern in _PATTERNS:
        masked = pattern.sub(MASK, masked)
    return masked, masked != text

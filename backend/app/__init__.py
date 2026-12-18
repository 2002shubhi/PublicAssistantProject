"""Rajasthan Assistant Nerd backend package.

Loads optional settings from a `.env` file (project root or backend/) so that
API keys can be kept out of the code. Real environment variables always win.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv is optional; plain environment variables still work
    load_dotenv = None

if load_dotenv is not None and not os.getenv("NERD_SKIP_DOTENV"):
    _here = Path(__file__).resolve().parent
    for _candidate in (_here.parents[1] / ".env", _here.parent / ".env"):
        if _candidate.is_file():
            load_dotenv(_candidate, override=False)

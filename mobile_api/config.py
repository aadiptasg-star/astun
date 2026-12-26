"""
config.py
Settings for the ASTUN mobile API. Reads everything from environment
variables (loaded from the project's .env file). Nothing secret is
hardcoded here.
"""

import os
from astun_config import ROOT
from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

API_VERSION = "0.2.0"
SERVICE_NAME = "astun-mobile-api"

# The shared secret the phone must present as a Bearer token.
# Generate one with:
#   python -c "import secrets; print(secrets.token_urlsafe(32))"
API_TOKEN = os.getenv("ASTUN_API_TOKEN", "").strip()

# A short token is trivially guessable, so the server refuses to
# authenticate anything unless the token is long enough.
MIN_TOKEN_LENGTH = 32


def token_is_configured() -> bool:
    return len(API_TOKEN) >= MIN_TOKEN_LENGTH


# ---- Chat limits (Phase 2) ----

# Seconds the phone waits for a reply (queue wait + Gemini + tool calls)
# before the server gives up and returns 504.
CHAT_TIMEOUT_SECONDS = float(os.getenv("ASTUN_CHAT_TIMEOUT", "30"))

# Longest message accepted from the phone.
MAX_MESSAGE_CHARS = 4000

# Conversations are held in memory only (Phase 3 adds persistence).
# When the cap is hit, the least recently used conversation is dropped.
MAX_CONVERSATIONS = 20

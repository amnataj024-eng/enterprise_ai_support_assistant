"""Environment-driven configuration. Values are read lazily so the server can
start (and explain itself) even when the API key is missing."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

load_dotenv(BASE_DIR / ".env")

# Values that mean "the user has not put a real key in yet".
_PLACEHOLDER_KEYS = {"", "your_groq_api_key_here", "your-groq-api-key", "changeme"}

DEFAULT_MODEL = "llama-3.3-70b-versatile"


def get_api_key() -> str | None:
    """Return the Groq API key, or None if it is missing or still a placeholder."""
    key = (os.getenv("GROQ_API_KEY") or "").strip().strip('"').strip("'")
    return None if key.lower() in _PLACEHOLDER_KEYS else key


def get_model() -> str:
    return (os.getenv("GROQ_MODEL") or DEFAULT_MODEL).strip()


def get_timeout() -> float:
    try:
        return float(os.getenv("GROQ_TIMEOUT_SECONDS", "30"))
    except ValueError:
        return 30.0


def get_max_tokens() -> int:
    try:
        return int(os.getenv("GROQ_MAX_TOKENS", "1024"))
    except ValueError:
        return 1024

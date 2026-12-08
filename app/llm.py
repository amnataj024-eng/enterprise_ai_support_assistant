"""Thin wrapper around the Groq SDK that turns SDK failures into ChatError."""
from __future__ import annotations

import logging

import groq
from groq import Groq

from .config import get_api_key, get_max_tokens, get_model, get_timeout
from .errors import ChatError
from .prompts import SYSTEM_PROMPT
from .schemas import MAX_HISTORY_MESSAGES, HistoryMessage

logger = logging.getLogger("support_assistant.llm")


def _build_messages(message: str, history: list[HistoryMessage]) -> list[dict[str, str]]:
    cleaned = [
        {"role": m.role, "content": m.content.strip()}
        for m in history
        if m.content and m.content.strip()
    ]
    cleaned = cleaned[-MAX_HISTORY_MESSAGES:]
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        *cleaned,
        {"role": "user", "content": message},
    ]


def _retry_after(exc: groq.APIStatusError) -> str | None:
    try:
        value = exc.response.headers.get("retry-after")
    except Exception:  # pragma: no cover - defensive
        return None
    return value.strip() if value else None


def generate_reply(message: str, history: list[HistoryMessage]) -> tuple[str, str]:
    """Return (reply_text, model_name). Raises ChatError on any failure."""
    api_key = get_api_key()
    if not api_key:
        raise ChatError(
            503,
            "missing_api_key",
            "The assistant isn't configured yet. Add your GROQ_API_KEY to the .env "
            "file and restart the server.",
        )

    model = get_model()
    client = Groq(api_key=api_key, timeout=get_timeout(), max_retries=1)

    try:
        completion = client.chat.completions.create(
            model=model,
            messages=_build_messages(message, history),
            temperature=0.4,
            max_tokens=get_max_tokens(),
        )
    except (groq.AuthenticationError, groq.PermissionDeniedError):
        raise ChatError(
            401,
            "invalid_api_key",
            "The Groq API key was rejected. Check GROQ_API_KEY in your .env file "
            "and restart the server.",
        ) from None
    except groq.RateLimitError as exc:
        wait = _retry_after(exc)
        hint = f" Please try again in about {wait} seconds." if wait else " Please wait a moment and try again."
        raise ChatError(
            429,
            "rate_limited",
            "The AI service is receiving too many requests right now." + hint,
            headers={"Retry-After": wait} if wait else None,
        ) from None
    except groq.APITimeoutError:
        raise ChatError(
            504,
            "timeout",
            "The AI service took too long to respond. Please try again.",
        ) from None
    except groq.APIConnectionError:
        raise ChatError(
            503,
            "network_error",
            "Couldn't reach the AI service. Check the server's internet connection and try again.",
        ) from None
    except groq.NotFoundError:
        raise ChatError(
            502,
            "model_not_found",
            f"The model '{model}' isn't available. Check GROQ_MODEL in your .env file.",
        ) from None
    except groq.BadRequestError:
        raise ChatError(
            400,
            "bad_request",
            "The AI service couldn't process that request. Try a shorter message or start a new session.",
        ) from None
    except groq.APIStatusError as exc:
        logger.warning("Groq API returned status %s", exc.status_code)
        raise ChatError(
            502,
            "upstream_error",
            "The AI service had a problem. Please try again in a moment.",
        ) from None

    reply = ""
    if completion.choices:
        reply = (completion.choices[0].message.content or "").strip()
    if not reply:
        raise ChatError(
            502,
            "empty_response",
            "The assistant returned an empty answer. Please try rephrasing your question.",
        )
    return reply, model

"""Request/response models with validation."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

MAX_MESSAGE_CHARS = 4000
MAX_HISTORY_MESSAGES = 40  # 20 turns of context is plenty for support chats


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=12000)


class ChatRequest(BaseModel):
    message: str
    history: list[HistoryMessage] = Field(default_factory=list, max_length=200)

    @field_validator("message")
    @classmethod
    def _validate_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be empty. Type your question and try again.")
        if len(value) > MAX_MESSAGE_CHARS:
            raise ValueError(
                f"Message is too long ({len(value)} characters). "
                f"Please keep it under {MAX_MESSAGE_CHARS}."
            )
        return value


class ChatResponse(BaseModel):
    reply: str
    model: str

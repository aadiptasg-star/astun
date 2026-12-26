"""
schemas.py
Pydantic models for request and response bodies.
"""

from typing import Optional

from pydantic import BaseModel, Field, field_validator

from . import config


class HealthResponse(BaseModel):
    status: str


class StatusResponse(BaseModel):
    status: str
    service: str
    version: str
    server_time: str          # ISO 8601, server local time with UTC offset
    uptime_seconds: int
    gemini_key_configured: bool
    astun_core: str           # "loading" | "ready" | "failed"
    active_conversations: int


class ChatRequest(BaseModel):
    message: str = Field(max_length=config.MAX_MESSAGE_CHARS)
    # Omit to start a new conversation; the server returns the new id.
    conversation_id: Optional[str] = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$"
    )

    @field_validator("message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message must not be empty")
        return value


class ChatResponse(BaseModel):
    response: str
    conversation_id: str
    status: str
    # True when the server had no history for this id (new conversation,
    # or the server restarted since the client last used it).
    is_new_conversation: bool

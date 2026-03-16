from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ChatStatus(StrEnum):
    ANSWERED = "answered"
    NEEDS_CONTACT = "needs_contact"
    ESCALATED = "escalated"
    BLOCKED = "blocked"


class SessionCreateRequest(BaseModel):
    client_metadata: dict[str, Any] | None = None


class SessionCreateResponse(BaseModel):
    session_id: str


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=4000)
    customer_email: EmailStr | None = None
    client_metadata: dict[str, Any] | None = None


class ChatResponse(BaseModel):
    answer: str
    status: ChatStatus
    confidence: float = Field(ge=0.0, le=1.0)
    escalated: bool
    source_ids: list[str]


class SyncResponse(BaseModel):
    synced_documents: int
    embedded_chunks: int
    removed_documents: int


class HealthResponse(BaseModel):
    status: str
    database: str
    kb_last_sync_at: datetime | None = None


class ErrorResponse(BaseModel):
    detail: str


class OpenAIAnswerSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human: bool
    source_ids: list[str]
    reason: str


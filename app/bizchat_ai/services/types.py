from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class FAQRow:
    external_id: str
    category: str
    question: str
    answer: str
    keywords: list[str]
    source_url: str | None
    status: str
    updated_at: datetime | None
    content_hash: str


@dataclass(slots=True)
class RetrievalItem:
    source_id: str
    content: str
    score: float
    question: str
    answer: str
    source_url: str | None = None


@dataclass(slots=True)
class ModerationResult:
    flagged: bool
    reason: str = ""


@dataclass(slots=True)
class GeneratedAnswer:
    answer: str
    confidence: float
    needs_human: bool
    source_ids: list[str]
    reason: str


@dataclass(slots=True)
class SyncStats:
    synced_documents: int = 0
    embedded_chunks: int = 0
    removed_documents: int = 0
    updated_external_ids: set[str] = field(default_factory=set)

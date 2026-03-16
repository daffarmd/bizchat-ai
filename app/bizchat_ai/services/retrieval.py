from __future__ import annotations

import math
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from bizchat_ai.db.models import KBDocument, KBChunk
from bizchat_ai.services.types import RetrievalItem


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(left * right for left, right in zip(a, b))
    norm_a = math.sqrt(sum(value * value for value in a))
    norm_b = math.sqrt(sum(value * value for value in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class Retriever:
    def search(self, db: Session, query_embedding: list[float], limit: int = 5) -> list[RetrievalItem]:
        dialect_name = db.bind.dialect.name if db.bind is not None else ""
        if dialect_name == "postgresql":
            stmt = (
                select(
                    KBChunk,
                    KBDocument,
                    (1 - KBChunk.embedding.cosine_distance(query_embedding)).label("score"),
                )
                .join(KBDocument, KBChunk.document_id == KBDocument.id)
                .where(KBDocument.status == "active")
                .order_by(KBChunk.embedding.cosine_distance(query_embedding))
                .limit(limit)
            )
            rows = db.execute(stmt).all()
            return [
                RetrievalItem(
                    source_id=document.external_id,
                    content=chunk.content,
                    score=max(0.0, min(1.0, float(score))),
                    question=document.question,
                    answer=document.answer,
                    source_url=document.source_url,
                )
                for chunk, document, score in rows
            ]

        rows = (
            db.execute(
                select(KBChunk, KBDocument)
                .join(KBDocument, KBChunk.document_id == KBDocument.id)
                .where(KBDocument.status == "active")
            )
            .all()
        )
        scored: list[RetrievalItem] = []
        for chunk, document in rows:
            score = cosine_similarity(chunk.embedding, query_embedding)
            scored.append(
                RetrievalItem(
                    source_id=document.external_id,
                    content=chunk.content,
                    score=max(0.0, min(1.0, score)),
                    question=document.question,
                    answer=document.answer,
                    source_url=document.source_url,
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:limit]


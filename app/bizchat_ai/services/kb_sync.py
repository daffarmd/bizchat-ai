from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from bizchat_ai.core.config import Settings
from bizchat_ai.db.models import KBDocument, KBChunk
from bizchat_ai.services.google_sheets import GoogleSheetsFAQSource, build_kb_content
from bizchat_ai.services.openai_client import OpenAIService
from bizchat_ai.services.types import FAQRow, SyncStats


class KBSyncService:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        source: GoogleSheetsFAQSource,
        openai_service: OpenAIService,
    ) -> None:
        self.db = db
        self.settings = settings
        self.source = source
        self.openai_service = openai_service

    def sync(self) -> SyncStats:
        rows = self.source.fetch_rows()
        active_rows = [row for row in rows if row.status == "active"]
        stats = SyncStats()
        existing_documents = {
            document.external_id: document
            for document in self.db.scalars(select(KBDocument)).all()
        }
        active_ids = {row.external_id for row in active_rows}

        for external_id, document in existing_documents.items():
            if external_id not in active_ids:
                self.db.delete(document)
                stats.removed_documents += 1

        changed_rows: list[FAQRow] = []
        for row in active_rows:
            existing = existing_documents.get(row.external_id)
            if existing and existing.content_hash == row.content_hash and existing.status == "active":
                continue
            changed_rows.append(row)

        if changed_rows:
            contents = [build_kb_content(row) for row in changed_rows]
            embeddings = self.openai_service.embed_texts(contents)
            for row, content, embedding in zip(changed_rows, contents, embeddings, strict=True):
                self._upsert_row(row, content, embedding)
                stats.synced_documents += 1
                stats.embedded_chunks += 1
                stats.updated_external_ids.add(row.external_id)

        self.db.commit()
        return stats

    def _upsert_row(self, row: FAQRow, content: str, embedding: list[float]) -> None:
        document = self.db.scalar(select(KBDocument).where(KBDocument.external_id == row.external_id))
        if document is None:
            document = KBDocument(
                external_id=row.external_id,
                category=row.category,
                question=row.question,
                answer=row.answer,
                keywords=row.keywords,
                source_url=row.source_url,
                status="active",
                source_updated_at=row.updated_at,
                content_hash=row.content_hash,
            )
            self.db.add(document)
            self.db.flush()
        else:
            document.category = row.category
            document.question = row.question
            document.answer = row.answer
            document.keywords = row.keywords
            document.source_url = row.source_url
            document.status = "active"
            document.source_updated_at = row.updated_at
            document.content_hash = row.content_hash
            document.chunks.clear()
            self.db.flush()

        chunk = KBChunk(
            document_id=document.id,
            chunk_index=0,
            content=content,
            embedding=embedding,
            embedding_model=self.settings.openai_embedding_model,
            content_hash=row.content_hash,
        )
        document.chunks.append(chunk)


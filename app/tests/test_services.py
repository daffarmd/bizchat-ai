from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from alembic import command
from alembic.config import Config
from bizchat_ai.core.config import Settings
from bizchat_ai.db.base import Base
from bizchat_ai.db.models import KBDocument
from bizchat_ai.services.google_sheets import compute_row_hash, parse_sheet_rows
from bizchat_ai.services.kb_sync import KBSyncService
from bizchat_ai.services.mailer import SMTPMailer
from bizchat_ai.services.retrieval import Retriever
from tests.helpers import FakeOpenAIService, FakeSheetsSource


def build_settings(database_url: str) -> Settings:
    return Settings(
        database_url=database_url,
        openai_api_key="test",
        support_email="support@example.com",
        smtp_from_email="bot@example.com",
        disable_scheduler=True,
        disable_startup_sync=True,
    )


def test_parse_sheet_rows_and_hash() -> None:
    values = [
        ["id", "category", "question", "answer", "keywords", "source_url", "status", "updated_at"],
        ["faq-1", "shipping", "Berapa lama?", "2 hari", "shipping, pengiriman", "https://example.com", "active", "2026-03-16T10:00:00Z"],
    ]
    rows = parse_sheet_rows(values)

    assert len(rows) == 1
    assert rows[0].keywords == ["shipping", "pengiriman"]
    assert rows[0].status == "active"
    assert rows[0].updated_at is not None
    assert rows[0].content_hash == compute_row_hash(
        {
            "answer": "2 hari",
            "category": "shipping",
            "id": "faq-1",
            "keywords": "shipping, pengiriman",
            "question": "Berapa lama?",
            "source_url": "https://example.com",
            "status": "active",
            "updated_at": "2026-03-16T10:00:00Z",
        }
    )


def test_kb_sync_only_reembeds_changed_rows(tmp_path: Path, faq_rows) -> None:
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'sync.db').as_posix()}"
    settings = build_settings(database_url)
    engine = create_engine(database_url, future=True)
    Base.metadata.create_all(engine)
    openai = FakeOpenAIService()
    source = FakeSheetsSource(list(faq_rows))

    with Session(engine) as db:
        KBSyncService(db, settings, source, openai).sync()

    assert len(openai.embed_calls) == 1
    assert len(openai.embed_calls[0]) == 2

    updated_rows = list(faq_rows)
    updated_rows[0] = replace(updated_rows[0], answer="3 hari", content_hash="shipping-v2")
    source.rows = updated_rows

    with Session(engine) as db:
        stats = KBSyncService(db, settings, source, openai).sync()
        documents = db.query(KBDocument).all()

    assert stats.synced_documents == 1
    assert len(openai.embed_calls) == 2
    assert len(openai.embed_calls[1]) == 1
    assert len(documents) == 2
    assert {document.external_id for document in documents} == {"faq-shipping", "faq-return"}


def test_retriever_ranks_by_similarity(tmp_path: Path, faq_rows) -> None:
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'retrieval.db').as_posix()}"
    engine = create_engine(database_url, future=True)
    Base.metadata.create_all(engine)
    settings = build_settings(database_url)
    openai = FakeOpenAIService()

    with Session(engine) as db:
        KBSyncService(db, settings, FakeSheetsSource(list(faq_rows)), openai).sync()
        results = Retriever().search(db, [1.0, 0.0, 0.0], limit=2)

    assert results[0].source_id == "faq-shipping"
    assert results[0].score >= results[1].score


def test_mailer_builds_payload() -> None:
    settings = Settings(
        database_url="sqlite+pysqlite:///ignored.db",
        smtp_from_email="bot@example.com",
        support_email="support@example.com",
    )
    message = SMTPMailer(settings).build_handoff_message(
        customer_email="customer@example.com",
        session_id="session-1",
        reason="retrieval_low_score",
        payload={"customer_message": "Pertanyaan baru"},
    )

    assert message["To"] == "support@example.com"
    assert "session-1" in message["Subject"]
    assert "Pertanyaan baru" in message.get_content()


def test_alembic_upgrade_head_sqlite(tmp_path: Path) -> None:
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'alembic.db').as_posix()}"
    config = Config("alembic.ini")
    config.set_main_option("script_location", "alembic")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")

    engine = create_engine(database_url, future=True)
    tables = set(inspect(engine).get_table_names())
    assert {"chat_sessions", "chat_messages", "kb_documents", "kb_chunks", "handoff_events"} <= tables

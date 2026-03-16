from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bizchat_ai.app import create_app
from bizchat_ai.core.config import get_settings
from bizchat_ai.db.base import Base
from bizchat_ai.db.session import get_engine, reset_session_state
from bizchat_ai.services.retrieval import Retriever
from bizchat_ai.services.types import FAQRow
from tests.helpers import FakeMailer, FakeOpenAIService, FakeSheetsSource


@pytest.fixture
def faq_rows() -> list[FAQRow]:
    return [
        FAQRow(
            external_id="faq-shipping",
            category="shipping",
            question="Berapa lama pengiriman?",
            answer="Pengiriman membutuhkan 2-3 hari kerja.",
            keywords=["pengiriman", "shipping"],
            source_url="https://example.com/shipping",
            status="active",
            updated_at=None,
            content_hash="shipping-v1",
        ),
        FAQRow(
            external_id="faq-return",
            category="return",
            question="Bagaimana proses retur?",
            answer="Retur dapat diajukan dalam 7 hari setelah barang diterima.",
            keywords=["retur", "return"],
            source_url="https://example.com/return",
            status="active",
            updated_at=None,
            content_hash="return-v1",
        ),
    ]


@pytest.fixture
def app_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    database_path = tmp_path / "test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{database_path.as_posix()}")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("INTERNAL_API_TOKEN", "test-token")
    monkeypatch.setenv("DISABLE_SCHEDULER", "true")
    monkeypatch.setenv("DISABLE_STARTUP_SYNC", "true")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "bot@example.com")
    monkeypatch.setenv("SUPPORT_EMAIL", "support@example.com")
    get_settings.cache_clear()
    reset_session_state()

    app = create_app()
    settings = get_settings()
    Base.metadata.create_all(get_engine(settings))

    fake_openai = FakeOpenAIService()
    fake_source = FakeSheetsSource()
    fake_mailer = FakeMailer()

    with TestClient(app) as client:
        app.state.openai_service = fake_openai
        app.state.sheets_source = fake_source
        app.state.mailer = fake_mailer
        app.state.retriever = Retriever()
        yield {
            "client": client,
            "app": app,
            "openai": fake_openai,
            "source": fake_source,
            "mailer": fake_mailer,
            "settings": settings,
        }

    get_settings.cache_clear()
    reset_session_state()

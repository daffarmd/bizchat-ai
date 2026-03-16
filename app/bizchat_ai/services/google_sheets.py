from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

from google.oauth2 import service_account
from googleapiclient.discovery import build

from bizchat_ai.core.config import Settings
from bizchat_ai.services.types import FAQRow

REQUIRED_COLUMNS = {
    "id",
    "category",
    "question",
    "answer",
    "keywords",
    "source_url",
    "status",
    "updated_at",
}
SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


def parse_datetime(value: str) -> datetime | None:
    raw = value.strip()
    if not raw:
        return None
    normalized = raw.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def split_keywords(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def compute_row_hash(payload: dict[str, str]) -> str:
    raw = "|".join(payload[key].strip() for key in sorted(payload))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_kb_content(row: FAQRow) -> str:
    keywords = ", ".join(row.keywords) if row.keywords else "-"
    return "\n".join(
        [
            f"Kategori: {row.category}",
            f"Pertanyaan: {row.question}",
            f"Jawaban: {row.answer}",
            f"Kata kunci: {keywords}",
            f"Sumber: {row.source_url or '-'}",
        ]
    )


def parse_sheet_rows(values: list[list[str]]) -> list[FAQRow]:
    if not values:
        return []

    headers = [header.strip() for header in values[0]]
    missing = REQUIRED_COLUMNS - set(headers)
    if missing:
        raise ValueError(f"Missing Google Sheets columns: {', '.join(sorted(missing))}")

    positions = {header: idx for idx, header in enumerate(headers)}
    rows: list[FAQRow] = []
    for raw_row in values[1:]:
        if not any(cell.strip() for cell in raw_row):
            continue

        def value_for(column: str) -> str:
            index = positions[column]
            return raw_row[index].strip() if index < len(raw_row) else ""

        payload = {
            "answer": value_for("answer"),
            "category": value_for("category"),
            "id": value_for("id"),
            "keywords": value_for("keywords"),
            "question": value_for("question"),
            "source_url": value_for("source_url"),
            "status": value_for("status"),
            "updated_at": value_for("updated_at"),
        }
        if not payload["id"] or not payload["question"] or not payload["answer"] or not payload["category"]:
            continue

        rows.append(
            FAQRow(
                external_id=payload["id"],
                category=payload["category"],
                question=payload["question"],
                answer=payload["answer"],
                keywords=split_keywords(payload["keywords"]),
                source_url=payload["source_url"] or None,
                status=(payload["status"] or "inactive").lower(),
                updated_at=parse_datetime(payload["updated_at"]),
                content_hash=compute_row_hash(payload),
            )
        )

    return rows


class GoogleSheetsFAQSource:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def fetch_rows(self) -> list[FAQRow]:
        if not self.settings.google_sheets_enabled:
            raise RuntimeError("Google Sheets is not configured")

        credential_path = Path(self.settings.google_service_account_file)
        if not credential_path.exists():
            raise FileNotFoundError(f"Google service account file not found: {credential_path}")

        credentials = service_account.Credentials.from_service_account_file(
            str(credential_path),
            scopes=SCOPES,
        )
        service = build("sheets", "v4", credentials=credentials, cache_discovery=False)
        result = (
            service.spreadsheets()
            .values()
            .get(
                spreadsheetId=self.settings.google_sheets_spreadsheet_id,
                range=f"{self.settings.google_sheets_tab}!A:Z",
            )
            .execute()
        )
        values = result.get("values", [])
        return parse_sheet_rows(values)


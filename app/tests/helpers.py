from __future__ import annotations

from bizchat_ai.services.types import FAQRow, GeneratedAnswer, ModerationResult


class FakeOpenAIService:
    def __init__(self) -> None:
        self.embed_calls: list[list[str]] = []

    def moderate(self, text: str) -> ModerationResult:
        flagged = "bom" in text.lower() or "bomb" in text.lower()
        return ModerationResult(flagged=flagged, reason="violence" if flagged else "")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.embed_calls.append(list(texts))
        return [self._vector_for_text(text) for text in texts]

    def generate_grounded_answer(
        self,
        question: str,
        history: list[tuple[str, str]],
        context_items,
        user_id: str,
    ) -> GeneratedAnswer:
        lowered = question.lower()
        if "pengiriman" in lowered:
            source_id = context_items[0].source_id if context_items else ""
            return GeneratedAnswer(
                answer="Pengiriman membutuhkan 2-3 hari kerja.",
                confidence=0.91,
                needs_human=False,
                source_ids=[source_id],
                reason="grounded",
            )
        if "retur" in lowered:
            source_id = context_items[0].source_id if context_items else ""
            return GeneratedAnswer(
                answer="Retur dapat diajukan dalam 7 hari setelah barang diterima.",
                confidence=0.88,
                needs_human=False,
                source_ids=[source_id],
                reason="grounded",
            )
        return GeneratedAnswer(
            answer="Saya perlu bantuan manusia untuk pertanyaan ini.",
            confidence=0.25,
            needs_human=True,
            source_ids=[],
            reason="out_of_scope",
        )

    @staticmethod
    def _vector_for_text(text: str) -> list[float]:
        lowered = text.lower()
        if "pengiriman" in lowered or "shipping" in lowered:
            return [1.0, 0.0, 0.0]
        if "retur" in lowered or "return" in lowered:
            return [0.0, 1.0, 0.0]
        return [0.0, 0.0, 1.0]


class FakeSheetsSource:
    def __init__(self, rows: list[FAQRow] | None = None) -> None:
        self.rows = rows or []

    def fetch_rows(self) -> list[FAQRow]:
        return list(self.rows)


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send_handoff_message(self, **kwargs) -> bool:
        self.sent.append(kwargs)
        return True

from __future__ import annotations

import logging
from collections.abc import Sequence

from openai import OpenAI

from bizchat_ai.core.config import Settings
from bizchat_ai.schemas.api import OpenAIAnswerSchema
from bizchat_ai.services.prompts import GROUNDING_INSTRUCTIONS, build_response_input
from bizchat_ai.services.types import GeneratedAnswer, ModerationResult, RetrievalItem

logger = logging.getLogger(__name__)


class OpenAIService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = OpenAI(api_key=settings.openai_api_key) if settings.openai_enabled else None

    def _require_client(self) -> OpenAI:
        if self.client is None:
            raise RuntimeError("OpenAI is not configured")
        return self.client

    def moderate(self, text: str) -> ModerationResult:
        client = self._require_client()
        response = client.moderations.create(
            model=self.settings.openai_moderation_model,
            input=text,
        )
        result = response.results[0]
        categories = []
        if hasattr(result, "categories") and result.categories is not None:
            categories = [
                name
                for name, flagged in result.categories.model_dump().items()
                if isinstance(flagged, bool) and flagged
            ]
        return ModerationResult(flagged=result.flagged, reason=", ".join(categories))

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        client = self._require_client()
        response = client.embeddings.create(
            model=self.settings.openai_embedding_model,
            input=list(texts),
        )
        return [item.embedding for item in response.data]

    def generate_grounded_answer(
        self,
        question: str,
        history: Sequence[tuple[str, str]],
        context_items: Sequence[RetrievalItem],
        user_id: str,
    ) -> GeneratedAnswer:
        client = self._require_client()
        response = client.responses.parse(
            model=self.settings.openai_chat_model,
            instructions=GROUNDING_INSTRUCTIONS,
            input=build_response_input(question, history, context_items),
            text_format=OpenAIAnswerSchema,
            temperature=0.1,
            max_output_tokens=400,
            reasoning={"effort": "low"},
            user=user_id,
            verbosity="low",
        )
        parsed = response.output_parsed
        if parsed is None:
            logger.warning("Model returned no parsed output for user %s", user_id)
            return GeneratedAnswer(
                answer="Maaf, saya belum bisa menjawab pertanyaan ini dengan aman.",
                confidence=0.0,
                needs_human=True,
                source_ids=[],
                reason="missing_structured_output",
            )

        return GeneratedAnswer(
            answer=parsed.answer,
            confidence=parsed.confidence,
            needs_human=parsed.needs_human,
            source_ids=parsed.source_ids,
            reason=parsed.reason,
        )


from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from bizchat_ai.core.config import Settings
from bizchat_ai.db.models import ChatMessage, ChatSession, HandoffEvent
from bizchat_ai.schemas.api import ChatResponse, ChatStatus
from bizchat_ai.services.mailer import SMTPMailer
from bizchat_ai.services.openai_client import OpenAIService
from bizchat_ai.services.retrieval import Retriever


class SessionNotFoundError(Exception):
    pass


class ChatService:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        openai_service: OpenAIService,
        retriever: Retriever,
        mailer: SMTPMailer,
    ) -> None:
        self.db = db
        self.settings = settings
        self.openai_service = openai_service
        self.retriever = retriever
        self.mailer = mailer

    def create_session(
        self,
        *,
        client_ip: str | None,
        user_agent: str | None,
        client_metadata: dict[str, Any] | None,
    ) -> ChatSession:
        session = ChatSession(
            client_ip=client_ip,
            user_agent=user_agent,
            client_metadata=client_metadata,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def process_message(
        self,
        *,
        session_id: str,
        message: str,
        customer_email: str | None,
        client_ip: str | None,
        user_agent: str | None,
        client_metadata: dict[str, Any] | None,
    ) -> ChatResponse:
        session = self.db.get(ChatSession, session_id)
        if session is None:
            raise SessionNotFoundError(session_id)

        session.client_ip = client_ip or session.client_ip
        session.user_agent = user_agent or session.user_agent
        if customer_email:
            session.customer_email = customer_email
        if client_metadata:
            session.client_metadata = {**(session.client_metadata or {}), **client_metadata}

        user_message = self._persist_message(session.id, "user", message)
        self.db.commit()

        moderation = self.openai_service.moderate(message)
        if moderation.flagged:
            return self._handle_handoff(
                session=session,
                user_message=user_message,
                reason="moderation_blocked",
                answer_no_email="Pesan ini tidak bisa saya proses otomatis. Mohon kirim email Anda agar tim kami dapat membantu lebih lanjut.",
                answer_with_email="Pesan ini tidak bisa saya proses otomatis. Tim kami akan menindaklanjuti lewat email.",
                final_status=ChatStatus.BLOCKED,
                payload={"moderation_reason": moderation.reason or "flagged"},
            )

        query_embedding = self.openai_service.embed_texts([message])[0]
        retrieval_items = self.retriever.search(self.db, query_embedding, limit=5)
        top_score = retrieval_items[0].score if retrieval_items else 0.0
        if not retrieval_items or top_score < self.settings.retrieval_min_score:
            return self._handle_handoff(
                session=session,
                user_message=user_message,
                reason="retrieval_low_score",
                answer_no_email="Saya belum punya jawaban yang cukup yakin. Mohon kirim email Anda agar tim kami bisa membantu.",
                answer_with_email="Saya belum punya jawaban yang cukup yakin. Tim kami akan membantu Anda lewat email.",
                final_status=ChatStatus.ESCALATED,
                payload={"top_score": top_score},
            )

        history = self._load_history(session.id)
        generated = self.openai_service.generate_grounded_answer(
            question=message,
            history=history,
            context_items=retrieval_items,
            user_id=session.id,
        )
        allowed_sources = {item.source_id for item in retrieval_items}
        source_ids = [source_id for source_id in generated.source_ids if source_id in allowed_sources]

        if generated.needs_human or generated.confidence < self.settings.answer_min_confidence or not source_ids:
            return self._handle_handoff(
                session=session,
                user_message=user_message,
                reason=generated.reason or "low_confidence",
                answer_no_email="Saya perlu email Anda agar tim kami bisa menindaklanjuti pertanyaan ini.",
                answer_with_email="Pertanyaan ini akan saya teruskan ke tim kami melalui email.",
                final_status=ChatStatus.ESCALATED,
                payload={
                    "model_confidence": generated.confidence,
                    "model_reason": generated.reason,
                    "candidate_source_ids": [item.source_id for item in retrieval_items],
                },
            )

        assistant_message = self._persist_message(
            session.id,
            "assistant",
            generated.answer,
            status=ChatStatus.ANSWERED.value,
            confidence=generated.confidence,
            source_ids=source_ids,
        )
        self.db.commit()
        return ChatResponse(
            answer=assistant_message.content,
            status=ChatStatus.ANSWERED,
            confidence=generated.confidence,
            escalated=False,
            source_ids=source_ids,
        )

    def _load_history(self, session_id: str) -> list[tuple[str, str]]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(self.settings.max_chat_history_messages)
        )
        messages = list(self.db.scalars(stmt))
        messages.reverse()
        return [(message.role, message.content) for message in messages]

    def _persist_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        status: str | None = None,
        confidence: float | None = None,
        source_ids: list[str] | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            session_id=session_id,
            role=role,
            content=content,
            status=status,
            confidence=confidence,
            source_ids=source_ids,
        )
        self.db.add(message)
        self.db.flush()
        return message

    def _handle_handoff(
        self,
        *,
        session: ChatSession,
        user_message: ChatMessage,
        reason: str,
        answer_no_email: str,
        answer_with_email: str,
        final_status: ChatStatus,
        payload: dict[str, Any],
    ) -> ChatResponse:
        if not session.customer_email:
            assistant_message = self._persist_message(
                session.id,
                "assistant",
                answer_no_email,
                status=ChatStatus.NEEDS_CONTACT.value,
                confidence=0.0,
                source_ids=[],
            )
            self.db.commit()
            return ChatResponse(
                answer=assistant_message.content,
                status=ChatStatus.NEEDS_CONTACT,
                confidence=0.0,
                escalated=False,
                source_ids=[],
            )

        conversation_excerpt = self._load_history(session.id)
        event_payload = {
            **payload,
            "conversation_excerpt": conversation_excerpt,
            "customer_message": user_message.content,
        }
        event = HandoffEvent(
            session_id=session.id,
            message_id=user_message.id,
            customer_email=session.customer_email,
            reason=reason,
            payload=event_payload,
            status="queued",
        )
        self.db.add(event)
        assistant_message = self._persist_message(
            session.id,
            "assistant",
            answer_with_email,
            status=final_status.value,
            confidence=0.0,
            source_ids=[],
        )
        self.db.commit()

        sent = self.mailer.send_handoff_message(
            customer_email=session.customer_email,
            session_id=session.id,
            reason=reason,
            payload=event_payload,
        )
        event.status = "sent" if sent else "failed"
        event.sent_at = datetime.now(timezone.utc) if sent else None
        self.db.commit()
        return ChatResponse(
            answer=assistant_message.content,
            status=final_status,
            confidence=0.0,
            escalated=True,
            source_ids=[],
        )


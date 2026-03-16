from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from bizchat_ai.db.session import get_db
from bizchat_ai.schemas.api import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    SessionCreateRequest,
    SessionCreateResponse,
    SyncResponse,
)
from bizchat_ai.services.chat import ChatService, SessionNotFoundError
from bizchat_ai.services.kb_sync import KBSyncService

router = APIRouter()


def build_chat_service(request: Request, db: Session) -> ChatService:
    return ChatService(
        db=db,
        settings=request.app.state.settings,
        openai_service=request.app.state.openai_service,
        retriever=request.app.state.retriever,
        mailer=request.app.state.mailer,
    )


def build_sync_service(request: Request, db: Session) -> KBSyncService:
    return KBSyncService(
        db=db,
        settings=request.app.state.settings,
        source=request.app.state.sheets_source,
        openai_service=request.app.state.openai_service,
    )


@router.post("/api/v1/sessions", response_model=SessionCreateResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> SessionCreateResponse:
    service = build_chat_service(request, db)
    session = service.create_session(
        client_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        client_metadata=payload.client_metadata,
    )
    return SessionCreateResponse(session_id=session.id)


@router.post("/api/v1/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ChatResponse:
    service = build_chat_service(request, db)
    try:
        return service.process_message(
            session_id=payload.session_id,
            message=payload.message,
            customer_email=payload.customer_email,
            client_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            client_metadata=payload.client_metadata,
        )
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Session not found: {exc}") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/internal/kb/sync", response_model=SyncResponse)
def sync_kb(
    request: Request,
    db: Session = Depends(get_db),
    x_internal_token: str = Header(alias="X-Internal-Token"),
) -> SyncResponse:
    if x_internal_token != request.app.state.settings.internal_api_token:
        raise HTTPException(status_code=401, detail="Invalid internal token")
    service = build_sync_service(request, db)
    try:
        stats = service.sync()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    request.app.state.kb_last_sync_at = datetime.now(timezone.utc)
    return SyncResponse(
        synced_documents=stats.synced_documents,
        embedded_chunks=stats.embedded_chunks,
        removed_documents=stats.removed_documents,
    )


@router.get("/healthz", response_model=HealthResponse)
def healthz(
    request: Request,
    db: Session = Depends(get_db),
) -> HealthResponse:
    try:
        db.execute(text("SELECT 1"))
        database_state = "ok"
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database check failed: {exc}") from exc

    return HealthResponse(
        status="ok",
        database=database_state,
        kb_last_sync_at=request.app.state.kb_last_sync_at,
    )


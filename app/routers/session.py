"""
routers/session.py

Session management endpoints.

POST /sessions           → Create a new session (picks doc type)
GET  /sessions/{id}      → Get full session state
GET  /doc-types          → List available document types
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.models.session import (
    CreateSessionRequest,
    CreateSessionResponse,
    GetSessionResponse,
    MessageRole,
    Session,
    SessionStatus,
)
from app.services.config_loader import ConfigLoader, get_config_loader
from app.services.conversation import ConversationEngine
from app.services.llm_client import LLMClient, get_llm_client
from app.services.session_store import SessionStore, get_session_store

router = APIRouter(tags=["Sessions"])


@router.post(
    "/sessions",
    response_model=CreateSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new document session",
    description=(
        "Creates a new conversation session for the specified document type. "
        "Returns the session ID and the first question to ask the user."
    ),
)
async def create_session(
    request: CreateSessionRequest,
    config_loader: ConfigLoader = Depends(get_config_loader),
    store: SessionStore = Depends(get_session_store),
    llm_client: LLMClient = Depends(get_llm_client),
) -> CreateSessionResponse:

    if not config_loader.is_valid_doc_type(request.doc_type):
        available = [d["doc_type"] for d in config_loader.list_available()]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unknown doc_type '{request.doc_type}'. "
                f"Available types: {available}"
            ),
        )

    config = config_loader.get(request.doc_type)

    # Create session
    session = Session(doc_type=request.doc_type)

    # Build and store opening message
    engine = ConversationEngine(llm_client)
    opening = engine.build_opening_message(config)
    session.add_message(MessageRole.ASSISTANT, opening, config.fields[0].id)

    await store.create(session)

    return CreateSessionResponse(
        session_id=session.id,
        doc_type=session.doc_type,
        label=config.label,
        total_fields=len(config.fields),
        first_question=opening,
        status=session.status,
    )


@router.get(
    "/sessions/{session_id}",
    response_model=GetSessionResponse,
    summary="Get session state",
)
async def get_session(
    session_id: str,
    config_loader: ConfigLoader = Depends(get_config_loader),
    store: SessionStore = Depends(get_session_store),
) -> GetSessionResponse:

    session = await store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")

    config = config_loader.get(session.doc_type)
    total = len(config.fields)
    current = session.current_field_index

    return GetSessionResponse(
        session_id=session.id,
        doc_type=session.doc_type,
        status=session.status,
        progress={
            "current_field": current,
            "total_fields": total,
            "pct_complete": round((current / total) * 100),
            "fields_collected": list(session.collected_data.keys()),
        },
        collected_data=session.collected_data,
        messages=session.messages,
        guardrail_log=session.guardrail_log,
        generated_document=session.generated_document,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.get(
    "/doc-types",
    summary="List available document types",
    description="Returns all document types loaded from the config directory.",
)
async def list_doc_types(
    config_loader: ConfigLoader = Depends(get_config_loader),
) -> dict:
    return {
        "available_doc_types": config_loader.list_available(),
        "note": "To add a new document type, drop a .json config in app/config/ and a .j2 template in app/templates/. No code changes required.",
    }

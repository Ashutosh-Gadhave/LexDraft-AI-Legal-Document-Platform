"""
routers/conversation.py

POST /sessions/{session_id}/message

Receives one user message, runs it through the conversation engine
(which includes guardrails + LLM extraction), updates session state,
and returns the next question or completion notification.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.models.session import (
    MessageRole,
    SendMessageRequest,
    SendMessageResponse,
    SessionStatus,
)
from app.services.config_loader import ConfigLoader, get_config_loader
from app.services.conversation import ConversationEngine
from app.services.llm_client import LLMClient, get_llm_client
from app.services.session_store import SessionStore, get_session_store

router = APIRouter(tags=["Conversation"])


@router.post(
    "/sessions/{session_id}/message",
    response_model=SendMessageResponse,
    summary="Send a user message",
    description=(
        "Sends the user's answer to the current question. "
        "The engine validates the input, extracts the field value, and returns the next question. "
        "If guardrails fire, returns the guardrail response instead of advancing."
    ),
)
async def send_message(
    session_id: str,
    request: SendMessageRequest,
    config_loader: ConfigLoader = Depends(get_config_loader),
    store: SessionStore = Depends(get_session_store),
    llm_client: LLMClient = Depends(get_llm_client),
) -> SendMessageResponse:

    session = await store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")

    if session.status in (SessionStatus.DOCUMENT_GENERATED,):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document has already been generated for this session. Start a new session.",
        )

    if session.status == SessionStatus.COMPLETE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "All fields have been collected. "
                "Call POST /sessions/{session_id}/generate to produce the document."
            ),
        )

    config = config_loader.get(session.doc_type)
    engine = ConversationEngine(llm_client)

    turn = engine.process_message(
        session=session,
        user_input=request.message,
        config=config,
    )

    # Persist updated session
    await store.save(session)

    total = len(config.fields)
    current = session.current_field_index
    pct = round((min(current, total) / total) * 100)

    next_field_id = turn.next_field.id if turn.next_field else None

    return SendMessageResponse(
        session_id=session.id,
        status=session.status,
        field_just_collected=turn.field_just_collected,
        next_question=turn.reply,
        next_field_id=next_field_id,
        progress={
            "current_field": current,
            "total_fields": total,
            "pct_complete": pct,
        },
        guardrail_triggered=turn.guardrail_event.value if turn.guardrail_event else None,
    )

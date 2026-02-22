"""
models/session.py — Pydantic models for conversation sessions.

A Session is the core state object that tracks:
  - which document type is being collected
  - which field we are currently on
  - all collected field data so far
  - the full conversation message history
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ─────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────

class SessionStatus(str, Enum):
    ACTIVE = "active"          # Conversation in progress
    AWAITING_CLARIFICATION = "awaiting_clarification"  # Vague answer — waiting for retry
    COMPLETE = "complete"      # All fields collected
    DOCUMENT_GENERATED = "document_generated"  # Document has been produced
    ERROR = "error"


class MessageRole(str, Enum):
    SYSTEM = "system"
    ASSISTANT = "assistant"
    USER = "user"


class GuardrailEvent(str, Enum):
    INJECTION_BLOCKED = "injection_blocked"
    ADVICE_DEFLECTED = "advice_deflected"
    VAGUE_CLARIFICATION = "vague_clarification_requested"
    CONTRADICTION_FLAGGED = "contradiction_flagged"
    VALIDATION_FAILED = "validation_failed"


# ─────────────────────────────────────────────
# Sub-models
# ─────────────────────────────────────────────

class Message(BaseModel):
    role: MessageRole
    content: str
    field_id: str | None = None          # Which field this message relates to
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GuardrailLog(BaseModel):
    event: GuardrailEvent
    field_id: str | None = None
    user_input: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ─────────────────────────────────────────────
# Core Session model
# ─────────────────────────────────────────────

class Session(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    doc_type: str                                   # e.g. "will", "nda"
    status: SessionStatus = SessionStatus.ACTIVE
    current_field_index: int = 0                    # Index into config.fields[]
    collected_data: dict[str, Any] = Field(default_factory=dict)
    messages: list[Message] = Field(default_factory=list)
    guardrail_log: list[GuardrailLog] = Field(default_factory=list)
    generated_document: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def add_message(self, role: MessageRole, content: str, field_id: str | None = None) -> None:
        self.messages.append(Message(role=role, content=content, field_id=field_id))
        self.updated_at = datetime.now(timezone.utc)

    def log_guardrail(self, event: GuardrailEvent, field_id: str | None = None, user_input: str | None = None) -> None:
        self.guardrail_log.append(GuardrailLog(event=event, field_id=field_id, user_input=user_input))

    def record_field(self, field_id: str, value: Any) -> None:
        self.collected_data[field_id] = value
        self.updated_at = datetime.now(timezone.utc)

    def advance_field(self, total_fields: int) -> bool:
        """Move to next field. Returns True if there are more fields, False if complete."""
        self.current_field_index += 1
        if self.current_field_index >= total_fields:
            self.status = SessionStatus.COMPLETE
            return False
        return True


# ─────────────────────────────────────────────
# Request / Response schemas (API layer)
# ─────────────────────────────────────────────

class CreateSessionRequest(BaseModel):
    doc_type: str = Field(..., examples=["will"], description="Document type key matching a config file")


class CreateSessionResponse(BaseModel):
    session_id: str
    doc_type: str
    label: str
    total_fields: int
    first_question: str
    status: SessionStatus


class SendMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000, description="User's answer to the current question")


class SendMessageResponse(BaseModel):
    session_id: str
    status: SessionStatus
    field_just_collected: str | None = None    # field_id that was just saved
    next_question: str | None = None           # None when all fields collected
    next_field_id: str | None = None
    progress: dict                             # {"current": 3, "total": 10, "pct": 30}
    guardrail_triggered: str | None = None     # Human-readable guardrail event if any


class GetSessionResponse(BaseModel):
    session_id: str
    doc_type: str
    status: SessionStatus
    progress: dict
    collected_data: dict[str, Any]
    messages: list[Message]
    guardrail_log: list[GuardrailLog]
    generated_document: str | None = None
    created_at: datetime
    updated_at: datetime


class GenerateDocumentResponse(BaseModel):
    session_id: str
    doc_type: str
    document_text: str
    validation_passed: bool
    validation_notes: list[str]
    generated_at: datetime

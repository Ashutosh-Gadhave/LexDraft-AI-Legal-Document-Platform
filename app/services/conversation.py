"""
services/conversation.py

The Conversation Engine — a field-by-field state machine that drives
the Q&A session for collecting document data.

State machine transitions:
  ACTIVE → (all fields collected) → COMPLETE
  ACTIVE → (guardrail triggered, clarify) → AWAITING_CLARIFICATION
  AWAITING_CLARIFICATION → (valid answer) → ACTIVE / COMPLETE
  COMPLETE → (generate called) → DOCUMENT_GENERATED

The engine does NOT store state — it operates on a Session object
passed in by the router. Persistence is handled by the SessionStore.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.models.session import (
    GuardrailEvent,
    Message,
    MessageRole,
    Session,
    SessionStatus,
)
from app.services.config_loader import DocTypeConfig, FieldConfig
from app.services.guardrails import GuardrailResult, run_input_guardrails
from app.services.llm_client import LLMClient


@dataclass
class ConversationTurn:
    """Result of processing one user message."""
    field_just_collected: str | None       # field_id saved this turn (None if guardrail blocked)
    reply: str                             # Message to send back to the user
    next_field: FieldConfig | None         # None = session complete
    guardrail_event: GuardrailEvent | None # Set if a guardrail fired
    session_complete: bool = False


class ConversationEngine:
    """
    Processes one user message per call and returns a ConversationTurn.
    Stateless — state lives in the Session object.
    """

    def __init__(self, llm_client: LLMClient) -> None:
        self._llm = llm_client

    def build_opening_message(self, config: DocTypeConfig) -> str:
        """Returns the first message sent to the user at session start."""
        first_field = config.fields[0]
        total = len(config.fields)
        return (
            f"Welcome. I'll help you prepare a draft {config.label}.\n\n"
            f"I'll ask you {total} questions to collect the necessary information. "
            "Please answer each question as accurately as possible.\n\n"
            "I cannot provide legal advice. "
            "Once the document is generated, please have it reviewed by a qualified solicitor "
            "before signing.\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"Question 1 of {total}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{first_field.question}"
        )

    def process_message(
        self,
        session: Session,
        user_input: str,
        config: DocTypeConfig,
    ) -> ConversationTurn:
        """
        Process one user message and advance the session state.

        Steps:
          1. Identify the current field
          2. Run all input guardrails
          3. If guardrails fail → return guardrail reply, don't advance
          4. Extract clean value via LLM
          5. Save to session
          6. Advance to next field or mark complete
        """
        # ── Identify current field ─────────────────────────────────
        idx = session.current_field_index
        current_field = config.get_field_at(idx)

        if current_field is None:
            # Session is already complete — shouldn't happen in normal flow
            return ConversationTurn(
                field_just_collected=None,
                reply="All information has already been collected. You can now generate your document.",
                next_field=None,
                guardrail_event=None,
                session_complete=True,
            )

        # ── Run guardrails ─────────────────────────────────────────
        guardrail_result: GuardrailResult = run_input_guardrails(
            user_input=user_input,
            field_id=current_field.id,
            field_question=current_field.question,
            field_type=current_field.type,
            collected_data=session.collected_data,
        )

        if not guardrail_result.passed:
            return self._handle_guardrail_failure(
                session=session,
                user_input=user_input,
                current_field=current_field,
                result=guardrail_result,
                config=config,
            )

        # ── Extract clean value via LLM ────────────────────────────
        extracted_value = self._extract_value(current_field, user_input)

        if extracted_value == "___INVALID___":
            reply = (
                f"I wasn't able to extract a clear answer from that. "
                f"Could you please provide your answer more directly?\n\n"
                f"{current_field.question}"
            )
            session.status = SessionStatus.AWAITING_CLARIFICATION
            return ConversationTurn(
                field_just_collected=None,
                reply=reply,
                next_field=current_field,
                guardrail_event=None,
            )

        # ── Save field ─────────────────────────────────────────────
        session.record_field(current_field.id, extracted_value)
        session.add_message(MessageRole.USER, user_input, current_field.id)
        session.status = SessionStatus.ACTIVE

        # ── Advance to next field ──────────────────────────────────
        has_more = session.advance_field(len(config.fields))

        if not has_more:
            # All fields collected
            reply = (
                "Thank you — I now have all the information needed.\n\n"
                "Your draft document is ready to be generated. "
                "To produce the document, call: POST /sessions/{session_id}/generate"
            )
            return ConversationTurn(
                field_just_collected=current_field.id,
                reply=reply,
                next_field=None,
                guardrail_event=None,
                session_complete=True,
            )

        # Build next question
        next_field = config.get_field_at(session.current_field_index)
        next_q_num = session.current_field_index + 1
        total = len(config.fields)

        reply = (
            f"Noted.\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"Question {next_q_num} of {total}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{next_field.question}"
        )

        session.add_message(MessageRole.ASSISTANT, reply, next_field.id)

        return ConversationTurn(
            field_just_collected=current_field.id,
            reply=reply,
            next_field=next_field,
            guardrail_event=None,
        )

    def _handle_guardrail_failure(
        self,
        session: Session,
        user_input: str,
        current_field: FieldConfig,
        result: GuardrailResult,
        config: DocTypeConfig,
    ) -> ConversationTurn:
        """Handle a guardrail failure — generate appropriate reply."""
        # Log the event
        session.log_guardrail(result.event, current_field.id, user_input)
        session.add_message(MessageRole.USER, user_input, current_field.id)

        if result.severity == "block":
            # Injection: firm refusal, re-ask current question
            reply = (
                f"{result.message}\n\n"
                f"Please answer the current question:\n"
                f"{current_field.question}"
            )
            session.add_message(MessageRole.ASSISTANT, reply, current_field.id)
            return ConversationTurn(
                field_just_collected=None,
                reply=reply,
                next_field=current_field,
                guardrail_event=result.event,
            )

        elif result.severity == "clarify":
            # Vague answer: ask LLM to generate a targeted clarification
            if result.message:
                clarification = result.message
            else:
                clarification = self._llm.generate_clarification(
                    field_label=current_field.label,
                    field_question=current_field.question,
                    vague_answer=user_input,
                )

            reply = f"I need a bit more detail here. {clarification}"
            session.status = SessionStatus.AWAITING_CLARIFICATION
            session.add_message(MessageRole.ASSISTANT, reply, current_field.id)

            return ConversationTurn(
                field_just_collected=None,
                reply=reply,
                next_field=current_field,
                guardrail_event=result.event,
            )

        else:
            # Advice, contradiction, validation: warn and re-ask
            idx = session.current_field_index
            total = len(config.fields)
            reply = (
                f"{result.message}\n\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"Question {idx + 1} of {total} (please re-answer)\n"
                f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"{current_field.question}"
            )
            session.add_message(MessageRole.ASSISTANT, reply, current_field.id)

            return ConversationTurn(
                field_just_collected=None,
                reply=reply,
                next_field=current_field,
                guardrail_event=result.event,
            )

    def _extract_value(self, field: FieldConfig, user_answer: str) -> str:
        """Call LLM to extract a clean field value from a raw user answer."""
        try:
            return self._llm.extract_field_value(
                field_label=field.label,
                field_question=field.question,
                user_answer=user_answer,
            )
        except Exception:
            # If LLM extraction fails, fall back to the raw answer (trimmed)
            return user_answer.strip()

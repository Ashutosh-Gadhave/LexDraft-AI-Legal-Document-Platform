"""
services/document_generator.py

Orchestrates the final document generation step:
  1. Verify session is COMPLETE (all fields collected)
  2. Render the Jinja2 template with collected data
  3. Run post-generation validation rules
  4. Return the document + validation report

This is the ONLY place where a document is produced.
No LLM is involved in generation — Jinja2 template-slot filling only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.models.session import Session, SessionStatus
from app.services.config_loader import DocTypeConfig
from app.services.guardrails import check_generated_output
from app.services.template_engine import TemplateEngine, TemplateRenderError


@dataclass
class GenerationResult:
    success: bool
    document_text: str | None
    validation_passed: bool
    validation_notes: list[str] = field(default_factory=list)
    error: str | None = None
    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class DocumentGenerator:

    def __init__(self, template_engine: TemplateEngine) -> None:
        self._engine = template_engine

    def generate(self, session: Session, config: DocTypeConfig) -> GenerationResult:
        """
        Generate the legal document for a completed session.

        Returns a GenerationResult with the document text and validation notes.
        Does NOT mutate the session — the caller updates session state.
        """
        # ── Pre-condition checks ───────────────────────────────────
        if session.status not in (SessionStatus.COMPLETE, SessionStatus.DOCUMENT_GENERATED):
            return GenerationResult(
                success=False,
                document_text=None,
                validation_passed=False,
                error=(
                    f"Session is not complete. "
                    f"Current status: {session.status}. "
                    f"All {len(config.fields)} fields must be collected before generating."
                ),
            )

        # Check all required fields are present
        missing = [
            f.id for f in config.required_fields
            if f.id not in session.collected_data or not session.collected_data[f.id]
        ]
        if missing:
            return GenerationResult(
                success=False,
                document_text=None,
                validation_passed=False,
                error=f"Required fields missing: {missing}",
            )

        # ── Render template ────────────────────────────────────────
        try:
            document_text = self._engine.render(
                template_file=config.template_file,
                context=session.collected_data,
                session_id=session.id,
            )
        except TemplateRenderError as exc:
            return GenerationResult(
                success=False,
                document_text=None,
                validation_passed=False,
                error=str(exc),
            )

        # ── Post-generation validation ─────────────────────────────
        validation_notes: list[str] = []

        # Rule 1: No un-rendered template tokens
        output_issues = check_generated_output(document_text)
        validation_notes.extend(output_issues)

        # Rule 2: Config-specified post-generation rules
        for rule_name in config.post_generation_rules:
            rule_issues = self._apply_rule(rule_name, document_text, session.collected_data)
            validation_notes.extend(rule_issues)

        validation_passed = len(validation_notes) == 0

        return GenerationResult(
            success=True,
            document_text=document_text,
            validation_passed=validation_passed,
            validation_notes=validation_notes,
        )

    def _apply_rule(
        self,
        rule_name: str,
        document_text: str,
        collected_data: dict,
    ) -> list[str]:
        """
        Apply a named post-generation rule. Returns a list of issues (empty = pass).
        Rules are registered here — adding a new rule is a one-line addition.
        """
        rule_fn = {
            "shares_sum_to_100": self._rule_shares_sum_to_100,
            "no_legal_advice_present": self._rule_no_legal_advice,
            "all_required_fields_populated": lambda d, c: [],  # Already checked above
            "no_placeholder_tokens_remaining": self._rule_no_placeholders,
        }.get(rule_name)

        if rule_fn is None:
            return [f"Unknown post-generation rule: '{rule_name}' — skipped."]

        return rule_fn(document_text, collected_data)

    @staticmethod
    def _rule_shares_sum_to_100(document_text: str, collected_data: dict) -> list[str]:
        beneficiary_text = collected_data.get("beneficiaries", "")
        percentages = re.findall(r"(\d+(?:\.\d+)?)\s*%", beneficiary_text)
        if percentages:
            total = sum(float(p) for p in percentages)
            if abs(total - 100.0) > 0.5:
                return [f"Beneficiary shares total {total:.1f}%, expected 100%."]
        return []

    @staticmethod
    def _rule_no_legal_advice(document_text: str, collected_data: dict) -> list[str]:
        advice_patterns = [
            r"you should consider",
            r"i recommend that",
            r"it is advisable to",
            r"in my opinion",
            r"you would benefit from",
        ]
        for p in advice_patterns:
            if re.search(p, document_text, re.IGNORECASE):
                return [f"Document may contain advisory language: '{p}'"]
        return []

    @staticmethod
    def _rule_no_placeholders(document_text: str, collected_data: dict) -> list[str]:
        if re.search(r"\{\{.*?\}\}", document_text):
            return ["Document contains un-rendered Jinja2 placeholder(s)."]
        if "___MISSING___" in document_text or "___INVALID___" in document_text:
            return ["Document contains INVALID/MISSING field markers."]
        return []

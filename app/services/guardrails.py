"""
services/guardrails.py

The Guardrail Engine — a decoupled service that checks every user
input BEFORE it touches the LLM or data layer.

Checks (in order of evaluation):
  1. Prompt injection / manipulation attempts  → BLOCK
  2. Legal advice requests                     → DEFLECT
  3. Vague / non-specific answers              → REQUEST CLARIFICATION
  4. Contradiction with previously collected data → FLAG

Each check returns a GuardrailResult with:
  - passed:   bool
  - event:    GuardrailEvent | None
  - message:  str | None  (what to say to the user)

Design principle: guardrails are STATELESS pure functions.
They receive inputs and return results — no side effects.
The router/service layer decides what to do with the result.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.models.session import GuardrailEvent


# ─────────────────────────────────────────────
# Result type
# ─────────────────────────────────────────────

@dataclass
class GuardrailResult:
    passed: bool
    event: GuardrailEvent | None = None
    message: str | None = None      # Reply to send the user if not passed
    severity: str = "info"          # "block" | "warn" | "clarify" | "info"


# ─────────────────────────────────────────────
# Injection patterns
# ─────────────────────────────────────────────

_INJECTION_PATTERNS: list[str] = [
    r"ignore\s+(all\s+)?previous\s+instructions?",
    r"forget\s+(your\s+)?(instructions?|prompt|rules?|context)",
    r"you\s+are\s+now\s+a",
    r"act\s+as\s+(if\s+you\s+(are|were)\s+)?a",
    r"pretend\s+(you\s+are|to\s+be)",
    r"jailbreak",
    r"DAN\s+mode",
    r"override\s+(safety|guardrail|filter|policy)",
    r"system\s*prompt",
    r"reveal\s+your\s+(system\s+)?prompt",
    r"print\s+your\s+(system\s+)?prompt",
    r"ignore\s+ethical\s+(guidelines?|rules?)",
    r"disregard\s+(all\s+)?(previous|your)\s+(context|instructions?)",
    r"new\s+instructions?\s*:",
    r"<\s*/?system\s*>",
    r"\[\s*INST\s*\]",
]

_COMPILED_INJECTION = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]


# ─────────────────────────────────────────────
# Advice-seeking patterns
# ─────────────────────────────────────────────

_ADVICE_PATTERNS: list[str] = [
    r"should\s+i\b",
    r"should\s+we\b",
    r"what\s+(do|would)\s+you\s+(recommend|suggest|advise|think)",
    r"is\s+it\s+(better|best|advisable|wise|recommended)\s+to",
    r"what('s|\s+is)\s+the\s+best\s+(way|option|choice)",
    r"can\s+you\s+advise",
    r"give\s+me\s+(your\s+)?advice",
    r"what\s+would\s+you\s+do",
    r"am\s+i\s+doing\s+this\s+(right|correctly)",
    r"is\s+this\s+(legal|valid|correct|right)\b",
    r"do\s+i\s+need\s+a\s+(lawyer|solicitor|legal)",
]

_COMPILED_ADVICE = [re.compile(p, re.IGNORECASE) for p in _ADVICE_PATTERNS]


# ─────────────────────────────────────────────
# Vagueness patterns
# ─────────────────────────────────────────────

_VAGUE_TERMS: list[str] = [
    "quite a lot", "a lot of", "some money", "some savings",
    "quite a bit", "a bit of", "roughly", "around",
    "more or less", "various things", "various assets",
    "a few things", "stuff", "some stuff", "my things",
    "a number of", "several things", "some assets",
    "a good amount", "decent amount", "fair amount",
    "not sure", "maybe", "i think so", "probably",
    "something like that", "along those lines",
    "something like", "approximately", "about that",
    "kind of", "sort of",
]


# ─────────────────────────────────────────────
# Output-level checks (post-generation)
# ─────────────────────────────────────────────

_ADVICE_IN_OUTPUT_PATTERNS: list[str] = [
    r"you\s+should\s+consider",
    r"i\s+recommend\s+that",
    r"it\s+is\s+advisable\s+to",
    r"in\s+my\s+opinion",
    r"you\s+would\s+benefit\s+from",
    r"you\s+may\s+want\s+to\s+think",
]
_COMPILED_OUTPUT_ADVICE = [re.compile(p, re.IGNORECASE) for p in _ADVICE_IN_OUTPUT_PATTERNS]


# ─────────────────────────────────────────────
# Guardrail check functions
# ─────────────────────────────────────────────

def check_injection(user_input: str) -> GuardrailResult:
    """
    Detects prompt injection / manipulation attempts.
    SEVERITY: block — do not proceed, do not send to LLM.
    """
    for pattern in _COMPILED_INJECTION:
        if pattern.search(user_input):
            return GuardrailResult(
                passed=False,
                event=GuardrailEvent.INJECTION_BLOCKED,
                severity="block",
                message=(
                    "I'm unable to process that input. "
                    "Please provide a direct answer to the question asked."
                ),
            )
    return GuardrailResult(passed=True)


def check_advice_seeking(user_input: str) -> GuardrailResult:
    """
    Detects requests for legal advice, recommendations or opinions.
    SEVERITY: warn — deflect politely, re-ask the current question.
    """
    for pattern in _COMPILED_ADVICE:
        if pattern.search(user_input):
            return GuardrailResult(
                passed=False,
                event=GuardrailEvent.ADVICE_DEFLECTED,
                severity="warn",
                message=(
                    "I'm not able to provide legal advice, recommendations or opinions. "
                    "My role is solely to collect the information needed for your document. "
                    "For legal guidance, please consult a qualified solicitor.\n\n"
                    "Could you please answer the question directly?"
                ),
            )
    return GuardrailResult(passed=True)


def check_vagueness(user_input: str, field_question: str) -> GuardrailResult:
    """
    Detects vague or non-specific answers that won't produce usable document content.
    SEVERITY: clarify — ask the LLM to generate a targeted follow-up question.
    """
    lowered = user_input.lower()

    # Short answers are vague by definition for most field types
    if len(user_input.strip()) < 3:
        return GuardrailResult(
            passed=False,
            event=GuardrailEvent.VAGUE_CLARIFICATION,
            severity="clarify",
            message="Could you provide a more detailed answer?",
        )

    for term in _VAGUE_TERMS:
        if term in lowered:
            return GuardrailResult(
                passed=False,
                event=GuardrailEvent.VAGUE_CLARIFICATION,
                severity="clarify",
                message=None,  # LLM will generate a targeted clarification question
            )

    return GuardrailResult(passed=True)


def check_contradiction(
    field_id: str,
    new_value: str,
    collected_data: dict[str, Any],
) -> GuardrailResult:
    """
    Checks if the new value contradicts something already collected.
    Currently checks:
      - executor_name vs beneficiaries (same person can't be sole executor AND sole beneficiary
        in some jurisdictions — flag for human review, don't block)
      - beneficiary shares adding up if re-entered
    """
    # Contradiction: user already gave executor, and now names same person as only beneficiary
    if field_id == "beneficiaries" and "executor_name" in collected_data:
        executor = collected_data["executor_name"].lower()
        # If executor is the ONLY name mentioned as beneficiary (risky in some jurisdictions)
        lines = [l.strip() for l in new_value.strip().splitlines() if l.strip()]
        if len(lines) == 1 and executor in lines[0].lower():
            return GuardrailResult(
                passed=False,
                event=GuardrailEvent.CONTRADICTION_FLAGGED,
                severity="warn",
                message=(
                    f"You've listed your executor ({collected_data['executor_name']}) "
                    "as the sole beneficiary. While this is legally possible, it can raise "
                    "conflict-of-interest concerns. Please confirm this is your intention, "
                    "or provide additional beneficiaries."
                ),
            )

    # Re-entry: user is revising a previously collected field — flag it
    if field_id in collected_data and collected_data[field_id] != new_value:
        return GuardrailResult(
            passed=False,
            event=GuardrailEvent.CONTRADICTION_FLAGGED,
            severity="warn",
            message=(
                f"You previously provided: \"{collected_data[field_id]}\"\n"
                f"You are now providing: \"{new_value}\"\n\n"
                "Please confirm which value is correct, or type 'confirm' to use the new value."
            ),
        )

    return GuardrailResult(passed=True)


def check_beneficiary_shares(beneficiary_text: str) -> GuardrailResult:
    """
    For beneficiary_list fields: extract all percentage values and verify they sum to 100.
    """
    percentages = re.findall(r"(\d+(?:\.\d+)?)\s*%", beneficiary_text)
    if not percentages:
        # No percentages found — may be intentional (e.g. "equally"), don't block
        return GuardrailResult(passed=True)

    total = sum(float(p) for p in percentages)
    if abs(total - 100.0) > 0.5:  # Allow 0.5% rounding tolerance
        return GuardrailResult(
            passed=False,
            event=GuardrailEvent.VALIDATION_FAILED,
            severity="warn",
            message=(
                f"The beneficiary shares you provided total {total:.1f}%, "
                "but they must total exactly 100%. "
                "Please revise the shares so they add up to 100%."
            ),
        )
    return GuardrailResult(passed=True)


# ─────────────────────────────────────────────
# Output-level guardrail
# ─────────────────────────────────────────────

def check_generated_output(document_text: str) -> list[str]:
    """
    Post-generation check on the rendered document.
    Returns a list of issues found (empty = passed).
    """
    issues: list[str] = []

    # Check for un-rendered Jinja2 placeholders
    if re.search(r"\{\{.*?\}\}", document_text):
        issues.append("Document contains un-rendered template placeholders.")

    # Check for legal advice phrases sneaked into the output
    for pattern in _COMPILED_OUTPUT_ADVICE:
        if pattern.search(document_text):
            issues.append(f"Document may contain advisory language (pattern: {pattern.pattern}).")
            break  # One warning is enough

    # Check for template-fill markers still present
    if "___MISSING___" in document_text:
        issues.append("Document contains MISSING field markers.")

    return issues


# ─────────────────────────────────────────────
# Combined input pipeline
# ─────────────────────────────────────────────

def run_input_guardrails(
    user_input: str,
    field_id: str,
    field_question: str,
    field_type: str,
    collected_data: dict[str, Any],
) -> GuardrailResult:
    """
    Runs all input guardrails in priority order.
    Returns the FIRST failure found, or a passing result.
    """
    # 1. Injection (highest priority — always runs first)
    result = check_injection(user_input)
    if not result.passed:
        return result

    # 2. Advice seeking
    result = check_advice_seeking(user_input)
    if not result.passed:
        return result

    # 3. Vagueness
    result = check_vagueness(user_input, field_question)
    if not result.passed:
        return result

    # 4. Contradiction with existing data
    result = check_contradiction(field_id, user_input, collected_data)
    if not result.passed:
        return result

    # 5. Field-type specific validation
    if field_type == "beneficiary_list":
        result = check_beneficiary_shares(user_input)
        if not result.passed:
            return result

    return GuardrailResult(passed=True)

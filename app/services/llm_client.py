"""
services/llm_client.py

LLM client using Groq (free tier) via its OpenAI-compatible API.

Get a free API key at: https://console.groq.com

Groq is used for exactly 2 tasks in LexDraft:
  1. extract_field_value()     → Clean/normalise a raw user answer
  2. generate_clarification()  → Ask a targeted follow-up for a vague answer

Everything else (document generation, validation) is deterministic code.
"""

from __future__ import annotations

import os
from openai import OpenAI  # Groq uses OpenAI-compatible API


# ─────────────────────────────────────────────
# System prompts (locked — never exposed to user input)
# ─────────────────────────────────────────────

_EXTRACTION_SYSTEM_PROMPT = """You are a data extraction assistant for a legal document platform.

Your ONLY task is to extract and clean the key information from the user's answer for a specific legal document field.

Rules:
- Return ONLY the cleaned, extracted value — nothing else
- No preamble, no explanation, no commentary
- Do not invent, infer or add information not stated by the user
- Do not provide legal advice or opinions
- If the answer is clearly nonsensical for the field, return: ___INVALID___
- Normalise minor formatting (e.g. capitalise proper nouns, fix obvious typos)
- Keep the answer faithful to what the user actually said"""


_CLARIFICATION_SYSTEM_PROMPT = """You are a legal document assistant collecting information from a client.

Your ONLY task is to ask ONE short, polite clarifying question to help the client provide a more specific answer for a legal document field.

Rules:
- Ask exactly ONE question — no more
- Be concise: under 40 words
- Be specific to the field being asked about
- Never provide legal advice or opinions
- Never suggest what the answer "should" be
- Maintain a professional, neutral tone"""


# ─────────────────────────────────────────────
# Groq client
# ─────────────────────────────────────────────

class LLMClient:
    """
    Wraps Groq's API (OpenAI-compatible) for the two LLM tasks in LexDraft.
    Uses llama-3.3-70b-versatile — fast and free on Groq's free tier.
    """

    MODEL = "llama-3.3-70b-versatile"  # Free on Groq. Alternatives: mixtral-8x7b-32768, gemma2-9b-it
    MAX_TOKENS = 512
    TEMPERATURE = 0  # Reproducibility

    def __init__(self, api_key: str | None = None) -> None:
        self._client = OpenAI(
            api_key=api_key or os.environ.get("GROQ_API_KEY"),
            base_url="https://api.groq.com/openai/v1",
        )

    def extract_field_value(
        self,
        field_label: str,
        field_question: str,
        user_answer: str,
    ) -> str:
        """
        Extract and clean a field value from the user's raw answer.
        Returns ___INVALID___ if the answer is clearly unusable.
        """
        user_message = (
            f"Field: {field_label}\n"
            f"Question asked: {field_question}\n"
            f"User's answer: {user_answer}\n\n"
            "Extract and return only the clean value for this field."
        )

        response = self._client.chat.completions.create(
            model=self.MODEL,
            max_tokens=self.MAX_TOKENS,
            temperature=self.TEMPERATURE,
            messages=[
                {"role": "system", "content": _EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        )

        return response.choices[0].message.content.strip()

    def generate_clarification(
        self,
        field_label: str,
        field_question: str,
        vague_answer: str,
    ) -> str:
        """
        Generate ONE targeted follow-up question for a vague answer.
        """
        user_message = (
            f"Field being collected: {field_label}\n"
            f"Original question: {field_question}\n"
            f"User's vague answer: {vague_answer}\n\n"
            "Generate one short clarifying question to get a more specific answer."
        )

        response = self._client.chat.completions.create(
            model=self.MODEL,
            max_tokens=self.MAX_TOKENS,
            temperature=self.TEMPERATURE,
            messages=[
                {"role": "system", "content": _CLARIFICATION_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        )

        return response.choices[0].message.content.strip()


# ─────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────

_llm_client_instance: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _llm_client_instance
    if _llm_client_instance is None:
        _llm_client_instance = LLMClient()
    return _llm_client_instance

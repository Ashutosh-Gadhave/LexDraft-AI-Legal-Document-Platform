"""
services/template_engine.py

Renders a Jinja2 legal document template with collected field data.

KEY ARCHITECTURAL POINT:
  The LLM does NOT write the document. Jinja2 does.
  The LLM only fills in the VALUES for named {{ slots }}.
  This eliminates hallucination of legal clauses entirely.

Template lookup is config-driven:
  DocTypeConfig.template_file → app/templates/<file>.j2
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, UndefinedError


class TemplateEngine:
    """
    Renders Jinja2 templates from app/templates/.

    Uses StrictUndefined so any missing variable raises an error
    rather than silently rendering as an empty string — this catches
    missing field data before the document reaches the user.
    """

    def __init__(self, templates_dir: Path | None = None) -> None:
        self._templates_dir = templates_dir or (Path(__file__).parent.parent / "templates")
        self._env = Environment(
            loader=FileSystemLoader(str(self._templates_dir)),
            undefined=StrictUndefined,      # Fail loudly on missing vars
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
            autoescape=False,               # Legal docs are plain text, not HTML
        )

    def render(
        self,
        template_file: str,
        context: dict,
        session_id: str,
    ) -> str:
        """
        Render a template with the given context dict.

        Args:
            template_file: filename from DocTypeConfig.template_file (e.g. "will.j2")
            context: dict of field_id → collected value
            session_id: injected into the document footer as metadata

        Returns:
            Rendered document text string.

        Raises:
            TemplateRenderError on missing variables or template not found.
        """
        try:
            template = self._env.get_template(template_file)
        except Exception as exc:
            raise TemplateRenderError(f"Template '{template_file}' not found: {exc}") from exc

        # Inject metadata fields (not from user — system-generated)
        render_context = {
            **context,
            "generated_at": datetime.now(timezone.utc).strftime("%d %B %Y at %H:%M UTC"),
            "session_id": session_id,
        }

        try:
            return template.render(**render_context)
        except UndefinedError as exc:
            raise TemplateRenderError(
                f"Template rendering failed — missing variable: {exc}. "
                "Ensure all required fields are collected before generating."
            ) from exc
        except Exception as exc:
            raise TemplateRenderError(f"Template rendering error: {exc}") from exc


class TemplateRenderError(Exception):
    """Raised when a template cannot be rendered due to missing vars or bad template."""


# ─────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────

_engine_instance: TemplateEngine | None = None


def get_template_engine() -> TemplateEngine:
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = TemplateEngine()
    return _engine_instance

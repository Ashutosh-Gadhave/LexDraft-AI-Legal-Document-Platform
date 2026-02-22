"""
services/config_loader.py

Loads document type configs from JSON files in app/config/.
This is the extensibility cornerstone: new document types
require only a new .json config + .j2 template — no Python changes.

Usage:
    loader = ConfigLoader()
    config = loader.get("will")
    field = config.fields[0]
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator


# ─────────────────────────────────────────────
# Config schema (Pydantic-validated)
# ─────────────────────────────────────────────

class FieldValidation(BaseModel):
    min_length: int = 0
    max_length: int = 5000
    pattern: str | None = None
    shares_must_total_100: bool = False


class FieldConfig(BaseModel):
    id: str
    label: str
    question: str
    type: str                        # string | date_string | beneficiary_list
    required: bool = True
    placeholder: str = ""
    validation: FieldValidation = Field(default_factory=FieldValidation)


class DocTypeConfig(BaseModel):
    doc_type: str
    label: str
    version: str
    template_file: str
    fields: list[FieldConfig]
    post_generation_rules: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def field_ids_must_be_unique(self) -> "DocTypeConfig":
        ids = [f.id for f in self.fields]
        if len(ids) != len(set(ids)):
            raise ValueError("All field IDs in a doc config must be unique")
        return self

    @property
    def required_fields(self) -> list[FieldConfig]:
        return [f for f in self.fields if f.required]

    def get_field(self, field_id: str) -> FieldConfig | None:
        return next((f for f in self.fields if f.id == field_id), None)

    def get_field_at(self, index: int) -> FieldConfig | None:
        if 0 <= index < len(self.fields):
            return self.fields[index]
        return None


# ─────────────────────────────────────────────
# Loader
# ─────────────────────────────────────────────

class ConfigLoader:
    """
    Scans the config directory and loads all *.json doc type configs.
    Results are cached in-process. Call reload() to refresh after file changes.
    """

    def __init__(self, config_dir: Path | None = None) -> None:
        self._config_dir = config_dir or (Path(__file__).parent.parent / "config")
        self._cache: dict[str, DocTypeConfig] = {}
        self._load_all()

    def _load_all(self) -> None:
        self._cache.clear()
        for json_file in self._config_dir.glob("*.json"):
            try:
                raw: dict[str, Any] = json.loads(json_file.read_text(encoding="utf-8"))
                cfg = DocTypeConfig.model_validate(raw)
                self._cache[cfg.doc_type] = cfg
            except Exception as exc:
                # Log bad config files but don't crash the whole service
                print(f"[ConfigLoader] WARNING: Failed to load {json_file.name}: {exc}")

    def reload(self) -> None:
        """Hot-reload configs from disk without restarting the server."""
        self._load_all()

    def get(self, doc_type: str) -> DocTypeConfig:
        if doc_type not in self._cache:
            available = list(self._cache.keys())
            raise ValueError(
                f"Unknown doc_type '{doc_type}'. "
                f"Available types: {available}. "
                "To add a new type, create app/config/<doc_type>.json and app/templates/<doc_type>.j2"
            )
        return self._cache[doc_type]

    def list_available(self) -> list[dict[str, str]]:
        return [
            {"doc_type": cfg.doc_type, "label": cfg.label, "version": cfg.version}
            for cfg in self._cache.values()
        ]

    def is_valid_doc_type(self, doc_type: str) -> bool:
        return doc_type in self._cache


# ─────────────────────────────────────────────
# Singleton (one loader per process)
# ─────────────────────────────────────────────

@lru_cache(maxsize=1)
def get_config_loader() -> ConfigLoader:
    return ConfigLoader()

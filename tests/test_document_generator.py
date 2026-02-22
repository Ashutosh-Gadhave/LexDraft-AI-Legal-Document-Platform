"""
tests/test_document_generator.py

Tests for the DocumentGenerator and TemplateEngine.
No LLM required — pure template rendering and rule validation.

Run with:
    pytest tests/test_document_generator.py -v
"""

import pytest

from app.models.session import Session, SessionStatus
from app.services.config_loader import ConfigLoader
from app.services.document_generator import DocumentGenerator
from app.services.template_engine import TemplateEngine


@pytest.fixture
def config_loader():
    return ConfigLoader()


@pytest.fixture
def will_config(config_loader):
    return config_loader.get("will")


@pytest.fixture
def template_engine():
    return TemplateEngine()


@pytest.fixture
def generator(template_engine):
    return DocumentGenerator(template_engine)


@pytest.fixture
def complete_session():
    """A fully populated session ready for document generation."""
    session = Session(doc_type="will")
    session.collected_data = {
        "testator_full_name": "John Michael Smith",
        "testator_dob": "15 March 1970",
        "testator_address": "12 Oak Street, London, EC1A 1BB",
        "executor_name": "Jane Elizabeth Smith",
        "executor_relationship": "spouse",
        "executor_address": "12 Oak Street, London, EC1A 1BB",
        "beneficiaries": "Jane Elizabeth Smith (spouse) — 60%\nThomas James Smith (son) — 40%",
        "specific_bequests": "My Rolex Submariner watch to Thomas James Smith.",
        "minor_children_guardian": "N/A",
        "funeral_wishes": "I wish to be cremated.",
    }
    session.status = SessionStatus.COMPLETE
    return session


# ─────────────────────────────────────────────
# Template rendering
# ─────────────────────────────────────────────

class TestTemplateRendering:

    def test_renders_successfully(self, generator, complete_session, will_config):
        result = generator.generate(complete_session, will_config)
        assert result.success
        assert result.document_text is not None

    def test_contains_testator_name(self, generator, complete_session, will_config):
        result = generator.generate(complete_session, will_config)
        assert "John Michael Smith" in result.document_text

    def test_contains_executor_name(self, generator, complete_session, will_config):
        result = generator.generate(complete_session, will_config)
        assert "Jane Elizabeth Smith" in result.document_text

    def test_contains_beneficiaries(self, generator, complete_session, will_config):
        result = generator.generate(complete_session, will_config)
        assert "Thomas James Smith" in result.document_text

    def test_contains_specific_bequests(self, generator, complete_session, will_config):
        result = generator.generate(complete_session, will_config)
        assert "Rolex Submariner" in result.document_text

    def test_contains_disclaimer(self, generator, complete_session, will_config):
        result = generator.generate(complete_session, will_config)
        assert "DRAFT" in result.document_text or "solicitor" in result.document_text.lower()

    def test_contains_session_id(self, generator, complete_session, will_config):
        result = generator.generate(complete_session, will_config)
        assert complete_session.id in result.document_text

    def test_no_unrerendered_placeholders(self, generator, complete_session, will_config):
        result = generator.generate(complete_session, will_config)
        assert "{{" not in result.document_text
        assert "}}" not in result.document_text


# ─────────────────────────────────────────────
# Conditional sections
# ─────────────────────────────────────────────

class TestConditionalSections:

    def test_specific_bequests_section_shown(self, generator, complete_session, will_config):
        complete_session.collected_data["specific_bequests"] = "My watch to Tom."
        result = generator.generate(complete_session, will_config)
        assert "SPECIFIC BEQUESTS" in result.document_text

    def test_specific_bequests_hidden_when_none(self, generator, complete_session, will_config):
        complete_session.collected_data["specific_bequests"] = "none"
        result = generator.generate(complete_session, will_config)
        assert "SPECIFIC BEQUESTS" not in result.document_text

    def test_guardian_section_shown(self, generator, complete_session, will_config):
        complete_session.collected_data["minor_children_guardian"] = "Sarah Jones (sister)"
        result = generator.generate(complete_session, will_config)
        assert "GUARDIANSHIP" in result.document_text

    def test_guardian_section_hidden_when_na(self, generator, complete_session, will_config):
        complete_session.collected_data["minor_children_guardian"] = "N/A"
        result = generator.generate(complete_session, will_config)
        assert "GUARDIANSHIP" not in result.document_text


# ─────────────────────────────────────────────
# Validation rules
# ─────────────────────────────────────────────

class TestPostGenerationValidation:

    def test_valid_shares_pass_validation(self, generator, complete_session, will_config):
        # 60% + 40% = 100%
        result = generator.generate(complete_session, will_config)
        assert result.validation_passed
        assert result.validation_notes == []

    def test_invalid_shares_flag_in_notes(self, generator, complete_session, will_config):
        complete_session.collected_data["beneficiaries"] = "Jane Smith — 60%\nTom Smith — 30%"
        result = generator.generate(complete_session, will_config)
        assert not result.validation_passed
        assert any("90" in note or "shares" in note.lower() for note in result.validation_notes)


# ─────────────────────────────────────────────
# Error cases
# ─────────────────────────────────────────────

class TestErrorCases:

    def test_fails_if_session_not_complete(self, generator, will_config):
        session = Session(doc_type="will")  # status = ACTIVE
        result = generator.generate(session, will_config)
        assert not result.success
        assert result.error is not None

    def test_fails_if_required_fields_missing(self, generator, will_config):
        session = Session(doc_type="will")
        session.status = SessionStatus.COMPLETE
        session.collected_data = {"testator_full_name": "John Smith"}  # Incomplete
        result = generator.generate(session, will_config)
        assert not result.success
        assert "missing" in result.error.lower()

    def test_idempotent_second_generation(self, generator, complete_session, will_config):
        """Generating twice should produce the same document."""
        result1 = generator.generate(complete_session, will_config)
        result2 = generator.generate(complete_session, will_config)
        assert result1.document_text == result2.document_text

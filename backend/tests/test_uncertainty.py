"""Synthetic tests for the stateless F11 no-guessing engine."""

import json
import os
from pathlib import Path

import pytest

from app.services.uncertainty import resolve_uncertainty


def test_delivered_f11_cases_enforce_unclear_fields() -> None:
    """Apply the five supplied F11 examples without treating text as OCR."""
    path = (
        Path(os.environ["AI_PROMPTS_DIR"])
        / "shared/11_unclear_photo_confirmation/test_cases.json"
    )
    cases = json.loads(path.read_text(encoding="utf-8"))["test_cases"]
    assert len(cases) == 5
    for case in cases:
        expected = case["expected"]
        fields = expected["unclear_fields"]
        observed = dict(case["input"]["synthetic_visible_text"])
        result = resolve_uncertainty(
            observed, fields, case["input"]["preferred_reply_language"],
            max_uncertain_confidence=min(expected.get("max_confidence", 0.65), 0.65),
        )
        if fields:
            assert result.status == "needs_clarification"
            assert result.unclear_fields == tuple(fields)
            assert all(result.data[name] is None for name in fields)
            assert result.clarifying_questions
            assert result.confidence_cap <= expected["max_confidence"]
        else:
            assert result.status == "resolved"
            assert result.unclear_fields == ()
            assert result.clarifying_questions == ()


def test_entire_document_requires_retake() -> None:
    """An unreadable image cannot be cleared by a guessed field value."""
    result = resolve_uncertainty(
        {"issue_date": "guessed date"}, ["entire_document"], "en"
    )
    assert result.retake_required
    assert result.status == "needs_clarification"
    assert result.data["issue_date"] is None
    assert result.unclear_fields == ("entire_document",)


def test_critical_field_cannot_be_skipped() -> None:
    """Only fields explicitly classified optional may be skipped."""
    with pytest.raises(ValueError, match="Invalid confirmation input"):
        resolve_uncertainty(
            {"official_stamp": None}, ["official_stamp"], "en",
            critical_fields={"official_stamp"},
            skipped_fields={"official_stamp"},
        )


def test_user_confirmation_overrides_unreadable_model_value() -> None:
    """Accept the citizen's explicit correction without trusting an AI guess."""
    observed = {"birth_year": "19XX", "document_type": "Synthetic form"}
    result = resolve_uncertainty(
        observed, ["birth_year"], "en",
        critical_fields={"birth_year"},
        confirmed_values={"birth_year": "1990"},
    )
    assert result.status == "resolved"
    assert result.data["birth_year"] == "1990"
    assert result.confirmed_fields == ("birth_year",)
    assert observed["birth_year"] == "19XX"


def test_optional_skip_stays_null() -> None:
    """Skipping a permitted field must never fabricate its value."""
    result = resolve_uncertainty(
        {"secondary_note": "uncertain"}, ["secondary_note"], "ta",
        optional_fields={"secondary_note"},
        skipped_fields={"secondary_note"},
    )
    assert result.status == "resolved"
    assert result.data["secondary_note"] is None
    assert result.skipped_fields == ("secondary_note",)

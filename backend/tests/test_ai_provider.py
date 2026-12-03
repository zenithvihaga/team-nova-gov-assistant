"""Synthetic offline tests for the F02 provider boundary."""

import asyncio

import pytest

from app.ai.mock_provider import MockProvider
from app.ai.provider import ProviderError, TextRequest


def test_mock_is_deterministic_and_isolated() -> None:
    """Input and returned objects cannot corrupt future samples."""
    sample = {
        "service_id": "SVC-001", "detected_language": "en",
        "preferred_reply_language": "en", "needs_clarification": False,
        "clarifying_questions": [], "voice_summary": "Synthetic summary.",
        "confidence": 0.9,
    }
    provider = MockProvider({("synthetic request", "en"): sample})
    request = TextRequest("synthetic request")
    first = asyncio.run(provider.generate_text(request))
    first.data["voice_summary"] = "mutated"
    second = asyncio.run(provider.generate_text(request))
    assert second.data["voice_summary"] == "Synthetic summary."
    assert second.source == "mock"


def test_mock_failure_is_controlled() -> None:
    """Unknown requests fail without including submitted user text."""
    provider = MockProvider({("known", "en"): {
        "service_id": "SVC-001", "detected_language": "en",
        "preferred_reply_language": "en", "needs_clarification": False,
        "clarifying_questions": [], "voice_summary": "Synthetic summary.",
        "confidence": 0.9,
    }})
    with pytest.raises(ProviderError) as error:
        asyncio.run(provider.generate_text(TextRequest("synthetic-private-input")))
    assert "synthetic-private-input" not in str(error.value)


@pytest.mark.parametrize("text", ["", "   ", "x" * 10_001])
def test_invalid_text_is_rejected_without_echo(text: str) -> None:
    """Reject absent and oversized text at the provider boundary."""
    with pytest.raises(ValueError) as error:
        TextRequest(text)
    if text:
        assert text not in str(error.value)


def test_mock_rejects_non_json_sample() -> None:
    """Exclude arbitrary objects and nonfinite values from offline results."""
    for value in (object(), float("nan")):
        with pytest.raises(ValueError, match="Invalid mock sample"):
            MockProvider({("synthetic request", "en"): {"service_id": value}})



@pytest.mark.parametrize("bad", [None, 123, [], object()])
def test_request_rejects_non_text(bad: object) -> None:
    """Reject invalid text types without exposing input representations."""
    with pytest.raises(ValueError):
        TextRequest(bad)


@pytest.mark.parametrize("kwargs", [
    {"reply_language": "fr"}, {"reply_language": 1},
    {"feature_id": "F03"}, {"feature_id": None},
])
def test_request_rejects_unsupported_fields(kwargs: dict[str, object]) -> None:
    """Validate dataclass fields at runtime as well as by type hint."""
    with pytest.raises(ValueError):
        TextRequest("synthetic", **kwargs)


def test_mock_selects_language_exactly() -> None:
    """The same text cannot reuse another language's sample."""
    provider = MockProvider({
        ("same", "en"): {
            "service_id": "SVC-001", "detected_language": "en",
            "preferred_reply_language": "en", "needs_clarification": False,
            "clarifying_questions": [], "voice_summary": "English", "confidence": 0.9,
        },
        ("same", "si"): {
            "service_id": "SVC-001", "detected_language": "en",
            "preferred_reply_language": "si", "needs_clarification": False,
            "clarifying_questions": [], "voice_summary": "Sinhala", "confidence": 0.9,
        },
    })
    assert asyncio.run(
        provider.generate_text(TextRequest("same", "si"))
    ).data["voice_summary"] == "Sinhala"
    with pytest.raises(ProviderError):
        asyncio.run(provider.generate_text(TextRequest("same", "ta")))


def test_mock_rejects_malformed_raw_response() -> None:
    """Require the complete raw F02 contract in every fixture."""
    with pytest.raises(ValueError, match="Invalid mock sample"):
        MockProvider({("synthetic", "en"): {"service_id": "SVC-001"}})

"""Synthetic tests for the bounded operational logging boundary."""

import logging

import pytest

from app.security.redaction import (
    MetadataError, log_event, new_request_id, redact_sensitive_text, safe_metadata,
)


def test_valid_metadata_and_log_output(caplog: pytest.LogCaptureFixture) -> None:
    """Emit only approved values under a fixed event name."""
    data = {
        "request_id": new_request_id(), "feature_id": "F02", "status": "success",
        "duration_ms": 12.5, "model_version": "mock", "prompt_version": "1.0.0",
    }
    with caplog.at_level(logging.INFO):
        log_event(logging.getLogger("synthetic"), data)
    assert safe_metadata(data) == data
    assert "backend_event" in caplog.text
    assert data["request_id"] in caplog.text


@pytest.mark.parametrize("data", [
    {"text": "synthetic-secret"},
    {"request_id": "req\nsynthetic-secret"},
    {"feature_id": "F99"},
    {"status": "synthetic-secret"},
    {"duration_ms": float("nan")},
    {"duration_ms": True},
    {"model_version": "synthetic-secret"},
    {"prompt_version": "name@example.test"},
    {"request_id": object()},
    {},
])
def test_rejects_unsafe_metadata_without_leak(data: dict[str, object], caplog) -> None:
    """Reject unexpected fields and values without serializing inputs."""
    with pytest.raises(MetadataError) as error:
        log_event(logging.getLogger("synthetic"), data)
    assert "synthetic-secret" not in str(error.value)
    assert "synthetic-secret" not in caplog.text


def test_rejects_sensitive_exception_object() -> None:
    """Never call repr or str on an arbitrary metadata value."""

    class Sensitive:
        """Synthetic object that fails if stringified."""

        def __repr__(self) -> str:
            raise AssertionError("Sensitive repr called")

    with pytest.raises(MetadataError):
        safe_metadata({"status": Sensitive()})



def test_uuid4_and_sensitive_values_are_rejected() -> None:
    """Reject user-like IDs, leaked text and unbounded numbers safely."""
    for value in ("123456789V", "0771234567", "AIzaSyntheticExample", "a" * 70):
        with pytest.raises(MetadataError) as error:
            safe_metadata({"request_id": value})
        assert value not in str(error.value)
    with pytest.raises(MetadataError):
        safe_metadata({"duration_ms": 10 ** 10000})
    with pytest.raises(MetadataError):
        safe_metadata({"prompt_version": "1." + "0" * 100 + ".0"})


def test_string_subclasses_are_not_formatted() -> None:
    """Do not invoke overridden string methods for metadata."""

    class Unsafe(str):
        """String whose formatting operation must not execute."""

        def __str__(self) -> str:
            raise AssertionError("Unsafe formatting")

    with pytest.raises(MetadataError):
        safe_metadata({"status": Unsafe("success")})


@pytest.mark.parametrize("value", [
    "NIC 199012345678", "Phone 0771234567", "Email user@example.test",
    "Name: Synthetic Person", "Address: 1 Example Road", "API key: synthetic-secret",
])
def test_masks_recognizable_synthetic_pii(value: str) -> None:
    """Mask common labeled identifiers and contact values in generated text."""
    result = redact_sensitive_text(value)
    assert "199012345678" not in result
    assert "0771234567" not in result
    assert "user@example.test" not in result
    assert "Synthetic Person" not in result
    assert "1 Example Road" not in result
    assert "synthetic-secret" not in result

"""Synthetic end-to-end tests for the reusable document pipeline."""

import asyncio
from hashlib import sha256
from io import BytesIO

import pytest
from PIL import Image

from app.ai.mock_provider import MockMultimodalProvider
from app.ai.prompt_loader import PromptArtifacts, PromptLoadError
from app.services.document_intelligence import (
    DocumentIntelligenceService, DocumentObservation,
)
from app.services.admission import AdmissionBusyError, AdmissionController
from app.ai.provider import ProviderError


def make_png() -> bytes:
    """Create a tiny synthetic document image with optional metadata."""
    with BytesIO() as stream:
        image = Image.new("RGB", (12, 8), "white")
        image.save(stream, format="PNG", pnginfo=None)
        return stream.getvalue()


async def byte_chunks(data: bytes):
    """Yield the synthetic image in chunks."""
    yield data[:11]
    yield data[11:]


def artifacts(feature: str = "F04") -> PromptArtifacts:
    """Return a synthetic feature contract for isolated offline tests."""
    return PromptArtifacts(
        feature, "1.0.0", "Synthetic instruction.", {"type": "object"},
        {}, {}, {}, {}, "gemini-3.5-flash-lite", False,
    )


class ReadyLoader:
    """Return only the configured synthetic ready feature."""

    def __init__(self, ready_feature: str = "F04") -> None:
        self.ready_feature = ready_feature

    def load(self, feature_id: str) -> PromptArtifacts:
        if feature_id != self.ready_feature:
            raise PromptLoadError("Prompt feature is not ready.")
        return artifacts(feature_id)


def _run_scenario(
    image_data: bytes,
    scenario: str,
    result: dict[str, object],
    *,
    critical: set[str] = frozenset(),
    optional: set[str] = frozenset(),
    confirmed: dict[str, str] | None = None,
    skipped: set[str] = frozenset(),
):
    """Run one fixture through real validation/preparation and F11."""
    # Fixture hash is based on the sanitized PNG that the service submits.
    from app.utils.uploads import prepare_image, read_image_stream

    async def inspect() -> bytes:
        original = await read_image_stream(byte_chunks(image_data), "image/png")
        return (await prepare_image(original)).content

    prepared = asyncio.run(inspect())
    fixture = {
        "scenario": scenario,
        "result": result,
    }
    provider = MockMultimodalProvider({
        ("F04", sha256(prepared).hexdigest(), "en"): fixture
    })

    def validate(_feature: str, raw: dict[str, object]) -> DocumentObservation:
        return DocumentObservation(
            data=raw["data"], unclear_fields=tuple(raw.get("unclear_fields", ())),
            confidence=raw["confidence"],
        )

    service = DocumentIntelligenceService(provider, ReadyLoader(), validate)
    return asyncio.run(service.analyze(
        byte_chunks(image_data), "image/png", "F04", "en",
        critical_fields=critical, optional_fields=optional,
        confirmed_values=confirmed, skipped_fields=skipped,
    ))


def test_document_flow_strips_metadata_and_runs_critical_confirmation() -> None:
    """Never return an unreadable critical value as a guessed value."""
    output = _run_scenario(
        make_png(), "uncertain",
        {"data": {"nic_number": None}, "unclear_fields": ["nic_number"], "confidence": 0.9},
        critical={"nic_number"},
    )
    assert output.source == "mock"
    assert output.confirmation.data["nic_number"] is None
    assert output.confirmation.status == "needs_clarification"
    assert output.confidence == 0.65


def test_document_flow_applies_optional_skip_without_fabrication() -> None:
    """Allow only contract-marked optional fields to be skipped."""
    output = _run_scenario(
        make_png(), "uncertain",
        {"data": {"optional_note": "unclear"}, "unclear_fields": ["optional_note"], "confidence": 0.4},
        optional={"optional_note"}, skipped={"optional_note"},
    )
    assert output.confirmation.data["optional_note"] is None
    assert output.confirmation.status == "resolved"


def test_document_flow_returns_validated_synthetic_success() -> None:
    """Return a validated offline observation with explicit mock provenance."""
    output = _run_scenario(
        make_png(), "success",
        {"data": {"document_type": "synthetic form"}, "unclear_fields": [], "confidence": 0.91},
    )
    assert output.source == "mock"
    assert output.confirmation.status == "resolved"
    assert output.confirmation.data["document_type"] == "synthetic form"
    assert output.confidence == 0.91


def test_readiness_rejection_occurs_before_image_consumption() -> None:
    """Do not accept image data for feature artifacts that are not ready."""
    consumed = False

    async def chunks():
        nonlocal consumed
        consumed = True
        yield make_png()

    service = DocumentIntelligenceService(
        MockMultimodalProvider({("F04", "0" * 64, "en"): {"scenario": "failure"}}),
        ReadyLoader("F05"), lambda *_args: None,
    )
    with pytest.raises(ProviderError, match="feature is unavailable"):
        asyncio.run(service.analyze(
            chunks(), "image/png", "F04", "en",
            critical_fields=set(), optional_fields=set(),
        ))
    assert consumed is False


def test_waiting_and_rejected_document_requests_do_not_read_images() -> None:
    """Apply admission before retaining image chunks in the shared service."""
    async def run() -> None:
        admission = AdmissionController(1, 1, 1)
        consumed = False

        async def stream():
            nonlocal consumed
            consumed = True
            yield make_png()

        service = DocumentIntelligenceService(
            MockMultimodalProvider({
                ("F04", "0" * 64, "en"): {"scenario": "failure"}
            }),
            ReadyLoader(), lambda *_args: None, admission,
        )
        async with admission.slot():
            queued = asyncio.create_task(service.analyze(
                stream(), "image/png", "F04", "en",
                critical_fields=set(), optional_fields=set(),
            ))
            while admission.counts != (1, 1):
                await asyncio.sleep(0)
            with pytest.raises(AdmissionBusyError):
                await service.analyze(
                    stream(), "image/png", "F04", "en",
                    critical_fields=set(), optional_fields=set(),
                )
            assert not consumed
            queued.cancel()
            with pytest.raises(asyncio.CancelledError):
                await queued
            assert not consumed
        assert admission.counts == (0, 0)

    asyncio.run(run())


@pytest.mark.parametrize("scenario", ["malformed", "failure"])
def test_mock_multimodal_failure_scenarios_are_controlled(scenario: str) -> None:
    """Expose explicit synthetic malformed and provider failure scenarios."""
    from app.ai.provider import ImageRequest
    from app.utils.uploads import ValidatedImage

    provider = MockMultimodalProvider({
        ("F04", sha256(b"synthetic").hexdigest(), "en"):
            {"scenario": scenario, "result": ["malformed"]}
    })
    with pytest.raises(ProviderError):
        asyncio.run(provider.generate_image(
            ImageRequest(ValidatedImage(b"synthetic", "image/png", 1, 1), "en", "F04"),
            artifacts(),
        ))

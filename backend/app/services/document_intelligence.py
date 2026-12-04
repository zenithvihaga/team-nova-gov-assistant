"""Reusable, contract-driven orchestration for future document features."""

from collections.abc import AsyncIterable, Callable, Collection, Mapping
from dataclasses import dataclass, field
import math
from typing import Literal, Protocol

from app.ai.prompt_loader import PromptArtifacts, PromptLoader
from app.ai.provider import ImageRequest, MultimodalProvider, ProviderError, TextResult
from app.config import GEMINI_MODEL
from app.services.admission import AdmissionController
from app.services.uncertainty import ConfirmationResult, resolve_uncertainty
from app.utils.uploads import ValidatedImage, prepare_image, read_image_stream

ImageFeature = Literal["F04", "F05", "F06", "F07"]
ReplyLanguage = Literal["si", "ta", "en"]
DOCUMENT_ADMISSION = AdmissionController()


@dataclass(frozen=True, repr=False)
class DocumentObservation:
    """Feature-validator output; document values are excluded from repr."""

    data: dict[str, str | None] = field(repr=False)
    unclear_fields: tuple[str, ...]
    confidence: float


class ObservationValidator(Protocol):
    """Validate feature-specific output and assign approved field semantics."""

    def __call__(
        self, feature_id: ImageFeature, raw: dict[str, object]
    ) -> DocumentObservation:
        """Return only data accepted by the feature's approved contract."""


@dataclass(frozen=True, repr=False)
class DocumentResult:
    """Internal response boundary without a validity or authenticity claim."""

    feature_id: ImageFeature
    source: Literal["mock", "gemini"]
    confirmation: ConfirmationResult = field(repr=False)
    confidence: float


class DocumentIntelligenceService:
    """Run a validated image through ready feature artifacts and F11 rules.

    Feature schemas and critical/optional field policy are supplied by approved
    callers. This service deliberately defines no production document contract.
    """

    def __init__(
        self,
        provider: MultimodalProvider,
        prompt_loader: PromptLoader,
        validator: ObservationValidator,
        admission: AdmissionController | None = None,
    ) -> None:
        self._provider = provider
        self._prompt_loader = prompt_loader
        self._validator = validator
        self._admission = admission if admission is not None else DOCUMENT_ADMISSION

    async def analyze(
        self,
        chunks: AsyncIterable[bytes],
        mime_type: str,
        feature_id: ImageFeature,
        reply_language: ReplyLanguage,
        *,
        critical_fields: Collection[str],
        optional_fields: Collection[str],
        confirmed_values: Mapping[str, str] | None = None,
        skipped_fields: Collection[str] = (),
    ) -> DocumentResult:
        """Validate readiness, sanitize image pixels, invoke provider and F11."""
        try:
            artifacts = self._prompt_loader.load(feature_id)
        except Exception:
            raise ProviderError("Document feature is unavailable.") from None
        if (
            artifacts.feature_id != feature_id
            or artifacts.model_target != GEMINI_MODEL
            or artifacts.google_search_grounding is not False
        ):
            raise ProviderError("Document feature is unavailable.")

        # The HTTP layer must cap request bodies before parser spooling occurs.
        async with self._admission.slot():
            return await self._analyze_admitted(
                chunks, mime_type, feature_id, reply_language, artifacts,
                critical_fields, optional_fields, confirmed_values, skipped_fields,
            )

    async def _analyze_admitted(
        self,
        chunks: AsyncIterable[bytes],
        mime_type: str,
        feature_id: ImageFeature,
        reply_language: ReplyLanguage,
        artifacts: PromptArtifacts,
        critical_fields: Collection[str],
        optional_fields: Collection[str],
        confirmed_values: Mapping[str, str] | None,
        skipped_fields: Collection[str],
    ) -> DocumentResult:
        """Run the request while it owns a document admission slot."""
        validated = await read_image_stream(chunks, mime_type)
        prepared = await prepare_image(validated)
        request = ImageRequest(prepared, reply_language, feature_id)
        try:
            result = await self._provider.generate_image(request, artifacts)
        except ProviderError:
            raise
        except Exception:
            raise ProviderError("Document analysis failed.") from None
        if (
            type(result) is not TextResult or type(result.data) is not dict
            or type(result.source) is not str or result.source not in {"mock", "gemini"}
        ):
            raise ProviderError("Document analysis failed.")
        try:
            observation = self._validator(feature_id, result.data)
        except Exception:
            raise ProviderError("Document analysis failed.") from None
        if (
            type(observation) is not DocumentObservation
            or type(observation.data) is not dict
            or type(observation.confidence) not in (int, float)
            or not math.isfinite(observation.confidence)
            or not 0 <= observation.confidence <= 1
        ):
            raise ProviderError("Document analysis failed.")
        observed = dict(observation.data)
        unclear = list(observation.unclear_fields)
        for name in critical_fields:
            if name not in observed:
                observed[name] = None
            if observed[name] is None and name not in unclear:
                unclear.append(name)
        confirmation = resolve_uncertainty(
            observed,
            unclear,
            reply_language,
            critical_fields=critical_fields,
            optional_fields=optional_fields,
            confirmed_values=confirmed_values,
            skipped_fields=skipped_fields,
            max_uncertain_confidence=min(observation.confidence, 0.65),
        )
        confidence = (
            min(observation.confidence, 0.65)
            if confirmation.unclear_fields else observation.confidence
        )
        return DocumentResult(feature_id, result.source, confirmation, confidence)

"""Deterministic offline provider using synthetic language-specific samples."""

import json
import hashlib
from collections.abc import Mapping

from app.ai.provider import ImageRequest, ProviderError, TextRequest, TextResult
from app.ai.prompt_loader import PromptArtifacts
from app.config import SUPPORTED_REPLY_LANGUAGES
from app.models.advisor import RawAdvisorResponse


class MockProvider:
    """Return isolated copies of caller-supplied F02 test samples."""

    def __init__(
        self, samples: Mapping[tuple[str, str], Mapping[str, object]]
    ) -> None:
        if not samples:
            raise ValueError("Mock samples are required.")
        self._samples: dict[tuple[str, str], dict[str, object]] = {}
        for key, output in samples.items():
            if type(key) is not tuple or len(key) != 2:
                raise ValueError("Invalid mock sample.")
            text, language = key
            valid_key = (
                type(text) is str and bool(text.strip())
                and type(language) is str
                and language in SUPPORTED_REPLY_LANGUAGES
            )
            if not valid_key or not isinstance(output, Mapping) or not output:
                raise ValueError("Invalid mock sample.")
            try:
                encoded = json.dumps(dict(output), allow_nan=False)
                copied = json.loads(encoded)
                self._samples[key] = RawAdvisorResponse.model_validate(
                    copied
                ).model_dump(mode="json")
            except (TypeError, ValueError, OverflowError):
                raise ValueError("Invalid mock sample.") from None

    async def generate_text(self, request: TextRequest) -> TextResult:
        """Select an exact text and language pair and return an isolated sample."""
        if type(request) is not TextRequest:
            raise ProviderError("Invalid provider request.")
        try:
            sample = self._samples[(request.text, request.reply_language)]
        except KeyError:
            raise ProviderError("No mock sample for this request.") from None
        return TextResult(data=json.loads(json.dumps(sample)), source="mock")


class MockMultimodalProvider:
    """Replay explicitly synthetic image fixtures without external requests."""

    def __init__(
        self, fixtures: Mapping[tuple[str, str, str], Mapping[str, object]]
    ) -> None:
        if not fixtures:
            raise ValueError("Synthetic image fixtures are required.")
        self._fixtures: dict[tuple[str, str, str], tuple[str, object]] = {}
        for key, fixture in fixtures.items():
            if (
                type(key) is not tuple or len(key) != 3
                or type(key[0]) is not str or key[0] not in {"F04", "F05", "F06", "F07"}
                or type(key[1]) is not str or len(key[1]) != 64
                or type(key[2]) is not str or key[2] not in SUPPORTED_REPLY_LANGUAGES
                or not isinstance(fixture, Mapping)
            ):
                raise ValueError("Invalid synthetic image fixture.")
            kind = fixture.get("scenario")
            result = fixture.get("result")
            if type(kind) is not str or kind not in {
                "success", "uncertain", "malformed", "failure"
            }:
                raise ValueError("Invalid synthetic image fixture.")
            try:
                encoded = json.dumps(result, allow_nan=False)
                copied = json.loads(encoded)
            except (TypeError, ValueError, OverflowError):
                raise ValueError("Invalid synthetic image fixture.") from None
            if kind in {"success", "uncertain"} and type(copied) is not dict:
                raise ValueError("Invalid synthetic image fixture.")
            self._fixtures[key] = (kind, copied)

    async def generate_image(
        self, request: ImageRequest, artifacts: PromptArtifacts
    ) -> TextResult:
        """Return a deterministic fixture for an exact feature/image/language key."""
        if (
            type(request) is not ImageRequest
            or type(artifacts) is not PromptArtifacts
            or artifacts.feature_id != request.feature_id
        ):
            raise ProviderError("Invalid provider request.")
        digest = hashlib.sha256(request.image.content).hexdigest()
        try:
            kind, result = self._fixtures[
                (request.feature_id, digest, request.reply_language)
            ]
        except KeyError:
            raise ProviderError("No synthetic image fixture is available.") from None
        if kind == "failure":
            raise ProviderError("Synthetic image provider failure.")
        if kind == "malformed":
            raise ProviderError("Synthetic image response is malformed.")
        return TextResult(data=json.loads(json.dumps(result)), source="mock")

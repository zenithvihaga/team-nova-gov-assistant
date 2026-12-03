"""Deterministic offline provider using synthetic language-specific samples."""

import json
from collections.abc import Mapping

from app.ai.provider import ProviderError, TextRequest, TextResult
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

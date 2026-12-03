"""Optional Google Gen AI SDK adapter for structured F02 routing."""

import asyncio
import json
from typing import Any

from app.ai.prompt_loader import PromptArtifacts
from app.ai.provider import ProviderError, TextRequest, TextResult
from app.config import GEMINI_MODEL, GOOGLE_SEARCH_GROUNDING_ENABLED, Settings


def _adapt_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert OpenAPI nullable markers to the SDK's JSON Schema form."""
    result: dict[str, Any] = {}
    for key, value in schema.items():
        if isinstance(value, dict):
            result[key] = _adapt_schema(value)
        elif isinstance(value, list):
            result[key] = [
                _adapt_schema(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            result[key] = value
    if result.pop("nullable", False):
        return {"anyOf": [result, {"type": "null"}]}
    return result


class GeminiProvider:
    """Call an injected google-genai-compatible async client safely.

    The client must be configured with the server-side API key. Tests can inject
    a deterministic fake; no provider request occurs during construction.
    """

    def __init__(
        self, client: object, artifacts: PromptArtifacts,
        timeout_seconds: float = 20, max_retries: int = 1,
    ) -> None:
        self._client = client
        self._artifacts = artifacts
        if not 0 < timeout_seconds <= 20 or max_retries not in (0, 1):
            raise ValueError("Invalid provider policy.")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries

    async def aclose(self) -> None:
        """Close the SDK async client's owned HTTP resources."""
        close = getattr(getattr(self._client, "aio", None), "aclose", None)
        if callable(close):
            await close()

    @classmethod
    def from_settings(
        cls, settings: Settings, artifacts: PromptArtifacts
    ) -> "GeminiProvider":
        """Create the official SDK client when the optional package is installed."""
        if settings.gemini_api_key is None:
            raise ProviderError("AI provider is unavailable.")
        try:
            from google import genai
        except ImportError:
            raise ProviderError("Gemini provider dependency is unavailable.") from None
        client = genai.Client(
            api_key=settings.gemini_api_key.get_secret_value(),
            http_options=genai.types.HttpOptions(
                retry_options=genai.types.HttpRetryOptions(attempts=1)
            ),
        )
        return cls(
            client, artifacts, settings.text_timeout_seconds, settings.max_retries
        )

    async def generate_text(self, request: TextRequest) -> TextResult:
        """Generate one schema-constrained response within the total budget."""
        if type(request) is not TextRequest:
            raise ProviderError("Invalid provider request.")
        models = getattr(getattr(self._client, "aio", None), "models", None)
        generate = getattr(models, "generate_content", None)
        if not callable(generate):
            raise ProviderError("AI provider is unavailable.")
        config: dict[str, object] = {
            "system_instruction": self._artifacts.system_instruction,
            "response_mime_type": "application/json",
            "response_json_schema": _adapt_schema(self._artifacts.schema),
        }
        if GOOGLE_SEARCH_GROUNDING_ENABLED:
            raise ProviderError("AI provider policy is unavailable.")
        contents = json.dumps(
            {"text": request.text, "preferred_reply_language": request.reply_language},
            ensure_ascii=False,
        )
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._timeout_seconds
        for attempt in range(self._max_retries + 1):
            try:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise TimeoutError
                response = await asyncio.wait_for(
                    generate(
                        model=GEMINI_MODEL, contents=contents, config=config
                    ),
                    timeout=remaining,
                )
                text = response.text
                value = json.loads(text)
                if type(value) is not dict:
                    raise ValueError("Invalid output")
                return TextResult(data=value, source="gemini")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                code = getattr(exc, "code", None)
                status_code = getattr(exc, "status_code", None)
                transient = code == 429 or status_code == 429 or (
                    type(code) is int and code >= 500
                ) or (type(status_code) is int and status_code >= 500)
                if attempt < self._max_retries and transient and loop.time() < deadline:
                    continue
                raise ProviderError("AI provider request failed.") from None
        raise ProviderError("AI provider request failed.")

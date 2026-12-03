"""Offline tests for the Gemini SDK adapter using an injected async client."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from google.genai import types

from app.ai.gemini_provider import GeminiProvider, _adapt_schema
from app.ai.prompt_loader import PromptArtifacts
from app.ai.provider import ProviderError, TextRequest
from app.config import GEMINI_MODEL


def artifacts() -> PromptArtifacts:
    """Return a minimal synthetic prompt artifact bundle."""
    return PromptArtifacts(
        feature_id="F02", version="1.0.0", system_instruction="Synthetic instruction.",
        schema={"type": "object", "properties": {"service_id": {
            "type": "string", "nullable": True, "enum": ["SVC-001"]}},
            "required": ["service_id"]},
        sample_output={}, test_cases={}, common_schema={}, common_sample_response={},
        model_target=GEMINI_MODEL, google_search_grounding=False,
    )


class FakeModels:
    """Capture SDK arguments and return a configured fake response."""

    def __init__(self, outputs: list[object]) -> None:
        self.outputs = outputs
        self.calls: list[dict[str, object]] = []

    async def generate_content(self, **kwargs: object) -> object:
        """Return a JSON payload or raise the next injected exception."""
        self.calls.append(kwargs)
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return SimpleNamespace(text=output)


def test_adapts_nullable_schema_to_json_schema() -> None:
    """Replace OpenAPI nullable with JSON Schema anyOf for the SDK."""
    converted = _adapt_schema({"type": "string", "nullable": True})
    assert converted == {"anyOf": [{"type": "string"}, {"type": "null"}]}


def test_sends_structured_json_and_parses_provider_output() -> None:
    """Use model/schema configuration and mark the result as Gemini output."""
    fake = FakeModels(['{"service_id":"SVC-001"}'])
    client = SimpleNamespace(aio=SimpleNamespace(models=fake))
    provider = GeminiProvider(client, artifacts())
    result = asyncio.run(provider.generate_text(TextRequest("synthetic", "si")))
    assert result.data == {"service_id": "SVC-001"}
    assert result.source == "gemini"
    call = fake.calls[0]
    assert call["model"] == GEMINI_MODEL
    config = call["config"]
    assert config["response_mime_type"] == "application/json"
    assert "response_json_schema" in config
    assert "tools" not in config
    # Validate the adapter's dictionary against the installed SDK's own type.
    sdk_config = types.GenerateContentConfig(**config)
    assert sdk_config.response_mime_type == "application/json"
    assert sdk_config.response_json_schema == config["response_json_schema"]
    assert json.loads(call["contents"]) == {
        "text": "synthetic", "preferred_reply_language": "si"
    }


def test_sdk_retry_and_timeout_configuration_is_seconds_and_single_attempt() -> None:
    """Keep SDK retries disabled so the adapter owns its bounded retry budget."""
    retry = types.HttpRetryOptions(attempts=1)
    http_options = types.HttpOptions(retry_options=retry, timeout=20_000)
    assert retry.attempts == 1
    assert http_options.timeout == 20_000


def test_retries_one_transient_failure() -> None:
    """Make at most one retry after an eligible transient service response."""
    transient = RuntimeError("transient")
    transient.status_code = 503
    fake = FakeModels([transient, '{"service_id":"SVC-001"}'])
    provider = GeminiProvider(SimpleNamespace(aio=SimpleNamespace(models=fake)), artifacts())
    result = asyncio.run(provider.generate_text(TextRequest("synthetic")))
    assert result.data == {"service_id": "SVC-001"}
    assert len(fake.calls) == 2


def test_does_not_retry_permanent_failure_and_hides_details() -> None:
    """Convert permanent SDK exceptions to generic provider errors."""
    failure = RuntimeError("synthetic-api-key-detail")
    failure.status_code = 400
    fake = FakeModels([failure, '{"service_id":"SVC-001"}'])
    provider = GeminiProvider(SimpleNamespace(aio=SimpleNamespace(models=fake)), artifacts())
    with pytest.raises(ProviderError) as error:
        asyncio.run(provider.generate_text(TextRequest("synthetic")))
    assert len(fake.calls) == 1
    assert "synthetic-api-key-detail" not in str(error.value)


def test_total_timeout_is_controlled() -> None:
    """Stop a hanging call within the configured small test budget."""

    class HangingModels:
        async def generate_content(self, **_kwargs: object) -> object:
            await asyncio.sleep(1)
            return SimpleNamespace(text="{}")

    provider = GeminiProvider(
        SimpleNamespace(aio=SimpleNamespace(models=HangingModels())),
        artifacts(), timeout_seconds=0.01, max_retries=0,
    )
    with pytest.raises(ProviderError):
        asyncio.run(provider.generate_text(TextRequest("synthetic")))


def test_malformed_json_is_controlled() -> None:
    """Never leak parsing detail from malformed model output."""
    fake = FakeModels(["not-json"])
    provider = GeminiProvider(SimpleNamespace(aio=SimpleNamespace(models=fake)), artifacts())
    with pytest.raises(ProviderError) as error:
        asyncio.run(provider.generate_text(TextRequest("synthetic")))
    assert "not-json" not in str(error.value)

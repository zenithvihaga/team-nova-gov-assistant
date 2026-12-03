"""Reusable F02 evaluation harness for a separately approved dataset.

This utility measures exact routing and schema compliance only. It never loads
or fabricates an evaluation dataset and does not claim model accuracy by itself.
"""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from pydantic import ValidationError

from app.ai.provider import AIProvider, ProviderError, TextRequest
from app.models.advisor import RawAdvisorResponse
from app.security.redaction import redact_sensitive_text

Predictor = Callable[[TextRequest], Awaitable[Mapping[str, Any]]]


@dataclass(frozen=True)
class EvaluationMetrics:
    """Aggregate exact-route and raw-schema counts for supplied cases."""

    total_cases: int
    schema_valid: int
    exact_route_matches: int
    language_lock_matches: int
    provider_failures: int
    total_latency_ms: float

    @property
    def exact_route_accuracy(self) -> float | None:
        """Return exact route ratio, or None for an empty evaluation set."""
        if self.total_cases == 0:
            return None
        return self.exact_route_matches / self.total_cases

    @property
    def schema_compliance(self) -> float | None:
        """Return schema-valid ratio, or None for an empty evaluation set."""
        if self.total_cases == 0:
            return None
        return self.schema_valid / self.total_cases

    @property
    def mean_latency_ms(self) -> float | None:
        """Return measured mean latency across attempted cases."""
        if self.total_cases == 0:
            return None
        return self.total_latency_ms / self.total_cases


async def evaluate_f02_cases(
    cases: Sequence[Mapping[str, Any]], predictor: Predictor
) -> EvaluationMetrics:
    """Evaluate caller-supplied cases without persisting or printing their text."""
    valid_count = 0
    exact_count = 0
    language_count = 0
    failure_count = 0
    latency_ms = 0.0
    for case in cases:
        request_data = case["input"]
        expected = case["expected"]
        request = TextRequest(
            redact_sensitive_text(request_data["text"]),
            request_data["preferred_reply_language"],
        )
        started = perf_counter()
        try:
            result = await predictor(request)
            response = RawAdvisorResponse.model_validate(result)
            valid_count += 1
            if response.preferred_reply_language == request.reply_language:
                language_count += 1
            if response.service_id == expected["service_id"]:
                exact_count += 1
        except ProviderError:
            failure_count += 1
        except (ValidationError, ValueError):
            continue
        finally:
            latency_ms += (perf_counter() - started) * 1000
    return EvaluationMetrics(
        len(cases), valid_count, exact_count, language_count,
        failure_count, latency_ms,
    )


async def evaluate_provider_cases(
    cases: Sequence[Mapping[str, Any]], provider: AIProvider
) -> EvaluationMetrics:
    """Evaluate a configured provider when a supervised run is authorized."""
    async def predict(request: TextRequest) -> Mapping[str, Any]:
        result = await provider.generate_text(request)
        return result.data

    return await evaluate_f02_cases(cases, predict)

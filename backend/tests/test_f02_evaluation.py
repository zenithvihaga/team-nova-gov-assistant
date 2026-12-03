"""Unit tests for the reusable F02 evaluation harness."""

import asyncio
from collections.abc import Mapping
from typing import Any

from app.ai.evaluation import EvaluationMetrics, evaluate_f02_cases
from app.ai.provider import TextRequest


def test_evaluator_measures_schema_and_exact_route_only() -> None:
    """Count valid raw responses and exact IDs for a synthetic fixture."""
    cases = [
        {"input": {"text": "synthetic one", "preferred_reply_language": "en"},
         "expected": {"service_id": "SVC-001"}},
        {"input": {"text": "synthetic two", "preferred_reply_language": "ta"},
         "expected": {"service_id": None}},
    ]

    async def predictor(request: TextRequest) -> Mapping[str, Any]:
        """Return language-locked synthetic output for the harness test."""
        return {
            "service_id": "SVC-001" if request.reply_language == "en" else None,
            "detected_language": "en",
            "preferred_reply_language": request.reply_language,
            "needs_clarification": False,
            "clarifying_questions": [],
            "voice_summary": "Synthetic output.",
            "confidence": 0.9,
        }

    metrics = asyncio.run(evaluate_f02_cases(cases, predictor))
    assert metrics.total_cases == 2
    assert metrics.schema_valid == 2
    assert metrics.exact_route_matches == 2
    assert metrics.language_lock_matches == 2
    assert metrics.provider_failures == 0
    assert metrics.mean_latency_ms is not None
    assert metrics.exact_route_accuracy == 1.0
    assert metrics.schema_compliance == 1.0


def test_evaluator_empty_data_has_no_accuracy_claim() -> None:
    """Represent a missing evaluation set without returning fabricated zeroes."""

    async def predictor(_request: TextRequest) -> Mapping[str, Any]:
        """Never called by an empty evaluation."""
        raise AssertionError("Unexpected predictor call")

    metrics = asyncio.run(evaluate_f02_cases([], predictor))
    assert metrics.exact_route_accuracy is None
    assert metrics.schema_compliance is None
    assert metrics.mean_latency_ms is None

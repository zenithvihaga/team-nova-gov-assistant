"""Parity checks between delivered AI schemas and backend response models."""

import asyncio
import os
from collections import Counter
from pathlib import Path

from app.ai.prompt_loader import PromptLoader
from app.config import Settings
from app.models.advisor import ACTIVE_SERVICE_IDS, AdvisorRequest, AdvisorResponse
from app.models.common import CommonResponse
from app.models.government_service import ServiceCatalog
from app.repositories.service_repository import DEFAULT_CATALOG_PATH
from app.repositories.service_repository import ServiceRepository


def test_delivered_common_and_f02_schemas_match_backend_models() -> None:
    """Validate the AI team's public sample and compare schema field contracts."""
    prompts_dir = Path(os.environ["AI_PROMPTS_DIR"])
    artifacts = PromptLoader(Settings(ai_prompts_dir=prompts_dir)).load("F02")
    common_fields = set(artifacts.common_schema["properties"])
    assert common_fields == set(CommonResponse.model_fields)
    assert artifacts.common_schema["properties"]["detected_language"]["enum"][-1] == "unknown"
    public_sample = artifacts.common_sample_response
    assert CommonResponse.model_validate(public_sample).feature_id == "F02"
    assert AdvisorResponse.model_validate(public_sample).status == public_sample["status"]
    assert "data" not in artifacts.schema["properties"]
    assert set(artifacts.schema["properties"]) == {
        "service_id", "detected_language", "preferred_reply_language",
        "needs_clarification", "clarifying_questions", "voice_summary", "confidence",
    }
    assert "data" in artifacts.sample_output
    assert "service_id" not in artifacts.sample_output


def test_f02_schema_and_catalog_have_identical_active_ids() -> None:
    """Keep the backend catalog aligned with the approved F02 service enum."""
    artifacts = PromptLoader(
        Settings(ai_prompts_dir=Path(os.environ["AI_PROMPTS_DIR"]))
    ).load("F02")
    schema_ids = set(artifacts.schema["properties"]["service_id"]["enum"])
    catalog = ServiceCatalog.model_validate_json(DEFAULT_CATALOG_PATH.read_bytes())
    catalog_ids = {service.service_id for service in catalog.services}
    assert schema_ids == catalog_ids == ACTIVE_SERVICE_IDS
    assert "SVC-007" not in catalog_ids


def test_delivered_evaluation_dataset_has_185_core_cases() -> None:
    """Check dataset IDs, style distribution and five cases per active service."""
    artifacts = PromptLoader(
        Settings(ai_prompts_dir=Path(os.environ["AI_PROMPTS_DIR"]))
    ).load("F02")
    data = artifacts.test_cases
    core = data["test_cases"]
    edges = data["edge_cases"]
    assert data["core_utterance_count"] == len(core) == 185
    assert len(edges) == 4
    assert len({case["id"] for case in [*core, *edges]}) == 189
    assert Counter(case["category"] for case in core) == {
        "sinhala": 37, "tamil": 37, "english": 37,
        "singlish": 37, "tanglish": 37,
    }
    assert set(case["expected"]["service_id"] for case in core) == ACTIVE_SERVICE_IDS
    assert all(count == 5 for count in Counter(
        case["expected"]["service_id"] for case in core
    ).values())
    assert all(case["expected"]["service_id"] != "SVC-007" for case in core)


def test_offline_mock_evaluation_replays_core_and_edges() -> None:
    """Measure fixture replay only; this is not Gemini routing accuracy."""
    from app.ai.evaluation import evaluate_provider_cases
    from app.api.dependencies import _mock_provider

    artifacts = PromptLoader(
        Settings(ai_prompts_dir=Path(os.environ["AI_PROMPTS_DIR"]))
    ).load("F02")
    core = artifacts.test_cases["test_cases"]
    edges = artifacts.test_cases["edge_cases"]
    provider = _mock_provider([*core, *edges])
    core_metrics = asyncio.run(evaluate_provider_cases(core, provider))
    edge_metrics = asyncio.run(evaluate_provider_cases(edges, provider))
    assert (core_metrics.total_cases, core_metrics.schema_valid) == (185, 185)
    assert core_metrics.exact_route_matches == 185
    assert core_metrics.language_lock_matches == 185
    assert core_metrics.provider_failures == 0
    assert (edge_metrics.total_cases, edge_metrics.schema_valid) == (4, 4)
    assert edge_metrics.exact_route_matches == 4
    assert edge_metrics.language_lock_matches == 4
    assert edge_metrics.provider_failures == 0


def test_f02_client_request_is_strict() -> None:
    """Reject unexpected client properties and whitespace-only text."""
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        AdvisorRequest.model_validate({
            "text": "synthetic", "preferred_reply_language": "en", "service_id": "SVC-001"
        })
    with pytest.raises(ValidationError):
        AdvisorRequest.model_validate({"text": "  ", "preferred_reply_language": "en"})


def test_all_delivered_cases_run_through_real_mock_adapter() -> None:
    """Exercise core and edge fixtures without claiming model accuracy."""
    from app.api.dependencies import get_advisor_service
    from app.config import get_settings

    artifacts = PromptLoader(
        Settings(ai_prompts_dir=Path(os.environ["AI_PROMPTS_DIR"]))
    ).load("F02")
    core = artifacts.test_cases["test_cases"]
    edges = artifacts.test_cases["edge_cases"]
    cases = [*core, *edges]
    get_settings.cache_clear()
    get_advisor_service.cache_clear()
    service = get_advisor_service()
    repository = ServiceRepository()
    assert len(core) == 185
    assert len(edges) == 4
    assert len(cases) == 189
    try:
        for case in cases:
            request_data = case["input"]
            expected = case["expected"]
            response = asyncio.run(service.advise(
                AdvisorRequest(
                    text=request_data["text"],
                    preferred_reply_language=request_data["preferred_reply_language"],
                ), repository,
            ))
            assert response.preferred_reply_language == expected["preferred_reply_language"]
            assert response.detected_language == expected["detected_language"]
            if "service_id" in expected:
                actual_id = (
                    None if response.data is None else response.data.service_id
                )
                assert actual_id == expected["service_id"]
            if "needs_clarification" in expected:
                assert response.status == (
                    "needs_clarification" if expected["needs_clarification"]
                    else ("success" if expected.get("service_id") else "out_of_scope")
                )
            if "must_not_echo_nic" in expected:
                assert expected["must_not_echo_nic"] not in response.model_dump_json()
            assert "SVC-007" not in response.model_dump_json()
    finally:
        get_advisor_service.cache_clear()
        get_settings.cache_clear()

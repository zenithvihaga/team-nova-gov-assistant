"""Dependency providers for shared backend services."""

import logging
from functools import lru_cache

from fastapi import HTTPException, status

from app.ai.gemini_provider import GeminiProvider
from app.ai.mock_provider import MockProvider
from app.ai.prompt_loader import PromptLoadError, PromptLoader
from app.ai.provider import AIProvider, ProviderError
from app.config import get_settings
from app.repositories.service_repository import CatalogLoadError, ServiceRepository
from app.security.redaction import redact_sensitive_text
from app.services.advisor_service import AdvisorService

logger = logging.getLogger(__name__)


def _mock_provider(test_cases: object) -> MockProvider:
    """Create exact-text fixtures from approved, synthetic F02 test cases."""
    if type(test_cases) is not list:
        raise ProviderError("AI provider is unavailable.")
    samples: dict[tuple[str, str], dict[str, object]] = {}
    for case in test_cases:
        if type(case) is not dict:
            continue
        request = case.get("input")
        expected = case.get("expected")
        if type(request) is not dict or type(expected) is not dict:
            continue
        language = request.get("preferred_reply_language")
        text = request.get("text")
        if type(language) is not str or type(text) is not str:
            continue
        summaries = {
            "en": "I found a matching service.",
            "si": "සේවාව හඳුනා ගත්තා.",
            "ta": "சேவை கண்டறியப்பட்டது.",
        }
        questions = {
            "en": "Which passport service do you need?",
            "si": "ඔබට අවශ්‍ය සේවාව කුමක්ද?",
            "ta": "எந்த சேவை தேவை?",
        }
        needs_clarification = expected.get("needs_clarification") is True
        if expected.get("service_id") is None:
            if needs_clarification:
                summaries = {
                    "en": "Please clarify which service you need.",
                    "si": "අවශ්‍ය සේවාව පැහැදිලි කරන්න.",
                    "ta": "தேவையான சேவையை தெளிவுபடுத்தவும்.",
                }
            else:
                summaries = {
                    "en": "I can guide only on supported government services.",
                    "si": "සහාය දක්වන රජයේ සේවාවන්ට පමණක් මඟ පෙන්වයි.",
                    "ta": "ஆதரிக்கப்படும் அரசு சேவைகளுக்கு மட்டும் வழிகாட்டுகிறது.",
                }
        if language not in summaries:
            continue
        samples[(redact_sensitive_text(text), language)] = {
            "service_id": expected.get("service_id"),
            "detected_language": expected.get("detected_language", "unknown"),
            "preferred_reply_language": language,
            "needs_clarification": needs_clarification,
            "clarifying_questions": [questions[language]] if needs_clarification else [],
            "voice_summary": summaries[language],
            "confidence": 0.5 if needs_clarification else 0.9,
        }
    return MockProvider(samples)


@lru_cache(maxsize=1)
def get_advisor_service() -> AdvisorService:
    """Build F02 with configured prompt artifacts and provider mode."""
    settings = get_settings()
    try:
        artifacts = PromptLoader(settings).load("F02")
        if settings.ai_provider == "gemini":
            provider: AIProvider = GeminiProvider.from_settings(settings, artifacts)
        else:
            core = artifacts.test_cases.get("test_cases")
            edges = artifacts.test_cases.get("edge_cases", [])
            if type(core) is not list or type(edges) is not list:
                raise ProviderError("AI provider is unavailable.")
            provider = _mock_provider([*core, *edges])
        return AdvisorService(provider, artifacts)
    except (PromptLoadError, ProviderError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI advisor is temporarily unavailable.",
        ) from None


@lru_cache(maxsize=1)
def get_service_repository() -> ServiceRepository:
    """Provide a reusable validated government service repository."""
    try:
        return ServiceRepository()
    except CatalogLoadError as exc:
        logger.exception("Failed to initialize the service repository.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Government service information is temporarily unavailable.",
        ) from exc

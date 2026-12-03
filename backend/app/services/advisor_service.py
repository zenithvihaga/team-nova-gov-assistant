"""Application service orchestrating safe F02 routing and catalog lookup."""

import logging
import time

from pydantic import ValidationError

from app.ai.prompt_loader import PromptArtifacts
from app.ai.provider import AIProvider, ProviderError, TextRequest, TextResult
from app.config import GEMINI_MODEL
from app.models.advisor import AdvisorRequest, AdvisorResponse, RawAdvisorResponse
from app.repositories.service_repository import ServiceRepository
from app.security.redaction import log_event, new_request_id, redact_sensitive_text

_LOGGER = logging.getLogger(__name__)
_DISCLAIMER = {
    "en": "Confirm information with the official office.",
    "si": "තොරතුරු නිල කාර්යාලයෙන් තහවුරු කරගන්න.",
    "ta": "தகவல்களை அதிகாரப்பூர்வ அலுவலகத்தில் உறுதிப்படுத்தவும்.",
}


class AdvisorService:
    """Route citizen text and enrich only from the backend catalog."""

    def __init__(self, provider: AIProvider, artifacts: PromptArtifacts) -> None:
        self._provider = provider
        self._artifacts = artifacts

    async def aclose(self) -> None:
        """Close an async provider client when it owns one."""
        close = getattr(self._provider, "aclose", None)
        if callable(close):
            await close()

    async def advise(
        self, request: AdvisorRequest, repository: ServiceRepository
    ) -> AdvisorResponse:
        """Validate provider output, perform catalog lookup, and respond."""
        request_id = new_request_id()
        started = time.monotonic()
        try:
            safe_text = redact_sensitive_text(request.text)
            try:
                result = await self._provider.generate_text(
                    TextRequest(safe_text, request.preferred_reply_language)
                )
            except ProviderError:
                raise
            except Exception:
                raise ProviderError("AI provider request failed.") from None
            self._validate_result(result)
            raw = RawAdvisorResponse.model_validate(result.data)
            if raw.preferred_reply_language != request.preferred_reply_language:
                raise ValueError("Language lock mismatch")

            safe_summary = redact_sensitive_text(raw.voice_summary)
            questions = [
                redact_sensitive_text(item)
                for item in raw.clarifying_questions
            ]
            questions_redacted = any(
                cleaned != original
                for cleaned, original in zip(questions, raw.clarifying_questions)
            )
            department, data, outcome = self._catalog_result(raw, repository)
            response = AdvisorResponse(
                contract_version="1.0.0",
                feature_id="F02",
                request_id=request_id,
                status=outcome,
                detected_language=raw.detected_language,
                preferred_reply_language=raw.preferred_reply_language,
                department=department,
                # This reports actual masking only; it does not claim broad PII detection.
                pii_redacted=(
                    safe_text != request.text
                    or safe_summary != raw.voice_summary
                    or questions_redacted
                ),
                confidence=raw.confidence,
                voice_summary=safe_summary,
                data=data,
                unclear_fields=[],
                clarifying_questions=questions,
                disclaimer=_DISCLAIMER[request.preferred_reply_language],
            )
            self._log_result(request_id, outcome, result, started)
            return response
        except (ValidationError, ValueError):
            raise ProviderError("AI provider returned an invalid response.") from None

    @staticmethod
    def _validate_result(result: object) -> None:
        """Reject malformed provider wrappers without formatting their values."""
        if type(result) is not TextResult or type(result.data) is not dict:
            raise ValueError("Invalid provider result")
        if type(result.source) is not str or result.source not in ("mock", "gemini"):
            raise ValueError("Invalid provider result")

    @staticmethod
    def _catalog_result(
        raw: RawAdvisorResponse, repository: ServiceRepository
    ) -> tuple[str, dict[str, object] | None, str]:
        """Build public data exclusively from validated catalog records."""
        if raw.service_id is None:
            status_value = (
                "needs_clarification" if raw.needs_clarification else "out_of_scope"
            )
            return "UNKNOWN", None, status_value

        service = repository.get_service(raw.service_id)
        if service is None:
            raise ValueError("Service is not in the catalog")
        verified = service.verification_status == "verified"
        data: dict[str, object] = {
            "service_id": service.service_id,
            "service_name": service.name,
            "verification_status": service.verification_status,
            "mode": service.mode,
            "mode_verification_status": service.mode_verification_status,
            "service_description": service.description,
            "steps": service.procedure if verified else None,
            "required_documents": service.required_documents if verified else None,
            "eligibility": service.eligibility if verified else None,
            "fees": service.fees if verified else None,
            "office_hours": None,
        }
        return service.department_code or "UNKNOWN", data, "success"

    def _log_result(
        self, request_id: str, outcome: str, result: TextResult, started: float
    ) -> None:
        """Write only validated, allowlisted operational metadata."""
        model_version = "mock" if result.source == "mock" else GEMINI_MODEL
        log_event(_LOGGER, {
            "request_id": request_id,
            "feature_id": "F02",
            "status": outcome,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
            "model_version": model_version,
            "prompt_version": self._artifacts.version,
        })

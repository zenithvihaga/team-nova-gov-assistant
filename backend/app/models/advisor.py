"""Request, raw-router and public-response contracts for F02."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.common import CommonResponse, DetectedLanguage, ReplyLanguage

ACTIVE_SERVICE_IDS = frozenset(
    f"SVC-{number:03d}" for number in (*range(1, 7), *range(8, 39))
)


class AdvisorRequest(BaseModel):
    """Client-supplied text and persisted reply-language preference."""

    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(min_length=1, max_length=10_000)
    preferred_reply_language: ReplyLanguage

    @field_validator("text")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        """Reject whitespace-only requests while preserving the original text."""
        if not value.strip():
            raise ValueError("Text must not be empty.")
        return value


class RawAdvisorResponse(BaseModel):
    """Untrusted seven-field F02 response returned by a text provider."""

    model_config = ConfigDict(extra="forbid", strict=True)

    service_id: str | None
    detected_language: DetectedLanguage
    preferred_reply_language: ReplyLanguage
    needs_clarification: bool
    clarifying_questions: list[str] = Field(max_length=2)
    voice_summary: str
    confidence: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)

    @field_validator("service_id")
    @classmethod
    def validate_active_service(cls, value: str | None) -> str | None:
        """Reject retired and unknown IDs before any catalog access."""
        if value is not None and value not in ACTIVE_SERVICE_IDS:
            raise ValueError("Unknown service ID.")
        return value

    @field_validator("clarifying_questions")
    @classmethod
    def validate_questions(cls, value: list[str]) -> list[str]:
        """Require concise, nonblank string questions."""
        if any(type(item) is not str or not item.strip() or len(item) > 500 for item in value):
            raise ValueError("Invalid clarification question.")
        return value

    @field_validator("voice_summary")
    @classmethod
    def validate_summary(cls, value: str) -> str:
        """Reject blank or excessively large guidance text."""
        if not value.strip() or len(value) > 2_000:
            raise ValueError("Invalid voice summary.")
        return value

    @model_validator(mode="after")
    def validate_routing_semantics(self) -> "RawAdvisorResponse":
        """Enforce language lock and service/clarification consistency."""
        if self.service_id is not None and self.needs_clarification:
            raise ValueError("A selected service cannot require clarification.")
        if self.needs_clarification and not self.clarifying_questions:
            raise ValueError("Clarification requires at least one question.")
        if not self.needs_clarification and self.clarifying_questions:
            raise ValueError("Questions require clarification status.")
        if self.needs_clarification and self.confidence > 0.65:
            raise ValueError("Clarification confidence is too high.")
        return self


class AdvisorData(BaseModel):
    """Catalog-derived details, with unknown government facts kept nullable."""

    model_config = ConfigDict(extra="forbid", strict=True)

    service_id: str
    service_name: str = Field(min_length=1)
    verification_status: Literal["pending", "verified", "verified_catalog"]
    mode: str | None = None
    mode_verification_status: Literal["provisional", "verified"] = "provisional"
    service_description: str | None = None
    steps: list[str] | None = None
    required_documents: list[str] | None = None
    eligibility: list[str] | None = None
    fees: str | None = None
    office_hours: str | None = None

    @field_validator("service_id")
    @classmethod
    def require_active_id(cls, value: str) -> str:
        """Reject retired or unknown public service IDs."""
        if value not in ACTIVE_SERVICE_IDS:
            raise ValueError("Unknown service ID.")
        return value


class AdvisorResponse(CommonResponse):
    """Validated public API response using backend-owned metadata."""

    data: AdvisorData | None


class AdvisorErrorDetails(BaseModel):
    """Safe machine-readable information about a failed advisor request."""

    model_config = ConfigDict(extra="forbid", strict=True)

    code: Literal["INVALID_REQUEST", "AI_UNAVAILABLE", "ADVISOR_UNAVAILABLE"]
    message: str = Field(min_length=1)
    retryable: bool


class AdvisorErrorResponse(BaseModel):
    """Error envelope with backend-generated request metadata."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: Literal["1.0.0"] = "1.0.0"
    feature_id: Literal["F02"] = "F02"
    request_id: str = Field(min_length=1)
    status: Literal["error"] = "error"
    data: None = None
    error: AdvisorErrorDetails

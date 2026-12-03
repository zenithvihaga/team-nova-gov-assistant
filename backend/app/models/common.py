"""Canonical public response envelope shared by backend features."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DetectedLanguage = Literal["si", "ta", "en", "singlish", "tanglish", "unknown"]
ReplyLanguage = Literal["si", "ta", "en"]
Department = Literal[
    "DMT", "IMMIGRATION", "DS_GN", "RGD_LAND", "LOCAL_GOV", "OTHER_GOV", "UNKNOWN"
]
ResponseStatus = Literal["success", "needs_clarification", "out_of_scope", "error"]


class CommonError(BaseModel):
    """Optional canonical error details with controlled public text."""

    model_config = ConfigDict(extra="forbid", strict=True)

    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    retryable: bool


class CommonResponse(BaseModel):
    """Server-owned metadata and user-facing content for an API response."""

    model_config = ConfigDict(extra="forbid", strict=True)

    contract_version: str = Field(min_length=1)
    feature_id: Literal["F01", "F02", "F03", "F04", "F05", "F06", "F07", "F08", "F09", "F10", "F11"]
    request_id: str = Field(min_length=1)
    status: ResponseStatus
    detected_language: DetectedLanguage
    preferred_reply_language: ReplyLanguage
    department: Department
    pii_redacted: bool
    confidence: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    voice_summary: str = Field(min_length=1)
    data: dict[str, object] | None
    unclear_fields: list[str]
    clarifying_questions: list[str]
    disclaimer: str = Field(min_length=1)
    error: CommonError | None = None

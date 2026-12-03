"""Validated process settings and fixed policies for future AI integration."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Final, Literal, Self
from unicodedata import category

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

# Provisional model identifier from the shared API contract.
GEMINI_MODEL: Final = "gemini-3.5-flash-lite"
GOOGLE_SEARCH_GROUNDING_ENABLED: Final = False
ALLOW_MOCK_FALLBACK: Final = False

SUPPORTED_REPLY_LANGUAGES: Final = frozenset({"si", "ta", "en"})
SUPPORTED_IMAGE_MIME_TYPES: Final = frozenset({"image/jpeg", "image/png", "image/webp"})

# Decimal MB (1 MB = 1,000,000 bytes) is provisional pending cross-team confirmation.
MAX_IMAGE_BYTES: Final = 5_000_000
MAX_IMAGE_PIXELS: Final = 20_000_000
MAX_AUDIO_BYTES: Final = 10_000_000
MAX_AUDIO_DURATION_SECONDS: Final = 60

_MAX_TEXT_TIMEOUT: Final = 20
_MAX_MEDIA_TIMEOUT: Final = 30
_MAX_RETRIES: Final = 1

# Common example credentials, compared without case, separators or punctuation.
_PLACEHOLDER_KEYS = frozenset({
    "apikey", "changeme", "dummy", "dummyapikey", "dummykey",
    "example", "exampleapikey", "examplekey",
    "fake", "fakeapikey", "fakekey", "geminiapikey", "insertapikeyhere", "none", "null",
    "pasteyourapikeyhere", "placeholder", "replaceit", "replaceme",
    "replacewithyourapikey", "replacewithyourgeminiapikey", "replacewithyourkey",
    "sample", "test", "testapikey",
    "testkey", "todo", "yourapikey", "yourapikeyhere", "yourgeminiapikey",
    "yourgeminiapikeyhere", "yourkey", "yourkeyhere",
})


def _is_placeholder_key(key: str) -> bool:
    """Recognize example credentials without normalizing the stored key."""
    if key.startswith("<") and key.endswith(">"):
        return True
    if key.startswith("${") and key.endswith("}"):
        return True
    marker = "".join(char for char in key.casefold() if char.isalnum())
    return not marker or marker in _PLACEHOLDER_KEYS or set(marker) == {"x"}


class Settings(BaseSettings):
    """Read environment variables on construction. A dotenv file is opt-in."""

    model_config = SettingsConfigDict(
        env_file=None, env_file_encoding="utf-8", hide_input_in_errors=True,
        extra="forbid", frozen=True,
    )

    ai_provider: Literal["mock", "gemini"] = "mock"
    gemini_api_key: Annotated[SecretStr | None, Field(repr=False)] = None
    ai_prompts_dir: Path = _REPOSITORY_ROOT / "ai_prompts"
    text_timeout_seconds: float = Field(
        default=_MAX_TEXT_TIMEOUT, gt=0, le=_MAX_TEXT_TIMEOUT, allow_inf_nan=False,
    )
    media_timeout_seconds: float = Field(
        default=_MAX_MEDIA_TIMEOUT, gt=0, le=_MAX_MEDIA_TIMEOUT, allow_inf_nan=False,
    )
    max_retries: int = Field(default=_MAX_RETRIES, ge=0, le=_MAX_RETRIES)

    @field_validator("text_timeout_seconds", "media_timeout_seconds", "max_retries", mode="before")
    @classmethod
    def reject_boolean_numbers(cls, value: object) -> object:
        """Reject booleans before numeric coercion turns them into zero or one."""
        if isinstance(value, bool):
            raise ValueError("A numeric setting cannot be a boolean.")
        return value

    @field_validator("ai_prompts_dir", mode="before")
    @classmethod
    def resolve_prompts_dir(cls, value: object) -> Path:
        """Anchor trusted administrator paths at the repository, without probing the directory."""
        if not isinstance(value, (str, Path)):
            raise ValueError("AI_PROMPTS_DIR must be a filesystem path.")
        raw = str(value)
        if not raw.strip() or any(ord(char) < 32 or ord(char) == 127 for char in raw):
            raise ValueError(
                "AI_PROMPTS_DIR must contain a nonempty path without control characters."
            )
        if "://" in raw or raw.lower().startswith("file:"):
            raise ValueError("AI_PROMPTS_DIR must be a filesystem path.")

        path = Path(raw)
        if os.name == "nt":
            # Windows accepts drive-relative and root-only paths whose meaning depends on the CWD.
            if (path.anchor and not path.is_absolute()) or os.path.isreserved(raw):
                raise ValueError("AI_PROMPTS_DIR must be an absolute or repository-relative path.")
        return Path(os.path.normpath(_REPOSITORY_ROOT / path))

    @model_validator(mode="after")
    def require_gemini_credential(self) -> Self:
        """Reject unusable Gemini keys without changing the supplied secret."""
        if self.ai_provider == "mock":
            return self

        secret = self.gemini_api_key
        key = secret.get_secret_value() if secret is not None else ""
        has_invalid_character = any(
            char.isspace() or category(char) in {"Cc", "Cf"} for char in key
        )
        if has_invalid_character or _is_placeholder_key(key):
            raise ValueError("Gemini mode requires a non-placeholder GEMINI_API_KEY.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load settings on first use and reuse the validated instance."""
    return Settings()

"""Typed F02 text interface, independent of HTTP and provider SDKs."""

from dataclasses import dataclass, field
from typing import Literal, Protocol

from app.config import SUPPORTED_REPLY_LANGUAGES
from app.ai.prompt_loader import PromptArtifacts
from app.utils.uploads import ValidatedImage


class ProviderError(RuntimeError):
    """A safe failure description suitable for a caller to handle."""


@dataclass(frozen=True)
class TextRequest:
    """One F02 routing request with user text excluded from repr."""

    text: str = field(repr=False)
    reply_language: Literal["si", "ta", "en"] = "en"
    feature_id: Literal["F02"] = "F02"

    def __post_init__(self) -> None:
        if type(self.text) is not str or not self.text.strip() or len(self.text) > 10_000:
            raise ValueError("Invalid text request.")
        if (
            type(self.reply_language) is not str
            or self.reply_language not in SUPPORTED_REPLY_LANGUAGES
        ):
            raise ValueError("Invalid reply language.")
        if type(self.feature_id) is not str or self.feature_id != "F02":
            raise ValueError("Unsupported feature.")


@dataclass(frozen=True)
class TextResult:
    """Provider output requiring downstream schema and semantic validation."""

    data: dict[str, object] = field(repr=False)
    source: Literal["mock", "gemini"] = "mock"


class AIProvider(Protocol):
    """Generate a raw F02 result; callers own final public-response validation."""

    async def generate_text(self, request: TextRequest) -> TextResult:
        """Return provider output or raise a controlled ProviderError."""


@dataclass(frozen=True)
class ImageRequest:
    """Validated image request with sensitive content excluded from repr."""

    image: ValidatedImage = field(repr=False)
    reply_language: Literal["si", "ta", "en"] = "en"
    feature_id: Literal["F04", "F05", "F06", "F07"] = "F04"

    def __post_init__(self) -> None:
        if type(self.image) is not ValidatedImage:
            raise ValueError("Invalid image request.")
        if (
            type(self.reply_language) is not str
            or self.reply_language not in SUPPORTED_REPLY_LANGUAGES
            or type(self.feature_id) is not str
            or self.feature_id not in {"F04", "F05", "F06", "F07"}
        ):
            raise ValueError("Unsupported image request.")


class MultimodalProvider(Protocol):
    """Future image-capable provider boundary for ready F04-F07 contracts."""

    async def generate_image(
        self, request: ImageRequest, artifacts: PromptArtifacts
    ) -> TextResult:
        """Return an untrusted structured image result or controlled error."""

"""Exercise configuration with isolated environments and synthetic values only."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from app import config
from app.config import Settings, get_settings


BACKEND_DIR = Path(__file__).resolve().parents[1]
SYNTHETIC_KEY = "synthetic-only-7d4c19"


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate process settings and clear cached values on both sides of each test."""
    # A child Python process on Windows needs the system directory. No app
    # settings are inherited, inspected, or saved for later restoration.
    environment = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
    monkeypatch.setattr(os, "environ", environment)
    get_settings.cache_clear()
    try:
        yield
    finally:
        get_settings.cache_clear()


def test_default_mock_configuration() -> None:
    """Load mock defaults without credentials or a dotenv file."""
    settings = get_settings()
    assert settings.ai_provider == "mock"
    assert settings.gemini_api_key is None
    assert settings.ai_prompts_dir == BACKEND_DIR.parent / "ai_prompts"
    assert settings.text_timeout_seconds == 20
    assert settings.media_timeout_seconds == 30
    assert settings.max_retries == 1
    assert Settings.model_config["env_file"] is None
    assert config.GEMINI_MODEL == "gemini-3.5-flash-lite"


@pytest.mark.parametrize("provider", ["", "auto", "GEMINI", "unknown"])
def test_rejects_unsupported_provider(monkeypatch: pytest.MonkeyPatch, provider: str) -> None:
    """Reject provider names outside the two documented modes."""
    monkeypatch.setenv("AI_PROVIDER", provider)
    with pytest.raises(ValidationError):
        get_settings()


@pytest.mark.parametrize("key", [
    None, "", " \t ", "changeme", " CHANGE_ME ", "your-gemini-api-key-here",
    "Replace_With_Your_API_Key", "<your token>", "${GEMINI_API_KEY}", "*****",
])
def test_gemini_requires_non_placeholder_key(
    monkeypatch: pytest.MonkeyPatch,
    key: str | None,
) -> None:
    """Reject missing keys and recognizable placeholder credentials in Gemini mode."""
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    if key is not None:
        monkeypatch.setenv("GEMINI_API_KEY", key)
    with pytest.raises(ValidationError, match="requires a non-placeholder GEMINI_API_KEY"):
        get_settings()


def test_gemini_masks_synthetic_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the exact key available to the provider while masking public representations."""
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", SYNTHETIC_KEY)
    settings = get_settings()
    assert settings.ai_provider == "gemini"
    assert isinstance(settings.gemini_api_key, SecretStr)
    assert settings.gemini_api_key.get_secret_value() == SYNTHETIC_KEY
    assert SYNTHETIC_KEY not in repr(settings)
    assert SYNTHETIC_KEY not in str(settings.gemini_api_key)
    assert SYNTHETIC_KEY not in settings.model_dump_json()


@pytest.mark.parametrize("variable,bad_value", [
    ("AI_PROVIDER", "synthetic-invalid-provider"),
    ("TEXT_TIMEOUT_SECONDS", "synthetic-invalid-time"),
    ("AI_PROMPTS_DIR", "https://synthetic.invalid/prompts"),
    ("GEMINI_API_KEY", "<synthetic-secret>"),
])
def test_textual_errors_hide_inputs_and_secrets(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    variable: str,
    bad_value: str,
) -> None:
    """Keep invalid inputs and credentials out of error text and captured logs."""
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", SYNTHETIC_KEY)
    monkeypatch.setenv(variable, bad_value)
    with pytest.raises(ValidationError) as caught:
        get_settings()
    for rendered in (str(caught.value), repr(caught.value), caplog.text):
        assert bad_value not in rendered
        assert SYNTHETIC_KEY not in rendered
        assert "input_value=" not in rendered


def test_fixed_media_language_and_provider_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep fixed policies outside the set of configurable environment fields."""
    for variable in ("GOOGLE_SEARCH_GROUNDING_ENABLED", "ALLOW_MOCK_FALLBACK"):
        monkeypatch.setenv(variable, "true")
    monkeypatch.setenv("MAX_IMAGE_BYTES", "999999999")
    settings = get_settings()
    assert settings.ai_provider == "mock"
    assert config.GOOGLE_SEARCH_GROUNDING_ENABLED is False
    assert config.ALLOW_MOCK_FALLBACK is False
    assert config.SUPPORTED_REPLY_LANGUAGES == {"si", "ta", "en"}
    assert config.SUPPORTED_IMAGE_MIME_TYPES == {"image/jpeg", "image/png", "image/webp"}
    assert (config.MAX_IMAGE_BYTES, config.MAX_IMAGE_PIXELS) == (5_000_000, 20_000_000)
    assert (config.MAX_AUDIO_BYTES, config.MAX_AUDIO_DURATION_SECONDS) == (10_000_000, 60)
    fixed_policy_names = {
        "google_search_grounding_enabled", "allow_mock_fallback", "max_image_bytes",
    }
    assert fixed_policy_names.isdisjoint(Settings.model_fields)


@pytest.mark.parametrize("field,maximum", [
    ("text_timeout_seconds", 20), ("media_timeout_seconds", 30),
])
def test_timeout_bounds(monkeypatch: pytest.MonkeyPatch, field: str, maximum: int) -> None:
    """Accept positive timeouts through the ceiling and reject invalid or nonfinite values."""
    for valid in (0.01, maximum):
        monkeypatch.setenv(field.upper(), str(valid))
        assert getattr(Settings(), field) == valid
    for invalid in ("0", "-0.01", str(maximum + 0.01), "nan", "inf", "-inf", "1e999", "bad"):
        monkeypatch.setenv(field.upper(), invalid)
        with pytest.raises(ValidationError):
            Settings()


@pytest.mark.parametrize("retries", ["-1", "2", "1.5", "nan", "inf", "abc"])
def test_invalid_retry_values(monkeypatch: pytest.MonkeyPatch, retries: str) -> None:
    """Reject retry counts outside the allowed range or without an integer value."""
    monkeypatch.setenv("MAX_RETRIES", retries)
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize("value", [0, 1])
def test_retry_boundaries(monkeypatch: pytest.MonkeyPatch, value: int) -> None:
    """Accept both allowed retry counts when read from the environment."""
    monkeypatch.setenv("MAX_RETRIES", str(value))
    assert get_settings().max_retries == value


@pytest.mark.parametrize("field", ["max_retries", "media_timeout_seconds", "text_timeout_seconds"])
def test_numeric_fields_reject_booleans(field: str) -> None:
    """Reject boolean inputs that would otherwise coerce to zero or one."""
    with pytest.raises(ValidationError):
        Settings(**{field: True})


def test_paths_resolve_independently_of_cwd(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Anchor relative paths at the repository and accept absent absolute directories."""
    monkeypatch.chdir(tmp_path)
    assert Settings().ai_prompts_dir == BACKEND_DIR.parent / "ai_prompts"
    monkeypatch.setenv("AI_PROMPTS_DIR", "synthetic/subdir/../prompts")
    assert Settings().ai_prompts_dir == BACKEND_DIR.parent / "synthetic" / "prompts"
    absent = tmp_path / "not-created"
    monkeypatch.setenv("AI_PROMPTS_DIR", str(absent))
    assert Settings().ai_prompts_dir == absent
    assert not absent.exists()


@pytest.mark.parametrize("value", [
    "", "  ", "a\x00b", "a\nb", "https://invalid.test/f", "file:/tmp/test",
])
def test_malformed_prompt_paths(value: str) -> None:
    """Reject empty paths, control characters and URLs."""
    with pytest.raises(ValidationError):
        Settings(ai_prompts_dir=value)


@pytest.mark.skipif(os.name != "nt", reason="Windows filesystem syntax")
@pytest.mark.parametrize("value", ["C:relative", r"\rooted", "bad?name", "bad|name"])
def test_malformed_windows_prompt_paths(value: str) -> None:
    """Reject drive-relative, rooted-only and reserved-character Windows paths."""
    with pytest.raises(ValidationError):
        Settings(ai_prompts_dir=value)


def test_settings_cache_and_retry_after_invalid_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cache only successful loads and refresh environment values when cleared."""
    monkeypatch.setenv("AI_PROVIDER", "invalid")
    with pytest.raises(ValidationError):
        get_settings()
    monkeypatch.setenv("AI_PROVIDER", "mock")
    first = get_settings()
    monkeypatch.setenv("TEXT_TIMEOUT_SECONDS", "3")
    assert get_settings() is first
    assert first.text_timeout_seconds == 20
    get_settings.cache_clear()
    assert get_settings().text_timeout_seconds == 3


def test_explicit_synthetic_env_file_and_process_precedence(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Load dotenv only on request and give process settings precedence."""
    # Deliberately use a synthetic filename. Never look up a developer's .env.
    env_file = tmp_path / "synthetic-settings.env"
    env_file.write_text(
        f"AI_PROVIDER=gemini\nGEMINI_API_KEY={SYNTHETIC_KEY}\nTEXT_TIMEOUT_SECONDS=3\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    assert Settings().ai_provider == "mock"
    monkeypatch.setenv("TEXT_TIMEOUT_SECONDS", "5")
    settings = Settings(_env_file=env_file)
    assert settings.ai_provider == "gemini"
    assert settings.gemini_api_key.get_secret_value() == SYNTHETIC_KEY
    assert settings.text_timeout_seconds == 5


def test_imports_are_lazy_in_a_fresh_process() -> None:
    """Defer validation until first settings access, even when the application is imported."""
    script = """
from pydantic import ValidationError
from app.config import get_settings
from app.main import app
assert get_settings.cache_info().currsize == 0
try:
    get_settings()
except ValidationError:
    pass
else:
    raise AssertionError("Expected invalid provider to fail on first use")
"""
    child = subprocess.run(
        [sys.executable, "-B", "-c", script], cwd=BACKEND_DIR,
        env={**os.environ, "AI_PROVIDER": "synthetic-invalid"}, capture_output=True,
        text=True, timeout=30, check=False,
    )
    assert child.returncode == 0, child.stderr


@pytest.mark.parametrize("value", [
    " synthetic-review", "synthetic-review ", "synthetic-review extra",
    "synthetic-review\tpart", "synthetic-review\n", "synthetic-review\rpart",
    "synthetic-review\u00a0part", "synthetic-review\x00part",
    "synthetic-review\x07part", "synthetic-review\x7fpart",
    "synthetic-review\x9fpart", "synthetic-review\u200bpart",
])
def test_gemini_rejects_whitespace_and_controls_safely(value: str) -> None:
    """Even a partially rendered secret must stay out of textual errors."""
    with pytest.raises(
        ValidationError, match="requires a non-placeholder GEMINI_API_KEY"
    ) as caught:
        Settings(ai_provider="gemini", gemini_api_key=value)
    for message in (str(caught.value), repr(caught.value)):
        assert "synthetic-review" not in message
        assert "input_value=" not in message


@pytest.mark.parametrize("value", ["x", "XXXX", "x-X_x", "ChAnGe-Me", "<synthetic>", "*****"])
def test_gemini_rejects_placeholder_variants(value: str) -> None:
    """Recognize template markers and placeholder variants regardless of case."""
    with pytest.raises(ValidationError, match="requires a non-placeholder GEMINI_API_KEY"):
        Settings(ai_provider="gemini", gemini_api_key=value)


@pytest.mark.parametrize("value", ["q", "SyNtHeTiC_+/=.-7", "synthetic-e\u0301"])
def test_gemini_preserves_accepted_credentials(value: str) -> None:
    """Preserve accepted secrets exactly, including punctuation and Unicode."""
    settings = Settings(ai_provider="gemini", gemini_api_key=value)
    assert settings.gemini_api_key.get_secret_value() == value


def test_mock_ignores_gemini_credential_policy() -> None:
    """Allow mock mode to start even if a supplied key would fail Gemini validation."""
    settings = Settings(gemini_api_key=" synthetic-mock-only ")
    assert settings.ai_provider == "mock"
    assert settings.gemini_api_key.get_secret_value() == " synthetic-mock-only "

"""Offline tests for application-owned provider lifecycle management."""

import asyncio
from types import SimpleNamespace

from app import main
from app.config import Settings


def test_mock_lifespan_does_not_build_or_close_gemini(monkeypatch) -> None:
    """Keep mock startup free of provider construction and teardown."""
    calls: list[str] = []
    monkeypatch.setattr(main, "get_settings", lambda: Settings(ai_provider="mock"))
    monkeypatch.setattr(
        main, "get_advisor_service", lambda: calls.append("build")
    )

    async def exercise() -> None:
        async with main.app.router.lifespan_context(main.app):
            calls.append("serve")

    asyncio.run(exercise())
    assert calls == ["serve"]


def test_gemini_lifespan_closes_owned_provider_after_serving(monkeypatch) -> None:
    """Close the provider after the serving scope exits."""
    calls: list[str] = []

    async def close() -> None:
        calls.append("close")

    service = SimpleNamespace(aclose=close)
    monkeypatch.setattr(main, "get_settings", lambda: Settings(ai_provider="mock"))
    settings = Settings(ai_provider="gemini", gemini_api_key="synthetic-key")
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_advisor_service", lambda: service)

    async def exercise() -> None:
        async with main.app.router.lifespan_context(main.app):
            assert calls == []
            calls.append("serving")

    asyncio.run(exercise())
    assert calls == ["serving", "close"]


def test_gemini_lifespan_closes_client_if_serving_raises(monkeypatch) -> None:
    """Run cleanup even when the application lifespan exits exceptionally."""
    calls: list[str] = []

    async def close() -> None:
        calls.append("close")

    service = SimpleNamespace(aclose=close)
    monkeypatch.setattr(
        main, "get_settings",
        lambda: Settings(ai_provider="gemini", gemini_api_key="synthetic-key"),
    )
    monkeypatch.setattr(main, "get_advisor_service", lambda: service)

    async def exercise() -> None:
        async with main.app.router.lifespan_context(main.app):
            raise RuntimeError("synthetic shutdown trigger")

    try:
        asyncio.run(exercise())
    except RuntimeError as error:
        assert str(error) == "synthetic shutdown trigger"
    else:
        raise AssertionError("Expected the synthetic lifespan exception")
    assert calls == ["close"]

"""Tests for faircall.config (no network, no keys required)."""

from __future__ import annotations

from faircall import config


def test_langfuse_enabled_default_on(monkeypatch):
    monkeypatch.delenv("FAIRCALL_LANGFUSE", raising=False)
    assert config.langfuse_enabled() is True


def test_langfuse_disabled_when_zero(monkeypatch):
    monkeypatch.setenv("FAIRCALL_LANGFUSE", "0")
    assert config.langfuse_enabled() is False


def test_get_env_empty_is_default(monkeypatch):
    monkeypatch.setenv("FC_TEST_EMPTY", "")
    assert config.get_env("FC_TEST_EMPTY", "fallback") == "fallback"


def test_require_env_raises_when_missing(monkeypatch):
    monkeypatch.delenv("FC_TEST_MISSING", raising=False)
    try:
        config.require_env("FC_TEST_MISSING")
    except RuntimeError as exc:
        assert "FC_TEST_MISSING" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("require_env should have raised")


def test_configured_providers_reflects_keys(monkeypatch):
    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY",
                "GROQ_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    config.configured_providers.cache_clear()
    providers = config.configured_providers()
    config.configured_providers.cache_clear()
    assert providers == {"anthropic": "ANTHROPIC_API_KEY"}

"""Tests for faircall.llm.

litellm is imported lazily, so these tests inject a fake litellm module via
`_litellm` and never hit the network or require the real dependency.
"""

from __future__ import annotations

import types

import pytest

from faircall import llm


# --- cost conversion ---------------------------------------------------------

def test_usd_to_inr_uses_env_rate(monkeypatch):
    monkeypatch.setenv("FAIRCALL_USD_INR", "90")
    assert llm.usd_to_inr(1.0) == 90.0
    assert llm.usd_to_inr(0.01) == 0.9


def test_usd_to_inr_default_rate(monkeypatch):
    monkeypatch.delenv("FAIRCALL_USD_INR", raising=False)
    assert llm.usd_to_inr(1.0) == 88.0


# --- retry classification ----------------------------------------------------

def test_is_retryable_matches_transient_names():
    class RateLimitError(Exception):
        pass

    class AuthenticationError(Exception):
        pass

    assert llm._is_retryable(RateLimitError()) is True
    assert llm._is_retryable(AuthenticationError()) is False


# --- fake litellm ------------------------------------------------------------

def _make_response(content="pong"):
    message = types.SimpleNamespace(content=content)
    choice = types.SimpleNamespace(message=message)
    usage = types.SimpleNamespace(
        prompt_tokens=5, completion_tokens=1, total_tokens=6
    )
    return types.SimpleNamespace(
        choices=[choice],
        usage=usage,
        _hidden_params={"trace_id": "trace-123"},
    )


def _fake_litellm(response=None, raise_exc=None, cost_usd=0.002):
    fake = types.SimpleNamespace()

    def completion(**kwargs):
        if raise_exc is not None:
            raise raise_exc
        return response or _make_response()

    fake.completion = completion
    fake.completion_cost = lambda completion_response=None: cost_usd
    return fake


# --- complete() --------------------------------------------------------------

def test_complete_happy_path(monkeypatch):
    monkeypatch.setenv("FAIRCALL_USD_INR", "88")
    monkeypatch.setattr(llm, "_litellm", lambda: _fake_litellm())

    resp = llm.complete(
        model="anthropic/claude-haiku-4-5-20251001",
        messages=[{"role": "user", "content": "hi"}],
    )

    assert resp.text == "pong"
    assert resp.cost_inr == pytest.approx(0.002 * 88)
    assert resp.usage["total_tokens"] == 6
    assert resp.trace_id == "trace-123"
    assert resp.latency_ms >= 0


def test_complete_cost_failure_is_zero_not_crash(monkeypatch):
    fake = _fake_litellm()

    def boom(completion_response=None):
        raise ValueError("no price data for model")

    fake.completion_cost = boom
    monkeypatch.setattr(llm, "_litellm", lambda: fake)

    resp = llm.complete(model="x/y", messages=[{"role": "user", "content": "hi"}])
    assert resp.cost_inr == 0.0  # missing price must not break a run


def test_complete_non_retryable_propagates(monkeypatch):
    class AuthenticationError(Exception):
        pass

    monkeypatch.setattr(
        llm, "_litellm", lambda: _fake_litellm(raise_exc=AuthenticationError("bad key"))
    )
    with pytest.raises(AuthenticationError):
        llm.complete(model="x/y", messages=[{"role": "user", "content": "hi"}])


def test_ping_builds_known_model(monkeypatch):
    captured = {}
    fake = _fake_litellm()
    orig = fake.completion

    def spy(**kwargs):
        captured.update(kwargs)
        return orig(**kwargs)

    fake.completion = spy
    monkeypatch.setattr(llm, "_litellm", lambda: fake)

    resp = llm.ping("anthropic")
    assert captured["model"] == llm._PING_MODELS["anthropic"]
    assert resp.text == "pong"

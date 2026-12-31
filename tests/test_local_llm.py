"""Tests for local / self-hosted (OpenAI-compatible) LLM support."""

from __future__ import annotations

from faircall import llm
from faircall.agent.runner import run_scenario
from faircall.schemas import AgentConfig, Scenario

from .test_runner import _resp, _tc
from .test_schemas import _base_scenario_dict

# --- llm.complete endpoint + cost + thinking --------------------------------

def test_complete_forwards_api_base_and_dummy_key(monkeypatch):
    import types

    captured = {}

    def _fake_raw(text):
        msg = types.SimpleNamespace(content=text, tool_calls=None)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)], usage=None)

    # Fake litellm that records the kwargs it was called with.
    fake = types.SimpleNamespace(
        completion=lambda **kw: (captured.update(kw) or _fake_raw("hi")),
        completion_cost=lambda completion_response=None: 0.01,
    )
    monkeypatch.setattr(llm, "_litellm", lambda: fake)

    resp = llm.complete(
        model="openai/qwen",
        messages=[{"role": "user", "content": "x"}],
        api_base="http://127.0.0.1:8080/v1",
    )
    assert captured["api_base"] == "http://127.0.0.1:8080/v1"
    assert captured["api_key"] == "sk-local"   # dummy injected
    assert resp.cost_inr == 0.0                # local => no pricing lookup
    assert resp.text == "hi"


def test_complete_local_ignores_pricing(monkeypatch):
    import types

    def boom(completion_response=None):
        raise AssertionError("completion_cost must NOT be called for local models")

    msg = types.SimpleNamespace(content="ok", tool_calls=None)
    raw = types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)], usage=None)
    fake = types.SimpleNamespace(completion=lambda **kw: raw, completion_cost=boom)
    monkeypatch.setattr(llm, "_litellm", lambda: fake)

    resp = llm.complete(
        model="openai/qwen", messages=[{"role": "user", "content": "x"}],
        api_base="http://localhost:8080/v1",
    )
    assert resp.cost_inr == 0.0


def test_complete_forwards_extra_body_and_max_tokens(monkeypatch):
    import types

    captured = {}

    def _raw():
        msg = types.SimpleNamespace(content="ok", tool_calls=None)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)], usage=None)

    fake = types.SimpleNamespace(
        completion=lambda **kw: (captured.update(kw) or _raw()),
        completion_cost=lambda completion_response=None: 0.0,
    )
    monkeypatch.setattr(llm, "_litellm", lambda: fake)

    llm.complete(
        model="openai/qwen",
        messages=[{"role": "user", "content": "x"}],
        api_base="http://127.0.0.1:8080/v1",
        max_tokens=512,
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    assert captured["max_tokens"] == 512
    assert captured["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}


def test_agent_config_accepts_tokens_and_extra_body():
    cfg = AgentConfig.model_validate(
        {
            "id": "qwen-local",
            "provider_model": "openai/qwen3.5-4b",
            "system_prompt": "prompts/agent_system.md",
            "max_cost_inr": 1,
            "api_base": "http://127.0.0.1:8080/v1",
            "max_tokens": 512,
            "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
        }
    )
    assert cfg.max_tokens == 512
    assert cfg.extra_body["chat_template_kwargs"]["enable_thinking"] is False


def test_strip_thinking_removes_think_blocks():
    assert llm._strip_thinking("<think>reasoning here</think>Final answer") == "Final answer"
    assert llm._strip_thinking("no tags") == "no tags"
    multi = "<think>line1\nline2</think>  Real reply"
    assert llm._strip_thinking(multi) == "Real reply"


# --- schema -----------------------------------------------------------------

def test_agent_config_accepts_local_fields():
    cfg = AgentConfig.model_validate(
        {
            "id": "qwen-local",
            "provider_model": "openai/qwen3.5-4b",
            "system_prompt": "prompts/agent_system.md",
            "max_cost_inr": 1,
            "api_base": "http://127.0.0.1:8080/v1",
        }
    )
    assert cfg.api_base == "http://127.0.0.1:8080/v1"
    assert cfg.api_key_env is None


# --- runner passes the local endpoint through -------------------------------

def test_runner_uses_agent_api_base(monkeypatch):
    seen = {"agent_api_base": None, "sim_api_base": "unset"}

    def fake_complete(model, messages, **kwargs):
        if "tools" in kwargs:  # agent
            seen["agent_api_base"] = kwargs.get("api_base")
            return _resp(text="Namaste.", tool_calls=[_tc("end_call", {"reason": "done"})])
        seen["sim_api_base"] = kwargs.get("api_base")  # simulator
        return _resp(text="ok")

    monkeypatch.setattr(llm, "complete", fake_complete)

    cfg = AgentConfig.model_validate(
        {
            "id": "qwen-local",
            "provider_model": "openai/qwen3.5-4b",
            "system_prompt": "prompts/agent_system.md",
            "max_cost_inr": 1,
            "api_base": "http://127.0.0.1:8080/v1",
        }
    )
    scenario = Scenario.model_validate(_base_scenario_dict())
    log = run_scenario(scenario, cfg, simulator_model="gemini/x", run_id="t")

    # The runner forwarded the agent's local endpoint to llm.complete.
    # (Cost-zeroing for local lives in llm.complete and is tested separately;
    # here complete() is faked, so we only check the endpoint is threaded.)
    assert seen["agent_api_base"] == "http://127.0.0.1:8080/v1"
    assert log.scenario_id == "cooperative-en-001"

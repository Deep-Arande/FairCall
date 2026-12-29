"""Tests for the run orchestration: log writing, counts, and resume."""

from __future__ import annotations

from faircall import llm
from faircall.runs import load_scenarios, make_run_id, run_batch
from faircall.schemas import AgentConfig, CallLog, Scenario

from .test_runner import _resp, _tc
from .test_schemas import _base_scenario_dict


def _config():
    return AgentConfig.model_validate(
        {"id": "example", "provider_model": "fake/model",
         "system_prompt": "prompts/agent_system.md", "max_cost_inr": 100}
    )


def _quick_agent(monkeypatch):
    """Agent that greets and immediately ends; borrower never needed."""
    def fake_complete(model, messages, **kwargs):
        if "tools" in kwargs:
            return _resp(text="Namaste.", tool_calls=[_tc("end_call", {"reason": "done"})])
        return _resp(text="ok")

    monkeypatch.setattr(llm, "complete", fake_complete)


def test_run_batch_writes_logs_and_counts(monkeypatch, tmp_path):
    _quick_agent(monkeypatch)
    scenarios = [Scenario.model_validate(_base_scenario_dict())]

    result = run_batch(
        _config(), scenarios, simulator_model="fake/sim", runs=1,
        out_dir=tmp_path, concurrency=1, run_id="run-a",
    )

    assert result.attempted == 1
    assert result.completed == 1
    assert result.errored == 0
    assert result.logs_written == 1
    # counts reconcile
    assert result.completed + result.errored == result.attempted

    log_file = tmp_path / "run-a" / "logs" / "cooperative-en-001.json"
    assert log_file.exists()
    CallLog.model_validate_json(log_file.read_text(encoding="utf-8"))  # valid schema


def test_resume_skips_existing_logs(monkeypatch, tmp_path):
    _quick_agent(monkeypatch)
    scenarios = [Scenario.model_validate(_base_scenario_dict())]

    run_batch(_config(), scenarios, simulator_model="fake/sim", runs=1,
              out_dir=tmp_path, concurrency=1, run_id="run-b")
    # Second invocation should skip the already-written log.
    result2 = run_batch(_config(), scenarios, simulator_model="fake/sim", runs=1,
                        out_dir=tmp_path, concurrency=1, run_id="run-b")
    assert result2.skipped_resumed == 1
    assert result2.attempted == 0


def test_multiple_runs_write_separate_files(monkeypatch, tmp_path):
    _quick_agent(monkeypatch)
    scenarios = [Scenario.model_validate(_base_scenario_dict())]
    result = run_batch(_config(), scenarios, simulator_model="fake/sim", runs=3,
                       out_dir=tmp_path, concurrency=1, run_id="run-c")
    assert result.logs_written == 3
    logs_dir = tmp_path / "run-c" / "logs"
    assert {p.name for p in logs_dir.glob("*.json")} == {
        "cooperative-en-001__r1.json",
        "cooperative-en-001__r2.json",
        "cooperative-en-001__r3.json",
    }


def test_load_scenarios_rejects_invalid(tmp_path):
    (tmp_path / "bad.yaml").write_text("id: x\nsituation: nope\n", encoding="utf-8")
    try:
        load_scenarios(tmp_path)
    except RuntimeError as exc:
        assert "problem" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected RuntimeError on invalid scenarios")


def test_make_run_id_shape():
    rid = make_run_id("claude-guarded", "build")
    assert rid.endswith("_claude-guarded_build")

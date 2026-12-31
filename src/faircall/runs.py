"""Orchestration for `faircall run` (AGENTS.md §11 Phase 2).

Loads an agent config and a scenario set, runs each scenario (with a concurrency
limit and crash-resume), writes one CallLog JSON per call, and reports counts:
attempted, completed, errored, logs written — which must match.

Spending (rule 7): a run over `confirm_over` (scenario x run) calls requires
explicit confirmation (`require_confirm=False`); `max_cost_inr` stops launching
new calls once cumulative cost is exceeded.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from .agent.runner import run_scenario
from .config import get_env, repo_root
from .schemas import AgentConfig, Scenario, Track
from .validation import validate_path

_DEFAULTS_PATH = repo_root() / "configs" / "run_defaults.yaml"


@dataclass
class RunResult:
    run_id: str
    out_dir: Path
    attempted: int = 0
    completed: int = 0
    errored: int = 0
    skipped_resumed: int = 0
    logs_written: int = 0
    total_cost_inr: float = 0.0
    cost_capped: bool = False
    errors: list[str] = field(default_factory=list)


class CostCapExceeded(Exception):
    pass


def load_defaults() -> dict:
    if _DEFAULTS_PATH.exists():
        return yaml.safe_load(_DEFAULTS_PATH.read_text(encoding="utf-8")) or {}
    return {}


def load_agent_config(path: str | Path) -> AgentConfig:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return AgentConfig.model_validate(data)


def resolve_scenarios_path(scenarios: str) -> Path:
    """Map seeds/build/heldout/<path> to a directory.

    `heldout` reads FAIRCALL_HELDOUT_DIR and is a human-only run; this function
    only resolves the path (it does not itself read files).
    """
    named = {
        "seeds": repo_root() / "data" / "scenarios" / "seeds",
        "build": repo_root() / "data" / "scenarios" / "build",
    }
    if scenarios in named:
        return named[scenarios]
    if scenarios == "heldout":
        heldout = get_env("FAIRCALL_HELDOUT_DIR")
        if not heldout:
            raise RuntimeError("FAIRCALL_HELDOUT_DIR is not set; --scenarios heldout is human-only")
        return Path(heldout)
    return Path(scenarios)


def load_scenarios(path: Path) -> list[Scenario]:
    report = validate_path(path)
    if not report.ok:
        problems = len(report.invalid) + len(report.duplicate_ids)
        raise RuntimeError(
            f"{problems} scenario problem(s) in {path}; run `faircall validate` first"
        )
    return [r.scenario for r in report.valid if r.scenario is not None]


def make_run_id(agent_id: str, scenarios_label: str) -> str:
    return f"{date.today().isoformat()}_{agent_id}_{scenarios_label}"


def _log_filename(scenario_id: str, seed: int, runs: int) -> str:
    return f"{scenario_id}.json" if runs <= 1 else f"{scenario_id}__r{seed}.json"


def run_batch(
    config: AgentConfig,
    scenarios: list[Scenario],
    *,
    simulator_model: str,
    runs: int = 1,
    track: Track = Track.text,
    out_dir: Path | None = None,
    concurrency: int = 4,
    max_cost_inr: float | None = None,
    scenarios_label: str = "adhoc",
    run_id: str | None = None,
    simulator_api_base: str | None = None,
    simulator_api_key_env: str | None = None,
    simulator_max_tokens: int | None = None,
    simulator_extra_body: dict | None = None,
) -> RunResult:
    run_id = run_id or make_run_id(config.id, scenarios_label)
    base = (out_dir or (repo_root() / "runs")) / run_id
    logs_dir = base / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    result = RunResult(run_id=run_id, out_dir=base)
    lock = threading.Lock()
    stop = threading.Event()

    # Build the work list (scenario, seed), skipping already-written logs (resume).
    jobs: list[tuple[Scenario, int]] = []
    for scenario in scenarios:
        for seed in range(1, runs + 1):
            log_path = logs_dir / _log_filename(scenario.id, seed, runs)
            if log_path.exists():
                result.skipped_resumed += 1
                continue
            jobs.append((scenario, seed))

    def do_job(scenario: Scenario, seed: int) -> None:
        if stop.is_set():
            return
        log = run_scenario(
            scenario,
            config,
            simulator_model=simulator_model,
            seed=seed,
            track=track,
            run_id=run_id,
            simulator_api_base=simulator_api_base,
            simulator_api_key_env=simulator_api_key_env,
            simulator_max_tokens=simulator_max_tokens,
            simulator_extra_body=simulator_extra_body,
        )
        log_path = logs_dir / _log_filename(scenario.id, seed, runs)
        log_path.write_text(log.model_dump_json(indent=2), encoding="utf-8")
        with lock:
            result.attempted += 1
            result.logs_written += 1
            result.total_cost_inr += log.cost_inr.total
            if log.error:
                result.errored += 1
                result.errors.append(f"{scenario.id} (seed {seed}): {log.error}")
            else:
                result.completed += 1
            if max_cost_inr is not None and result.total_cost_inr >= max_cost_inr:
                result.cost_capped = True
                stop.set()

    if concurrency <= 1:
        for scenario, seed in jobs:
            if stop.is_set():
                break
            do_job(scenario, seed)
    else:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(do_job, s, seed) for s, seed in jobs]
            for f in as_completed(futures):
                f.result()

    return result

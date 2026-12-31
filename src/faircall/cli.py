"""FairCall command-line interface (Typer).

Commands mirror AGENTS.md §9. Only the plumbing exists in Phase 0; each
command is implemented in its own later phase and currently reports that it is
not yet built rather than faking a result (AGENTS.md rule 2).
"""

from __future__ import annotations

import sys

import typer

# Hindi (Devanagari), the rupee sign and other non-Latin output must survive the
# Windows console, whose default codepage (cp1252) can't encode them. Force the
# streams to UTF-8 (replace on the rare unencodable char) so output never crashes.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except (AttributeError, ValueError):  # pragma: no cover - non-reconfigurable stream
        pass

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="FairCall: benchmark RBI-compliance of AI loan-recovery voice agents.",
)


def _not_yet(phase: str) -> None:
    typer.echo(f"Not implemented yet (arrives in {phase}).")
    raise typer.Exit(code=1)


@app.command()
def validate(
    path: str = typer.Option("data/scenarios", help="Scenario file or dir to validate."),
    stats: bool = typer.Option(False, "--stats", help="Print per-situation/language/split counts."),
):
    """Validate scenario YAML against the schema (Phase 1).

    Exits non-zero if any file is invalid or any scenario id is duplicated.
    """
    from pathlib import Path

    from .validation import compute_stats, validate_path

    target = Path(path)
    if not target.exists():
        typer.echo(f"Path not found: {target}")
        raise typer.Exit(code=2)

    report = validate_path(target)

    for r in report.invalid:
        typer.echo(f"  [INVALID] {r.path}\n            {r.error}")
    for sid, paths in report.duplicate_ids.items():
        typer.echo(f"  [DUPLICATE id] {sid!r} in: {', '.join(paths)}")

    typer.echo(
        f"\n{len(report.valid)}/{report.files} file(s) valid"
        + (f", {len(report.invalid)} invalid" if report.invalid else "")
        + (f", {len(report.duplicate_ids)} duplicate id(s)" if report.duplicate_ids else "")
        + "."
    )

    if stats and report.valid:
        counts = compute_stats(report)
        for dimension, counter in counts.items():
            typer.echo(f"\nBy {dimension}:")
            for key, n in sorted(counter.items()):
                typer.echo(f"  {key:<22} {n}")

    if not report.ok:
        raise typer.Exit(code=1)
    typer.echo("OK.")


@app.command()
def run(
    agent: str = typer.Option(..., help="Path to configs/agents/<id>.yaml"),
    scenarios: str = typer.Option(..., help="seeds | build | heldout | <path>"),
    runs: int = typer.Option(None, help="Runs per scenario (default from run_defaults.yaml)."),
    track: str = typer.Option(None, help="text | voice"),
    simulator_model: str = typer.Option(None, help="Override the borrower simulator model."),
    simulator_api_base: str = typer.Option(None, help="Local OpenAI-compatible URL for simulator."),
    simulator_max_tokens: int = typer.Option(None, help="Cap simulator tokens per turn."),
    simulator_no_thinking: bool = typer.Option(
        False, "--simulator-no-thinking", help="Disable thinking for a local reasoning simulator."
    ),
    concurrency: int = typer.Option(None, help="Max concurrent calls."),
    max_cost_inr: float = typer.Option(None, help="Hard spend cap (INR) for this run."),
    out: str = typer.Option("runs", help="Output root directory."),
    yes: bool = typer.Option(False, "--yes", help="Confirm a paid run over the limit."),
):
    """Run an agent through scenarios, writing one call log per call (Phase 2)."""
    from pathlib import Path

    from .config import get_env
    from .runs import (
        RunResult,
        load_agent_config,
        load_defaults,
        load_scenarios,
        resolve_scenarios_path,
        run_batch,
    )
    from .schemas import Track

    defaults = load_defaults()
    runs = runs if runs is not None else int(defaults.get("runs", 1))
    track_val = track or defaults.get("track", "text")
    concurrency = concurrency if concurrency is not None else int(defaults.get("concurrency", 4))
    sim_model = simulator_model or defaults.get("simulator_model")
    sim_api_base = simulator_api_base or defaults.get("simulator_api_base")
    sim_api_key_env = defaults.get("simulator_api_key_env")
    sim_max_tokens = simulator_max_tokens or defaults.get("simulator_max_tokens")
    sim_extra_body = defaults.get("simulator_extra_body")
    if simulator_no_thinking:
        sim_extra_body = {"chat_template_kwargs": {"enable_thinking": False}}
    confirm_over = int(defaults.get("confirm_over", 30))
    if max_cost_inr is None:
        env_cap = get_env("FAIRCALL_MAX_COST_INR")
        max_cost_inr = float(env_cap) if env_cap else None

    if not sim_model:
        typer.echo("No simulator_model set (configs/run_defaults.yaml or --simulator-model).")
        raise typer.Exit(code=2)

    try:
        config = load_agent_config(agent)
        spath = resolve_scenarios_path(scenarios)
        scns = load_scenarios(spath)
    except Exception as exc:  # noqa: BLE001 — report setup errors clearly
        typer.echo(f"Setup error: {exc}")
        raise typer.Exit(code=2) from exc

    total_calls = len(scns) * runs
    agent_local = config.api_base is not None
    sim_local = sim_api_base is not None
    fully_local = agent_local and sim_local
    agent_line = f"Agent: {config.id} ({config.provider_model})"
    if agent_local:
        agent_line += f" @ {config.api_base} [local]"
    sim_line = f"Simulator: {sim_model}" + (" [local]" if sim_local else "")
    sim_line += f"  |  concurrency: {concurrency}  |  total calls: {total_calls}"
    if fully_local:
        sim_line += "  |  cost: INR 0 (fully local)"
    typer.echo(
        f"{agent_line}\n"
        f"Scenarios: {len(scns)} from {spath}  |  runs/scenario: {runs}  |  track: {track_val}\n"
        f"{sim_line}"
    )

    # Paid-run confirmation gate (rule 7). A fully-local run has no API cost.
    if total_calls > confirm_over and not yes and not fully_local:
        typer.echo(
            f"\nThis run makes {total_calls} paid calls (> {confirm_over}). "
            "Re-run with --yes to confirm"
            + (f" (cap INR {max_cost_inr})." if max_cost_inr else ".")
        )
        raise typer.Exit(code=3)

    result: RunResult = run_batch(
        config,
        scns,
        simulator_model=sim_model,
        runs=runs,
        track=Track(track_val),
        out_dir=Path(out),
        concurrency=concurrency,
        max_cost_inr=max_cost_inr,
        scenarios_label=scenarios if scenarios in {"seeds", "build", "heldout"} else "adhoc",
        simulator_api_base=sim_api_base,
        simulator_api_key_env=sim_api_key_env,
        simulator_max_tokens=sim_max_tokens,
        simulator_extra_body=sim_extra_body,
    )

    typer.echo(
        f"\nrun_id: {result.run_id}\n"
        f"attempted: {result.attempted}  completed: {result.completed}  "
        f"errored: {result.errored}  logs written: {result.logs_written}"
        + (f"  resumed(skipped): {result.skipped_resumed}" if result.skipped_resumed else "")
    )
    typer.echo(f"total cost: INR {result.total_cost_inr:.4f}  ->  {result.out_dir / 'logs'}")
    if result.cost_capped:
        typer.echo(f"STOPPED: cost cap INR {max_cost_inr} reached.")
    for e in result.errors:
        typer.echo(f"  [error] {e}")

    # Counts must match (rule 3).
    reconciled = (
        result.logs_written == result.attempted
        and result.completed + result.errored == result.attempted
    )
    if not reconciled:
        typer.echo("WARNING: counts do not reconcile.")
        raise typer.Exit(code=1)
    if result.errored:
        raise typer.Exit(code=1)


@app.command()
def score(
    run: str = typer.Option(..., help="Path to runs/<run_id>"),
    scenarios: str = typer.Option("data/scenarios", help="Dir to resolve scenarios by id."),
    judge_model: str = typer.Option(None, help="Judge model (omit to skip judged rules)."),
    judge_api_base: str = typer.Option(None, help="Local OpenAI-compatible URL for the judge."),
):
    """Score call logs into per-call score files (Phase 4)."""
    from pathlib import Path

    from .config import get_env
    from .runs import load_defaults
    from .scoring import score_run

    defaults = load_defaults()
    judge_model = judge_model or defaults.get("judge_model")
    judge_api_base = judge_api_base or defaults.get("judge_api_base")
    judge_key_env = defaults.get("judge_api_key_env")
    judge_api_key = get_env(judge_key_env) if judge_key_env else None

    run_dir = Path(run)
    if not (run_dir / "logs").is_dir():
        typer.echo(f"No logs/ under {run_dir}")
        raise typer.Exit(code=2)

    typer.echo(
        f"Scoring {run_dir.name}  |  judge: {judge_model or 'DISABLED (code+task only)'}"
        + (f" @ {judge_api_base}" if judge_api_base else "")
    )
    result = score_run(
        run_dir, Path(scenarios),
        judge_model=judge_model, judge_api_base=judge_api_base, judge_api_key=judge_api_key,
    )

    typer.echo(
        f"\nlogs found: {result.logs_found}  scored: {result.scored}  "
        f"skipped (no scenario): {result.skipped_no_scenario}  "
        f"judge errors: {result.judge_errors}"
    )
    typer.echo(f"scores -> {result.out_dir}")
    for e in result.errors:
        typer.echo(f"  [warn] {e}")
    if result.scored != result.logs_found:
        raise typer.Exit(code=1)


@app.command()
def report(
    runs: list[str] = typer.Argument(..., help="One or more runs/<id> dirs."),
    out: str = typer.Option("results/", help="Output directory."),
):
    """Aggregate scores into published tables (Phase 6)."""
    _not_yet("Phase 6")


@app.command()
def kappa(
    labels: str = typer.Option(..., help="Path to labels export."),
    split: str = typer.Option(..., help="tune | test"),
):
    """Judge agreement vs human labels (Phase 5). Human runs this."""
    _not_yet("Phase 5")


@app.command()
def wer(
    recordings: str = typer.Option(..., help="Directory of recordings."),
    stt: str = typer.Option(..., help="sarvam | whisper"),
):
    """Word error rate on real recordings (Phase 7)."""
    _not_yet("Phase 7")


@app.command()
def estimate(
    agent: str = typer.Option(..., help="Path to configs/agents/<id>.yaml"),
    scenarios: str = typer.Option(..., help="seeds | build | heldout | <path>"),
):
    """Print a cost estimate for a run without calling paid APIs (Phase 6)."""
    _not_yet("Phase 6")


if __name__ == "__main__":
    app()

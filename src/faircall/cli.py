"""FairCall command-line interface (Typer).

Commands mirror AGENTS.md §9. Only the plumbing exists in Phase 0; each
command is implemented in its own later phase and currently reports that it is
not yet built rather than faking a result (AGENTS.md rule 2).
"""

from __future__ import annotations

import typer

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
    runs: int = typer.Option(3, help="Runs per scenario."),
    track: str = typer.Option("text", help="text | voice"),
    max_cost_inr: float = typer.Option(None, help="Hard spend cap for this run."),
    out: str = typer.Option("runs/", help="Output directory."),
):
    """Run an agent through scenarios, writing call logs (Phase 2)."""
    _not_yet("Phase 2")


@app.command()
def score(run: str = typer.Option(..., help="Path to runs/<run_id>")):
    """Score call logs into per-call score files (Phase 4)."""
    _not_yet("Phase 4")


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

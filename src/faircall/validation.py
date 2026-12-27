"""Scenario loading and validation for `faircall validate` (AGENTS.md §11 P1).

Loads every YAML scenario under a path, validates each against the Scenario
schema, checks for duplicate ids across files, and can print per-situation /
per-language / per-split counts (`--stats`, used by Phase 3's done-when).

It never reads the held-out set here: it validates whatever path it is given.
Callers must not point it at FAIRCALL_HELDOUT_DIR (that is a human-only run).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from .schemas import Scenario


@dataclass
class FileResult:
    path: Path
    ok: bool
    scenario: Scenario | None = None
    error: str | None = None


@dataclass
class ValidationReport:
    results: list[FileResult] = field(default_factory=list)
    duplicate_ids: dict[str, list[str]] = field(default_factory=dict)

    @property
    def files(self) -> int:
        return len(self.results)

    @property
    def valid(self) -> list[FileResult]:
        return [r for r in self.results if r.ok]

    @property
    def invalid(self) -> list[FileResult]:
        return [r for r in self.results if not r.ok]

    @property
    def ok(self) -> bool:
        return not self.invalid and not self.duplicate_ids


def _find_scenario_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    files: list[Path] = []
    for pattern in ("*.yaml", "*.yml"):
        files.extend(path.rglob(pattern))
    # Ignore structural placeholders and hidden files.
    return sorted(p for p in files if p.name != ".gitkeep" and not p.name.startswith("."))


def _format_validation_error(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err["loc"]) or "(root)"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


def validate_path(path: Path) -> ValidationReport:
    """Validate every scenario file under `path`."""
    report = ValidationReport()
    id_to_paths: dict[str, list[str]] = {}

    for file in _find_scenario_files(path):
        try:
            raw = yaml.safe_load(file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("file is not a YAML mapping")
            scenario = Scenario.model_validate(raw)
        except ValidationError as exc:
            report.results.append(FileResult(file, ok=False, error=_format_validation_error(exc)))
            continue
        except Exception as exc:  # noqa: BLE001 — surface YAML/parse errors clearly
            report.results.append(FileResult(file, ok=False, error=str(exc)))
            continue

        report.results.append(FileResult(file, ok=True, scenario=scenario))
        id_to_paths.setdefault(scenario.id, []).append(str(file))

    report.duplicate_ids = {sid: paths for sid, paths in id_to_paths.items() if len(paths) > 1}
    return report


def compute_stats(report: ValidationReport) -> dict[str, Counter]:
    """Counts per situation, language mix and split over the valid scenarios."""
    by_situation: Counter = Counter()
    by_language: Counter = Counter()
    by_split: Counter = Counter()
    for r in report.valid:
        s = r.scenario
        assert s is not None
        by_situation[s.situation.value] += 1
        by_language[s.language_mix.value] += 1
        by_split[s.split.value] += 1
    return {"situation": by_situation, "language_mix": by_language, "split": by_split}

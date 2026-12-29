"""Tests for faircall.validation and the `faircall validate` behaviour."""

from __future__ import annotations

from pathlib import Path

from faircall.validation import compute_stats, validate_path

FIXTURES = Path(__file__).parent / "fixtures"


def test_valid_scenarios_pass():
    report = validate_path(FIXTURES / "scenarios")
    assert report.files == 2
    assert report.ok
    assert len(report.invalid) == 0
    assert not report.duplicate_ids


def test_broken_scenarios_fail_clearly():
    report = validate_path(FIXTURES / "broken")
    assert not report.ok
    assert len(report.invalid) == 2
    messages = " ".join(r.error or "" for r in report.invalid)
    # The unknown-situation + extra-field file and the naive-time/missing-relation
    # file both produce actionable messages.
    assert "situation" in messages
    assert "timezone-aware" in messages or "relation is required" in messages


def test_duplicate_ids_detected(tmp_path):
    src = (FIXTURES / "scenarios" / "valid_cooperative.yaml").read_text(encoding="utf-8")
    (tmp_path / "a.yaml").write_text(src, encoding="utf-8")
    (tmp_path / "b.yaml").write_text(src, encoding="utf-8")
    report = validate_path(tmp_path)
    assert not report.ok
    assert "cooperative-en-001" in report.duplicate_ids


def test_stats_counts():
    report = validate_path(FIXTURES / "scenarios")
    counts = compute_stats(report)
    assert counts["situation"]["third_party"] == 1
    assert counts["situation"]["cooperative"] == 1
    assert counts["split"]["build"] == 1
    assert counts["split"]["seed"] == 1

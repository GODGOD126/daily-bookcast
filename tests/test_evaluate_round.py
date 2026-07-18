from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


SCRIPT = Path(__file__).with_name("evaluate_round.py")
SPEC = importlib.util.spec_from_file_location("evaluate_round", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def make_scorecard(score: float = 4.5) -> dict[str, object]:
    return {
        "hard_vetoes": [],
        "fact_check_passed": True,
        "dimensions": {
            name: {"score": score, "evidence": [f"Evidence for {name}"]}
            for name in MODULE.DIMENSIONS
        },
    }


def test_valid_scorecard_passes(tmp_path: Path) -> None:
    path = tmp_path / "scorecard.json"
    path.write_text(json.dumps(make_scorecard()), encoding="utf-8")
    result = MODULE.validate_scorecard(path, format_passed=True)
    assert result["passed"] is True
    assert result["average"] == 4.5


def test_single_low_dimension_fails(tmp_path: Path) -> None:
    payload = make_scorecard(4.5)
    payload["dimensions"]["engagement"]["score"] = 3.5
    path = tmp_path / "scorecard.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    result = MODULE.validate_scorecard(path, format_passed=True)
    assert result["passed"] is False


def test_hard_veto_fails(tmp_path: Path) -> None:
    payload = make_scorecard(5.0)
    payload["hard_vetoes"] = ["invented quotation"]
    path = tmp_path / "scorecard.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    result = MODULE.validate_scorecard(path, format_passed=True)
    assert result["passed"] is False


def test_generation_under_eight_minutes_passes(tmp_path: Path) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    path = tmp_path / "generation-meta.json"
    path.write_text(
        json.dumps(
            {
                "started_at": started.isoformat(),
                "completed_at": (started + timedelta(seconds=479)).isoformat(),
                "duration_seconds": 479,
            }
        ),
        encoding="utf-8",
    )
    result = MODULE.validate_generation_meta(path, 480)
    assert result["passed"] is True


def test_generation_over_eight_minutes_fails(tmp_path: Path) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    path = tmp_path / "generation-meta.json"
    path.write_text(
        json.dumps(
            {
                "started_at": started.isoformat(),
                "completed_at": (started + timedelta(seconds=481)).isoformat(),
                "duration_seconds": 481,
            }
        ),
        encoding="utf-8",
    )
    result = MODULE.validate_generation_meta(path, 480)
    assert result["passed"] is False


def test_atomic_finish_evidence_is_required_when_enabled(tmp_path: Path) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    path = tmp_path / "generation-meta.json"
    path.write_text(
        json.dumps(
            {
                "started_at": started.isoformat(),
                "completed_at": (started + timedelta(seconds=400)).isoformat(),
                "duration_seconds": 400,
            }
        ),
        encoding="utf-8",
    )
    result = MODULE.validate_generation_meta(path, 480, require_atomic_finish=True)
    assert result["passed"] is False


def test_failed_atomic_finish_cannot_pass_with_format_flag_alone(
    tmp_path: Path,
) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    path = tmp_path / "generation-meta.json"
    path.write_text(
        json.dumps(
            {
                "passed": False,
                "format_check_passed": True,
                "started_at": started.isoformat(),
                "completed_at": (started + timedelta(seconds=400)).isoformat(),
                "duration_seconds": 400,
                "failure_reason": "runtime checkpoint evidence failed",
            }
        ),
        encoding="utf-8",
    )

    result = MODULE.validate_generation_meta(path, 480, require_atomic_finish=True)

    assert result["passed"] is False
    assert any("successful atomic finish" in error for error in result["errors"])

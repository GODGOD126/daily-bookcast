from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


SCRIPT = Path(__file__).with_name("audit_final_rounds.py")
GENRES = (
    "fiction",
    "history_or_biography",
    "business_or_economics",
    "natural_science",
    "social_science",
    "philosophy_or_psychology",
)


def write_round(path: Path, genres: tuple[str, ...], *, passed: bool = True) -> None:
    path.mkdir()
    books = [
        {"id": f"book-{index}", "title": f"测试书{index}", "genre": genre}
        for index, genre in enumerate(genres, start=1)
    ]
    manifest = {
        "round": "final-test",
        "final_round": True,
        "skill_sha256": "a" * 64,
        "books": books,
    }
    (path / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    (path / "round-gate.json").write_text(
        json.dumps({"passed": passed}), encoding="utf-8"
    )


def run_audit(round_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(round_path)],
        capture_output=True,
        check=False,
        encoding="utf-8",
    )


def test_one_complete_six_genre_round_passes(tmp_path: Path) -> None:
    round_path = tmp_path / "final"
    write_round(round_path, GENRES)

    result = run_audit(round_path)

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["passed"] is True
    assert payload["round"]["books"] == 6


def test_missing_genre_fails_even_when_round_gate_passed(tmp_path: Path) -> None:
    round_path = tmp_path / "final"
    write_round(round_path, GENRES[:-1] + ("fiction",))

    result = run_audit(round_path)

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["passed"] is False
    assert any("missing genres" in error for error in payload["errors"])

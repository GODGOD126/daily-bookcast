#!/usr/bin/env python3
"""Run deterministic transcript checks and aggregate blind-test scorecards."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).parents[1]
SKILL_DIR = ROOT / "skills" / "daily-bookcast"
CHECKER = SKILL_DIR / "scripts" / "check_transcript.py"
DIMENSIONS = (
    "factual_accuracy",
    "core_coverage",
    "genre_structure",
    "tts_orality",
    "engagement",
    "coherence",
    "information_density",
    "style_match",
)
FINAL_GENRES = {
    "fiction",
    "history_or_biography",
    "business_or_economics",
    "natural_science",
    "social_science",
    "philosophy_or_psychology",
}


def load_checker():
    spec = importlib.util.spec_from_file_location("round_check_transcript", CHECKER)
    if not spec or not spec.loader:
        raise RuntimeError(f"Cannot load checker: {CHECKER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def skill_fingerprint() -> str:
    digest = hashlib.sha256()
    for path in sorted(
        item
        for item in SKILL_DIR.rglob("*")
        if item.is_file() and "__pycache__" not in item.parts
    ):
        digest.update(path.relative_to(SKILL_DIR).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("round_dir", type=Path)
    parser.add_argument("--format-only", action="store_true")
    return parser.parse_args()


def validate_scorecard(path: Path, format_passed: bool) -> dict[str, object]:
    errors: list[str] = []
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    dimensions = payload.get("dimensions", {})
    scores: list[float] = []

    for name in DIMENSIONS:
        entry = dimensions.get(name)
        if not isinstance(entry, dict):
            errors.append(f"missing dimension: {name}")
            continue
        score = entry.get("score")
        evidence = entry.get("evidence")
        if not isinstance(score, (int, float)) or not 0 <= score <= 5:
            errors.append(f"invalid score for {name}")
        else:
            scores.append(float(score))
        if (
            not isinstance(evidence, list)
            or not evidence
            or not all(isinstance(item, str) and item.strip() for item in evidence)
        ):
            errors.append(f"missing concrete evidence for {name}")

    average = (
        round(sum(scores) / len(scores), 3) if len(scores) == len(DIMENSIONS) else 0.0
    )
    hard_vetoes = payload.get("hard_vetoes", [])
    if not isinstance(hard_vetoes, list):
        errors.append("hard_vetoes must be a list")
        hard_vetoes = ["invalid hard_vetoes field"]
    fact_check_passed = payload.get("fact_check_passed") is True
    if not fact_check_passed:
        errors.append("fact check did not pass")
    if not format_passed:
        errors.append("format check did not pass")

    passed = (
        not errors
        and not hard_vetoes
        and all(score >= 4.0 for score in scores)
        and average >= 4.5
        and fact_check_passed
        and format_passed
    )
    return {
        "passed": passed,
        "average": average,
        "scores": dict(zip(DIMENSIONS, scores, strict=False)),
        "hard_vetoes": hard_vetoes,
        "errors": errors,
    }


def validate_generation_meta(
    path: Path, max_seconds: float, *, require_atomic_finish: bool = False
) -> dict[str, object]:
    errors: list[str] = []
    if not path.is_file():
        return {
            "passed": False,
            "duration_seconds": None,
            "errors": ["missing generation-meta.json"],
        }

    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    started_at = payload.get("started_at")
    completed_at = payload.get("completed_at")
    duration = payload.get("duration_seconds")
    if require_atomic_finish:
        if payload.get("passed") is not True:
            errors.append("generation meta does not prove a successful atomic finish")
        if payload.get("format_check_passed") is not True:
            errors.append("generation meta does not prove an atomic format check")

    if (
        not isinstance(duration, (int, float))
        or isinstance(duration, bool)
        or duration < 0
    ):
        errors.append("invalid duration_seconds")
        duration_value: float | None = None
    else:
        duration_value = float(duration)
        if duration_value > max_seconds:
            errors.append(
                f"generation took {duration_value:.3f}s, exceeding {max_seconds:.3f}s"
            )

    try:
        if not isinstance(started_at, str) or not isinstance(completed_at, str):
            raise ValueError
        start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        end = datetime.fromisoformat(completed_at.replace("Z", "+00:00"))
        measured = (end - start).total_seconds()
        if measured < 0:
            errors.append("completed_at precedes started_at")
        elif duration_value is not None and abs(measured - duration_value) > 5:
            errors.append("duration_seconds differs from timestamps by more than 5s")
    except (TypeError, ValueError):
        errors.append("invalid started_at or completed_at timestamp")

    return {
        "passed": not errors,
        "duration_seconds": duration_value,
        "max_seconds": max_seconds,
        "started_at": started_at,
        "completed_at": completed_at,
        "errors": errors,
    }


def main() -> None:
    args = parse_args()
    round_dir = args.round_dir.resolve()
    manifest_path = round_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    checker = load_checker()
    results: list[dict[str, object]] = []
    timing_errors: list[str] = []
    max_generation_seconds = manifest.get("max_generation_seconds")
    if max_generation_seconds is not None and (
        not isinstance(max_generation_seconds, (int, float))
        or isinstance(max_generation_seconds, bool)
        or max_generation_seconds <= 0
    ):
        timing_errors.append("manifest has invalid max_generation_seconds")
        max_generation_seconds = None
    if manifest.get("final_round") is True and max_generation_seconds != 480:
        timing_errors.append("Final round must enforce max_generation_seconds of 480")
    require_atomic_finish = manifest.get("require_atomic_finish") is True
    if manifest.get("final_round") is True and not require_atomic_finish:
        timing_errors.append("Final round must require atomic finish metadata")

    for book in manifest.get("books", []):
        book_dir = round_dir / book["id"]
        transcript_path = book_dir / "transcript.txt"
        transcript = transcript_path.read_text(encoding="utf-8-sig")
        format_result = checker.analyze_text(transcript, title=book["title"])
        (book_dir / "format-check.json").write_text(
            json.dumps(format_result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        item: dict[str, object] = {
            "id": book["id"],
            "title": book["title"],
            "genre": book["genre"],
            "format_passed": format_result["passed"],
            "format_metrics": format_result["metrics"],
            "format_issues": format_result["issues"],
            "isolation_attestation": book.get("isolation_attestation"),
        }
        if isinstance(max_generation_seconds, (int, float)):
            timing = validate_generation_meta(
                book_dir / "generation-meta.json",
                float(max_generation_seconds),
                require_atomic_finish=require_atomic_finish,
            )
            item["generation_timing"] = timing
            if not timing["passed"]:
                timing_errors.append(f"{book['id']}: generation timing failed")
        if not args.format_only:
            facts_path = book_dir / "facts.md"
            scorecard_path = book_dir / "scorecard.json"
            item["facts_present"] = facts_path.is_file() and bool(
                facts_path.read_text(encoding="utf-8-sig").strip()
            )
            if not scorecard_path.is_file():
                item["scorecard"] = {
                    "passed": False,
                    "errors": ["missing scorecard.json"],
                }
            else:
                item["scorecard"] = validate_scorecard(
                    scorecard_path, bool(format_result["passed"])
                )
        results.append(item)

    genres = {str(item["genre"]) for item in results}
    expected_hash = manifest.get("skill_sha256")
    actual_hash = skill_fingerprint()
    round_errors: list[str] = list(timing_errors)
    if expected_hash and expected_hash != actual_hash:
        round_errors.append("Skill fingerprint differs from manifest")
    if manifest.get("require_isolation_attestation") is True:
        missing_attestations = [
            item["id"] for item in results if not item.get("isolation_attestation")
        ]
        if missing_attestations:
            round_errors.append(
                "Missing isolation attestations: "
                + ", ".join(str(item) for item in missing_attestations)
            )
    if manifest.get("final_round") is True:
        if len(results) < 6:
            round_errors.append("Final round has fewer than six books")
        missing_genres = sorted(FINAL_GENRES - genres)
        if missing_genres:
            round_errors.append(
                f"Final round is missing genres: {', '.join(missing_genres)}"
            )

    if args.format_only:
        passed = (
            not round_errors
            and bool(results)
            and all(item["format_passed"] for item in results)
        )
    else:
        passed = (
            not round_errors
            and bool(results)
            and all(bool(item.get("facts_present")) for item in results)
            and all(bool(item.get("scorecard", {}).get("passed")) for item in results)
        )

    output = {
        "round": manifest.get("round"),
        "passed": passed,
        "format_only": args.format_only,
        "skill_sha256": actual_hash,
        "errors": round_errors,
        "books": results,
    }
    output_path = round_dir / (
        "format-summary.json" if args.format_only else "round-gate.json"
    )
    output_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

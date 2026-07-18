#!/usr/bin/env python3
"""Prove that one six-genre final blind-test round passed."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


REQUIRED_GENRES = {
    "fiction",
    "history_or_biography",
    "business_or_economics",
    "natural_science",
    "social_science",
    "philosophy_or_psychology",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("final_round", type=Path)
    parser.add_argument("--out", type=Path)
    return parser.parse_args()


def load_round(path: Path) -> dict[str, object]:
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8-sig"))
    gate = json.loads((path / "round-gate.json").read_text(encoding="utf-8-sig"))
    return {"path": str(path.resolve()), "manifest": manifest, "gate": gate}


def main() -> None:
    args = parse_args()
    item = load_round(args.final_round)
    errors: list[str] = []

    manifest = item["manifest"]
    gate = item["gate"]
    books = manifest.get("books", [])
    titles = [book["title"] for book in books]
    genres = {book["genre"] for book in books}
    skill_hash = manifest.get("skill_sha256")

    if not isinstance(skill_hash, str) or not skill_hash.strip():
        errors.append("Final round has no recorded Skill build")
    if manifest.get("final_round") is not True:
        errors.append("Round is not marked final_round")
    if gate.get("passed") is not True:
        errors.append("Round gate did not pass")
    if len(books) != 6:
        errors.append("Final round must contain exactly six books")
    if len(set(titles)) != len(titles):
        errors.append("Final round reused a title")
    missing = sorted(REQUIRED_GENRES - genres)
    if missing:
        errors.append(f"Final round is missing genres: {', '.join(missing)}")

    output = {
        "passed": not errors,
        "skill_sha256": skill_hash,
        "errors": errors,
        "round": {
            "round": manifest.get("round"),
            "path": item["path"],
            "books": len(books),
            "titles": sorted(titles),
            "genres": sorted(genres),
            "passed": gate.get("passed") is True,
        },
    }
    rendered = json.dumps(output, ensure_ascii=False, indent=2)
    print(rendered)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

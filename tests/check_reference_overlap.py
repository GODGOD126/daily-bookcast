#!/usr/bin/env python3
"""Detect suspicious exact copying from the read-only reference corpus."""

from __future__ import annotations

import argparse
import json
import re
from difflib import SequenceMatcher
from pathlib import Path


def normalize(text: str) -> str:
    """Remove layout whitespace while preserving the actual prose."""
    return re.sub(r"\s+", "", text)


def analyze_overlap(
    reference_text: str,
    transcript_text: str,
    *,
    min_match: int = 80,
) -> dict[str, object]:
    """Return the longest exact match and whether it stays below the limit."""
    reference = normalize(reference_text)
    transcript = normalize(transcript_text)
    match = SequenceMatcher(
        None, reference, transcript, autojunk=False
    ).find_longest_match()
    snippet = transcript[match.b : match.b + match.size]
    return {
        "passed": match.size < min_match,
        "threshold": min_match,
        "longest_exact_match": match.size,
        "matching_text": snippet,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("reference", type=Path)
    parser.add_argument("transcripts", type=Path, nargs="+")
    parser.add_argument("--min-match", type=int, default=80)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    reference_text = args.reference.read_text(encoding="utf-8-sig")
    results: list[dict[str, object]] = []

    for transcript in args.transcripts:
        result = analyze_overlap(
            reference_text,
            transcript.read_text(encoding="utf-8-sig"),
            min_match=args.min_match,
        )
        result["transcript"] = str(transcript.resolve())
        results.append(result)

    payload = {
        "passed": all(bool(item["passed"]) for item in results),
        "reference": str(args.reference.resolve()),
        "results": results,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for item in results:
            status = "PASS" if item["passed"] else "FAIL"
            print(
                f"{status}: {item['transcript']} "
                f"(longest exact match: {item['longest_exact_match']})"
            )

    if not payload["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

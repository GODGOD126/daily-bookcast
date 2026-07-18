#!/usr/bin/env python3
"""Analyze the listening-script reference corpus deterministically."""

from __future__ import annotations

import argparse
import json
import re
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path


TITLE_RE = re.compile(r"(?m)^\s*(\d+)\.\s*(《[^》]+》)\s*$")
SECTION_RE = re.compile(r"^第[一二三四五六七八九十百]+部分$")
SENTENCE_RE = re.compile(r"[^。！？!?]+[。！？!?]?")
HAN_RE = re.compile(r"[\u3400-\u9fff]")
URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)

ORAL_MARKERS = (
    "我们",
    "你会发现",
    "你可能",
    "换句话说",
    "也就是说",
    "简单来说",
    "说到这里",
    "接下来",
    "那么",
    "所以",
    "不过",
    "但是",
    "其实",
    "比如",
    "举个例子",
    "最后",
)


@dataclass(frozen=True)
class ManuscriptMetrics:
    index: int
    title: str
    characters: int
    non_whitespace_characters: int
    han_characters: int
    paragraphs: int
    sections: int
    sentences: int
    mean_sentence_length: float
    median_sentence_length: float
    max_sentence_length: int
    mean_paragraph_length: float
    median_paragraph_length: float
    questions: int
    exclamations: int
    oral_marker_hits: int
    markdown_heading_lines: int
    bullet_lines: int
    url_hits: int
    pipe_hits: int
    backtick_hits: int
    opening: str
    section_headings: list[str]
    closing: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    return parser.parse_args()


def split_manuscripts(content: str) -> list[tuple[int, str, str]]:
    matches = list(TITLE_RE.finditer(content))
    manuscripts: list[tuple[int, str, str]] = []
    for position, match in enumerate(matches):
        start = match.end()
        end = (
            matches[position + 1].start()
            if position + 1 < len(matches)
            else len(content)
        )
        manuscripts.append(
            (int(match.group(1)), match.group(2), content[start:end].strip())
        )
    return manuscripts


def visible_length(value: str) -> int:
    return len(re.sub(r"\s+", "", value))


def analyze(index: int, title: str, text: str) -> ManuscriptMetrics:
    paragraphs = [
        line.strip() for line in re.split(r"(?:\r?\n){2,}", text) if line.strip()
    ]
    section_headings = [
        paragraph for paragraph in paragraphs if SECTION_RE.fullmatch(paragraph)
    ]
    prose_paragraphs = [
        paragraph for paragraph in paragraphs if not SECTION_RE.fullmatch(paragraph)
    ]
    sentences = [item.strip() for item in SENTENCE_RE.findall(text) if item.strip()]
    sentence_lengths = [visible_length(sentence) for sentence in sentences]
    paragraph_lengths = [visible_length(paragraph) for paragraph in prose_paragraphs]
    lines = text.splitlines()
    opening = "\n\n".join(prose_paragraphs[:3])
    closing = "\n\n".join(prose_paragraphs[-3:])

    return ManuscriptMetrics(
        index=index,
        title=title,
        characters=len(text),
        non_whitespace_characters=visible_length(text),
        han_characters=len(HAN_RE.findall(text)),
        paragraphs=len(paragraphs),
        sections=len(section_headings),
        sentences=len(sentences),
        mean_sentence_length=round(statistics.mean(sentence_lengths), 2),
        median_sentence_length=round(statistics.median(sentence_lengths), 2),
        max_sentence_length=max(sentence_lengths),
        mean_paragraph_length=round(statistics.mean(paragraph_lengths), 2),
        median_paragraph_length=round(statistics.median(paragraph_lengths), 2),
        questions=text.count("？") + text.count("?"),
        exclamations=text.count("！") + text.count("!"),
        oral_marker_hits=sum(text.count(marker) for marker in ORAL_MARKERS),
        markdown_heading_lines=sum(
            bool(re.match(r"^\s*#{1,6}\s", line)) for line in lines
        ),
        bullet_lines=sum(
            bool(re.match(r"^\s*(?:[-*+] |\d+[.)]\s)", line)) for line in lines
        ),
        url_hits=len(URL_RE.findall(text)),
        pipe_hits=text.count("|"),
        backtick_hits=text.count("`"),
        opening=opening,
        section_headings=section_headings,
        closing=closing,
    )


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return round(ordered[lower] * (1 - weight) + ordered[upper] * weight, 2)


def aggregate(items: list[ManuscriptMetrics]) -> dict[str, object]:
    numeric_fields = (
        "characters",
        "non_whitespace_characters",
        "han_characters",
        "paragraphs",
        "sections",
        "sentences",
        "mean_sentence_length",
        "median_sentence_length",
        "max_sentence_length",
        "mean_paragraph_length",
        "median_paragraph_length",
        "questions",
        "exclamations",
        "oral_marker_hits",
    )
    result: dict[str, object] = {"manuscript_count": len(items)}
    for field in numeric_fields:
        values = [float(getattr(item, field)) for item in items]
        result[field] = {
            "min": min(values),
            "p25": percentile(values, 0.25),
            "median": round(statistics.median(values), 2),
            "mean": round(statistics.mean(values), 2),
            "p75": percentile(values, 0.75),
            "max": max(values),
        }
    result["format_noise_totals"] = {
        "markdown_heading_lines": sum(item.markdown_heading_lines for item in items),
        "bullet_lines": sum(item.bullet_lines for item in items),
        "url_hits": sum(item.url_hits for item in items),
        "pipe_hits": sum(item.pipe_hits for item in items),
        "backtick_hits": sum(item.backtick_hits for item in items),
    }
    return result


def markdown_report(items: list[ManuscriptMetrics], summary: dict[str, object]) -> str:
    lines = [
        "# Reference corpus metrics",
        "",
        f"Manuscripts: {summary['manuscript_count']}",
        "",
        "| # | Title | Non-space chars | Paragraphs | Sections | Sentences | Mean sentence | Median paragraph | Questions | Oral markers |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in items:
        lines.append(
            "| {index} | {title} | {chars} | {paragraphs} | {sections} | {sentences} | "
            "{mean_sentence:.2f} | {median_paragraph:.2f} | {questions} | {oral} |".format(
                index=item.index,
                title=item.title,
                chars=item.non_whitespace_characters,
                paragraphs=item.paragraphs,
                sections=item.sections,
                sentences=item.sentences,
                mean_sentence=item.mean_sentence_length,
                median_paragraph=item.median_paragraph_length,
                questions=item.questions,
                oral=item.oral_marker_hits,
            )
        )
    lines.extend(
        [
            "",
            "## Aggregate",
            "",
            "```json",
            json.dumps(summary, ensure_ascii=False, indent=2),
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    content = args.corpus.read_text(encoding="utf-8-sig")
    items = [
        analyze(index, title, text) for index, title, text in split_manuscripts(content)
    ]
    if len(items) != 14:
        raise SystemExit(f"Expected 14 manuscripts, found {len(items)}")
    summary = aggregate(items)
    payload = {"aggregate": summary, "manuscripts": [asdict(item) for item in items]}

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown_report(items, summary), encoding="utf-8")
    if not args.json_out and not args.markdown_out:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

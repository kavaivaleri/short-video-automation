#!/usr/bin/env python3
"""
Create YouTube-ready chapter lines from a chapters JSON file.

This script:
- Reads a `chapters.json` file containing chapter start times and titles.
- Produces a plain-text file (default `youtube-chapters.txt` next to the JSON) where each line is in the YouTube description format: `HH:MM:SS Chapter title`.
"""

from pathlib import Path
import json
import sys
from typing import Optional


def format_ts_youtube_hhmmss(seconds: float) -> str:
    """YouTube chapter line timestamp: always HH:MM:SS (zero-padded)."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def write_youtube_chapters(chapters_path: Path, output_path: Optional[Path] = None) -> Path:
    """
    Read a chapters.json file and write YouTube-ready chapter lines (one per line):

        HH:MM:SS Chapter title

    Default output: youtube-chapters.txt in the same directory as chapters.json.
    """
    data = json.loads(chapters_path.read_text(encoding="utf-8"))
    chapters = sorted(data.get("chapters", []), key=lambda c: c.get("start", 0.0))

    lines: list[str] = []
    for chap in chapters:
        start = float(chap.get("start", 0.0))
        title = str(chap.get("title", "")).strip()
        if not title:
            continue
        ts = format_ts_youtube_hhmmss(start)
        lines.append(f"{ts} {title}")

    out_path = output_path if output_path is not None else chapters_path.parent / "youtube-chapters.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Write YouTube description chapters (HH:MM:SS Title) from chapters.json.",
    )
    parser.add_argument(
        "chapters_json",
        help="Path to chapters.json",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Output text file (default: <folder-of-chapters.json>/youtube-chapters.txt)",
    )
    args = parser.parse_args()

    arg_path = Path(args.chapters_json)
    if not arg_path.is_absolute():
        project_root = Path(__file__).resolve().parent.parent
        chapters_path = project_root / arg_path
    else:
        chapters_path = arg_path

    if not chapters_path.exists():
        print(f"ERROR: chapters.json not found: {chapters_path}", file=sys.stderr)
        raise SystemExit(1)

    out_arg = Path(args.output) if args.output else None
    if out_arg and not out_arg.is_absolute():
        out_arg = Path(__file__).resolve().parent.parent / out_arg

    out = write_youtube_chapters(chapters_path, output_path=out_arg)
    print(f"Wrote YouTube chapters to: {out}")


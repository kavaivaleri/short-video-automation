"""
Slice a full video transcript into per-chapter transcript files and a chapter table.

This script:
- Reads `full_transcript.json` and `chapters.json` from a given folder.
- Uses chapter start times to group transcript segments into chapter-specific `chapter_XXXX.json` files under a `chapters/` subfolder, including a combined `text` field and optional `standalone_post_candidate` flag.
- Generates a `chapters-table.csv` with one row per chapter containing the chapter ID, HH:MM:SS start/end timestamps, and title.
"""

from pathlib import Path
import csv
import json
import sys
from typing import List, Dict, Any


def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_transcript_dir(arg_path: Path, project_root: Path) -> Path:
    """
    Accept either a folder that contains full_transcript.json and chapters.json
    or the path to full_transcript.json itself.
    """
    p = arg_path if arg_path.is_absolute() else project_root / arg_path
    p = p.resolve()
    if p.is_file() and p.name == "full_transcript.json":
        return p.parent
    return p


def format_ts_hhmmss(seconds: float) -> str:
    """HH:MM:SS for CSV table (integer seconds, zero-padded), aligned with youtube-chapters.txt."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def write_chapters_table_csv(path: Path, rows: List[Dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["chapter", "start", "end", "title"])
        w.writeheader()
        for row in rows:
            w.writerow(row)


def split_transcript_into_chapters(transcript_dir: Path) -> None:
    """
    Use chapters.json to slice full_transcript.json into
    per-chapter transcript files.

    Inputs (within `transcript_dir`):
      full_transcript.json
        { "segments": [ { "start": float, "end": float, "text": str }, ... ] }

      chapters.json
        {
          "chapters": [
            {
              "start": float,
              "title": str,
              "summary": str,
              "standalone_post_candidate": "yes" or "no" (optional; from create_chapters),
            },
            ...
          ]
        }

    Output:
      - One file per chapter under `transcript_dir/chapters/`:
        chapter_0001.json, chapter_0002.json, ...
        {
          "chapter": {
            "index": int,
            "start": float,
            "end": float,
            "title": str,
            "summary": str,
            "standalone_post_candidate": "yes" or "no" (when present in chapters.json)
          },
          "segments": [
            { "start": float, "end": float, "text": str },
            ...
          ]
        }
      - `transcript_dir/chapters-table.csv` with columns chapter (e.g. chapter_0014), start, end, title (HH:MM:SS for times).

    transcript_dir: Path
        Directory containing `full_transcript.json` and `chapters.json`.
    """
    transcript_path = transcript_dir / "full_transcript.json"
    chapters_path = transcript_dir / "chapters.json"
    out_dir = transcript_dir / "chapters"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading transcript from: {transcript_path}")
    transcript = load_json(transcript_path)
    segments: List[Dict[str, Any]] = transcript.get("segments", [])
    print(f"Loaded {len(segments)} segments.")

    print(f"Loading chapters from: {chapters_path}")
    chapters_data = load_json(chapters_path)
    chapters: List[Dict[str, Any]] = chapters_data.get("chapters", [])
    print(f"Loaded {len(chapters)} chapters.")

    # Sort chapters by start time just in case
    chapters = sorted(chapters, key=lambda c: c.get("start", 0.0))

    # For efficient slicing, keep segments sorted by start time (they should already be)
    segments = sorted(segments, key=lambda s: s.get("start", 0.0))

    seg_idx = 0
    n_segments = len(segments)
    table_rows: List[Dict[str, str]] = []

    for chap_idx, chapter in enumerate(chapters):
        chap_start = chapter.get("start", 0.0)
        # End is next chapter's start; for the last chapter, use the end of the last segment.
        if chap_idx + 1 < len(chapters):
            chap_end = chapters[chap_idx + 1]["start"]
        else:
            chap_end = segments[-1]["end"] if segments else chap_start

        # Collect all segments whose start time is in [chap_start, chap_end)
        chapter_segments: List[Dict[str, Any]] = []

        # Advance seg_idx until we reach the first segment in or after chap_start
        while seg_idx < n_segments and segments[seg_idx].get("start", 0.0) < chap_start:
            seg_idx += 1

        while seg_idx < n_segments:
            seg_start = segments[seg_idx].get("start", 0.0)
            if seg_start >= chap_end:
                break
            chapter_segments.append(segments[seg_idx])
            seg_idx += 1

        # Concatenate all segment texts into a single chapter-level text blob.
        chapter_text = " ".join(seg.get("text", "") for seg in chapter_segments).strip()

        chapter_obj: Dict[str, Any] = {
            "index": chap_idx + 1,
            "start": chap_start,
            "end": chap_end,
            "title": chapter.get("title", ""),
            "summary": chapter.get("summary", ""),
            "text": chapter_text,
        }
        if "standalone_post_candidate" in chapter:
            chapter_obj["standalone_post_candidate"] = chapter["standalone_post_candidate"]

        table_rows.append(
            {
                "chapter": f"chapter_{chap_idx + 1:04d}",
                "start": format_ts_hhmmss(chap_start),
                "end": format_ts_hhmmss(chap_end),
                "title": str(chapter.get("title", "")).strip(),
            }
        )

        out_path = out_dir / f"chapter_{chap_idx + 1:04d}.json"
        print(
            f"Writing chapter {chap_idx + 1} "
            f"({chapter.get('title', '').strip()!r}) "
            f"with {len(chapter_segments)} segments to {out_path.name}"
        )

        out_path.write_text(
            json.dumps(
                {
                    "chapter": chapter_obj,
                    "segments": chapter_segments,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    table_path = transcript_dir / "chapters-table.csv"
    write_chapters_table_csv(table_path, table_rows)
    print(f"Finished writing {len(chapters)} chapter transcript files to: {out_dir}")
    print(f"Wrote chapter table to: {table_path}")


if __name__ == "__main__":
    # Usage:
    #   python scripts/split_transcript_into_chapters.py <folder-with-full_transcript-and-chapters>
    #
    # Example (using a video ID folder created by scripts/youtube.py and scripts/create_chapters.py):
    #   python scripts/split_transcript_into_chapters.py 5eMytPBgmVs
    #
    # If only a bare folder name or video ID is provided, it is resolved
    # relative to the project root.
    if len(sys.argv) < 2:
        print(
            "Usage: python scripts/split_transcript_into_chapters.py <folder> | <path/to/full_transcript.json>",
            file=sys.stderr,
        )
        raise SystemExit(1)

    project_root = Path(__file__).resolve().parent.parent
    transcript_dir = resolve_transcript_dir(Path(sys.argv[1]), project_root)

    split_transcript_into_chapters(transcript_dir)


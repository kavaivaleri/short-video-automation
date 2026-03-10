from pathlib import Path
import json
from typing import List, Dict, Any


def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def split_cleaned_into_chapters() -> None:
    """
    Use chapters.json to slice full_transcript_cleaned.json into
    per-chapter transcript files.

    Inputs:
      outputs/transcripts/full_transcript_cleaned.json
        { "segments": [ { "start": float, "end": float, "text": str }, ... ] }

      outputs/transcripts/chapters.json
        {
          "chapters": [
            { "start": float, "title": str, "summary": str },
            ...
          ]
        }

    Output (one file per chapter):
      outputs/transcripts/chapters/chapter_0001.json, chapter_0002.json, ...
        {
          "chapter": {
            "index": int,
            "start": float,
            "title": str,
            "summary": str
          },
          "segments": [
            { "start": float, "end": float, "text": str },
            ...
          ]
        }
    """
    base_dir = Path(__file__).resolve().parent.parent
    transcripts_dir = base_dir / "outputs" / "transcripts"
    cleaned_path = transcripts_dir / "full_transcript_cleaned.json"
    chapters_path = transcripts_dir / "chapters.json"
    out_dir = transcripts_dir / "chapters"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading cleaned transcript from: {cleaned_path}")
    cleaned = load_json(cleaned_path)
    segments: List[Dict[str, Any]] = cleaned.get("segments", [])
    print(f"Loaded {len(segments)} cleaned segments.")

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

        out_path = out_dir / f"chapter_{chap_idx + 1:04d}.json"
        print(
            f"Writing chapter {chap_idx + 1} "
            f"({chapter.get('title', '').strip()!r}) "
            f"with {len(chapter_segments)} segments to {out_path.name}"
        )

        out_path.write_text(
            json.dumps(
                {
                    "chapter": {
                        "index": chap_idx + 1,
                        "start": chap_start,
                        "end": chap_end,
                        "title": chapter.get("title", ""),
                        "summary": chapter.get("summary", ""),
                        "text": chapter_text,
                    },
                    "segments": chapter_segments,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    print(f"Finished writing {len(chapters)} chapter transcript files to: {out_dir}")


if __name__ == "__main__":
    split_cleaned_into_chapters()


#!/usr/bin/env python3
"""
Generate an SRT subtitle file from a cleaned transcript JSON.

Input:
    outputs/transcripts/full_transcript_cleaned.json

Output:
    outputs/captions/full_transcript_cleaned.srt
"""

import json
import sys
from pathlib import Path
from typing import Optional, Union

# Ensure the project root (where config.py lives) is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config

def format_timestamp_srt(seconds: float) -> str:
    """Convert seconds to SRT timestamp format (HH:MM:SS,mmm)."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def generate_full_srt_from_cleaned(
    input_path: Optional[Union[Path, str]] = None,
    output_path: Optional[Union[Path, str]] = None,
) -> Path:
    """
    Generate an SRT file for the entire video from a cleaned transcript JSON.

    The JSON is expected to have the structure:
        {
          "segments": [
            {"start": float, "end": float, "text": str},
            ...
          ]
        }
    """
    if input_path is None:
        input_path = config.TRANSCRIPTS_DIR / "full_transcript_cleaned.json"
    else:
        input_path = Path(input_path)

    if output_path is None:
        output_path = config.CAPTIONS_DIR / "full_transcript_cleaned.srt"
    else:
        output_path = Path(output_path)

    if not input_path.exists():
        raise FileNotFoundError(f"Cleaned transcript JSON not found: {input_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    segments = data.get("segments", [])
    if not segments:
        raise ValueError(f"No segments found in cleaned transcript: {input_path}")

    with open(output_path, "w", encoding="utf-8") as f:
        for idx, seg in enumerate(segments, 1):
            start = float(seg["start"])
            end = float(seg["end"])
            text = str(seg["text"]).strip()

            start_ts = format_timestamp_srt(start)
            end_ts = format_timestamp_srt(end)

            f.write(f"{idx}\n")
            f.write(f"{start_ts} --> {end_ts}\n")
            f.write(f"{text}\n\n")

    print(f"SRT file generated: {output_path}")
    return output_path


if __name__ == "__main__":
    generate_full_srt_from_cleaned()


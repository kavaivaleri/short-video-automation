from pathlib import Path
import json


def merge_cleaned_segments() -> None:
    """
    Merge all cleaned segments from segment_*.json files into a single transcript.

    Input files:
      outputs/transcripts/segments_before_after/segment_*.json
      Each file has:
        {
          "original": [...],
          "cleaned": [
            {"start": float, "end": float, "text": str},
            ...
          ]
        }

    Output file:
      outputs/transcripts/full_transcript_cleaned.json
      {
        "segments": [
          {"start": float, "end": float, "text": str},
          ...
        ]
      }
    """
    base_dir = Path(__file__).resolve().parent.parent
    segments_dir = base_dir / "outputs" / "transcripts" / "segments_before_after"
    out_path = base_dir / "outputs" / "transcripts" / "full_transcript_cleaned.json"

    all_segments = []

    print(f"Looking for cleaned segments in: {segments_dir}")
    files = sorted(segments_dir.glob("segment_*.json"))
    print(f"Found {len(files)} files.")

    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        cleaned = data.get("cleaned")

        if not cleaned:
            print(f"Skipping {path.name}: no 'cleaned' key or empty list.")
            continue

        print(f"Adding {len(cleaned)} cleaned segments from {path.name}")

        for seg in cleaned:
            text = seg.get("text", "")
            # Optionally skip segments that were fully filtered out
            if text is None or text == "":
                continue

            all_segments.append(
                {
                    "start": seg.get("start"),
                    "end": seg.get("end"),
                    "text": text,
                }
            )

    print(f"Total cleaned segments collected: {len(all_segments)}")

    out_path.write_text(
        json.dumps({"segments": all_segments}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Wrote merged cleaned transcript to: {out_path}")


if __name__ == "__main__":
    merge_cleaned_segments()


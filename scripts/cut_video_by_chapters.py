from pathlib import Path
import json
import subprocess


def cut_video_by_chapters(
    video_path: Path,
    chapters_path: Path,
    output_dir: Path,
) -> None:
    """
    Use chapter start/end times from chapters.json to cut a video into pieces.

    Inputs:
      - video_path: path to the full video file
      - chapters_path: outputs/transcripts/chapters.json
        {
          "chapters": [
            { "start": float, "title": str, "summary": str },
            ...
          ]
        }

    Output:
      - One file per chapter in `output_dir`, named:
          chapter_0001.mp4, chapter_0002.mp4, ...
    """
    print(f"Video file: {video_path}")
    print(f"Chapters JSON: {chapters_path}")

    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if not chapters_path.exists():
        raise FileNotFoundError(f"Chapters file not found: {chapters_path}")

    chapters_data = json.loads(chapters_path.read_text(encoding="utf-8"))
    chapters = chapters_data.get("chapters", [])
    if not chapters:
        raise ValueError("No chapters found in chapters.json")

    # Sort chapters by start time to be safe
    chapters = sorted(chapters, key=lambda c: c.get("start", 0.0))

    # Derive end times (next chapter's start, or video end inferred from last chapter duration if provided)
    # If your chapters.json already has "end", you can just use that instead.
    # For now we infer end = next chapter's start, and for the last one we just don't pass -to (until end of file).
    output_dir.mkdir(parents=True, exist_ok=True)

    for idx, chapter in enumerate(chapters):
        start = float(chapter.get("start", 0.0))
        # Next chapter's start; for the last one, we'll omit -to so it goes to the end of the file.
        end = None
        if idx + 1 < len(chapters):
            end = float(chapters[idx + 1].get("start", start))

        out_file = output_dir / f"chapter_{idx + 1:04d}.mp4"
        print(
            f"Cutting chapter {idx + 1}: start={start:.3f}s, "
            f"end={'EOF' if end is None else f'{end:.3f}s'} -> {out_file.name}"
        )

        # Build ffmpeg command
        cmd = [
            "ffmpeg",
            "-y",  # overwrite without asking
            "-i",
            str(video_path),
            "-ss",
            str(start),
        ]
        if end is not None:
            cmd += ["-to", str(end)]
        cmd += [
            "-c",
            "copy",  # stream copy, no re-encode
            str(out_file),
        ]

        subprocess.run(cmd, check=True)

    print(f"Finished cutting {len(chapters)} chapter files to {output_dir}")


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent.parent
    video_file = base_dir / "Stream Processing with PyFlink - Alexey Grigorev.mp4"
    chapters_json = base_dir / "outputs" / "transcripts" / "chapters.json"
    out_dir = base_dir / "outputs" / "video_chapters"

    cut_video_by_chapters(video_file, chapters_json, out_dir)


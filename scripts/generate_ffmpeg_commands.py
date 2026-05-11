"""
Generate chapter-based ffmpeg split commands from `chapters-table.csv`.

Description:
- Reads chapters from CSV columns: `chapter`, `start`, `end`, `social_post`
- Keeps only rows where `social_post` is not empty
- Builds ffmpeg commands for each chapter: `ffmpeg -ss START -to END -i input.mp4 -c copy output_name.mp4`
- Uses the chapter id as output filename (for example `chapter_0002.mp4`)
- Appends `https://www.youtube.com/watch?v=<folder_name>` and then a `Commands:`
  section in `youtube-chapters.txt`

Usage:
  python3 scripts/generate_ffmpeg_commands.py
  python3 scripts/generate_ffmpeg_commands.py oMmJvlNuDZE
  python3 scripts/generate_ffmpeg_commands.py oMmJvlNuDZE/chapters-table.csv
  python3 scripts/generate_ffmpeg_commands.py --input-file my_video.mp4
  python3 scripts/generate_ffmpeg_commands.py --csv-file oMmJvlNuDZE/chapters-table.csv --output-file oMmJvlNuDZE/youtube-chapters.txt --input-file my_video.mp4
"""

import argparse
import csv
import re
from typing import Optional
from pathlib import Path


def build_commands(chapters, input_file: str):
    """
    Build ffmpeg command strings from chapter rows.
    """
    commands = []
    for chapter_id, start, end in chapters:
        output_name = f"{chapter_id}.mp4"

        if end:
            cmd = f"ffmpeg -ss {start} -to {end} -i {input_file} -c copy {output_name}"
        else:
            cmd = f"ffmpeg -ss {start} -i {input_file} -c copy {output_name}"

        commands.append(cmd)
    return commands


def resolve_paths(
    source: Optional[Path],
    csv_file: Optional[Path],
    output_file: Optional[Path],
):
    """
    Resolve CSV input and youtube-chapters.txt output from:
    - positional source (folder or CSV path), or
    - explicit --csv-file / --output-file args.
    """
    if source is None:
        source = Path(".")

    resolved_csv = csv_file
    resolved_output = output_file

    if source.is_dir():
        if resolved_csv is None:
            resolved_csv = source / "chapters-table.csv"
        if resolved_output is None:
            resolved_output = source / "youtube-chapters.txt"
    else:
        if resolved_csv is None:
            resolved_csv = source
        if resolved_output is None:
            resolved_output = source.parent / "youtube-chapters.txt"

    return resolved_csv, resolved_output


def load_social_chapters(csv_path: Path):
    """
    Load chapters from CSV where social_post is non-empty.
    """
    chapters = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        required = {"chapter", "start", "end", "social_post"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise SystemExit(
                f"CSV is missing required columns {sorted(required)}: {csv_path}"
            )

        for row in reader:
            social_post = (row.get("social_post") or "").strip()
            if not social_post:
                continue

            chapter_id = (row.get("chapter") or "").strip()
            start = (row.get("start") or "").strip()
            end = (row.get("end") or "").strip()

            if not chapter_id:
                continue
            if not start or not re.match(r"^\d{2}:\d{2}:\d{2}$", start):
                continue
            if end and not re.match(r"^\d{2}:\d{2}:\d{2}$", end):
                continue

            chapters.append((chapter_id, start, end))

    return chapters


def main():
    parser = argparse.ArgumentParser(
        description="Generate ffmpeg commands from chapters-table.csv rows "
        "with non-empty social_post and append them under a 'Commands:' "
        "section in youtube-chapters.txt.",
        epilog=(
            "Examples:\n"
            "  python scripts/generate_ffmpeg_commands.py\n"
            "  python scripts/generate_ffmpeg_commands.py oMmJvlNuDZE\n"
            "  python scripts/generate_ffmpeg_commands.py oMmJvlNuDZE/chapters-table.csv\n"
            "  python scripts/generate_ffmpeg_commands.py --input-file my_video.mp4\n"
            "  python scripts/generate_ffmpeg_commands.py "
            "--csv-file oMmJvlNuDZE/chapters-table.csv --output-file "
            "oMmJvlNuDZE/youtube-chapters.txt --input-file my_video.mp4"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "source",
        nargs="?",
        type=Path,
        default=None,
        help="Folder containing chapters-table.csv and youtube-chapters.txt, "
        "or direct path to chapters-table.csv",
    )
    parser.add_argument(
        "--csv-file",
        type=Path,
        default=None,
        help="Explicit path to chapters-table.csv (overrides positional source)",
    )
    parser.add_argument(
        "--output-file",
        type=Path,
        default=None,
        help="Explicit path to youtube-chapters.txt output",
    )
    parser.add_argument(
        "--input-file",
        default="input.mp4",
        help="Input video file name to use in ffmpeg commands",
    )

    args = parser.parse_args()

    csv_path, output_path = resolve_paths(args.source, args.csv_file, args.output_file)
    if not csv_path.exists():
        raise SystemExit(f"CSV file not found: {csv_path}")
    if not output_path.exists():
        raise SystemExit(f"Output file not found: {output_path}")

    chapters = load_social_chapters(csv_path)

    if not chapters:
        raise SystemExit("No chapters with non-empty social_post found.")

    commands = build_commands(chapters, args.input_file)
    text = output_path.read_text(encoding="utf-8")

    # Prepare block to append. Place URL before the Commands heading.
    folder_name = output_path.parent.name
    youtube_url = f"https://www.youtube.com/watch?v={folder_name}"
    heading = "Commands:"
    if heading in text or youtube_url in text:
        new_text = text.rstrip() + "\n"
    else:
        new_text = text.rstrip() + "\n\n" + youtube_url + "\n" + heading + "\n"

    new_text += "\n".join(commands) + "\n"

    output_path.write_text(new_text, encoding="utf-8")


if __name__ == "__main__":
    main()


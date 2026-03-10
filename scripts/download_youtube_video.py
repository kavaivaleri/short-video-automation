import os
import re
import sys
import time
from pathlib import Path
from pytube import YouTube
from typing import Optional
from urllib.parse import quote
from dotenv import load_dotenv


def extract_video_id(url_or_id: str) -> str:
    """Extract YouTube video ID from a URL or return as-is if already an ID."""
    patterns = [
        r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([a-zA-Z0-9_-]{11})",
        r"^([a-zA-Z0-9_-]{11})$",
    ]
    for pattern in patterns:
        match = re.search(pattern, url_or_id)
        if match:
            return match.group(1)
    return url_or_id

def download_video(url_or_id: str, out_dir: Path) -> Path:
    """
    Download a YouTube video to the given directory.

    - Reuses `extract_video_id` from `scripts.youtube`.
    """
    # Load environment variables (for proxy credentials, etc.)
    load_dotenv(Path(__file__).resolve().parent / ".env")

    video_id = extract_video_id(url_or_id)

    yt = YouTube(f"https://www.youtube.com/watch?v={video_id}")
    stream = yt.streams.get_highest_resolution()

    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = Path(stream.download(output_path=str(out_dir)))
    return output_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/download_youtube_video.py <video-url-or-id>")
        raise SystemExit(1)

    target = sys.argv[1]
    output_dir = Path("inputs/videos")

    out = download_video(target, output_dir)
    print(f"Saved video to {out}")


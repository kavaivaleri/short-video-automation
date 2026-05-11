#!/usr/bin/env python3
"""
Download YouTube transcripts and save them in a reusable JSON format, with optional proxy support.

This script:
- Accepts a YouTube URL or bare video ID, normalizes it to an 11-character ID, and fetches the transcript via `youtube_transcript_api`, optionally using Oxylabs proxy credentials from the environment.
- Produces `full_transcript.json` under a folder named after the video ID at the project root, shaped like Whisper output: `{ "text": "<full transcript>", "segments": [{ "start": float, "end": float, "text": str }, ...] }`.
"""

import os
import re
import sys
import time
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, quote, unquote, urlparse

from dotenv import load_dotenv
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api.proxies import GenericProxyConfig


_VIDEO_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")


def extract_video_id(url_or_id: str, _nested: int = 0) -> str:
    """
    Extract a clean 11‑character YouTube video ID from:
    - full watch URLs (with or without extra query params, e.g. ?si=...)
    - youtu.be short URLs
    - embed URLs
    - a bare ID, possibly with trailing query params

    Raises ValueError if no valid ID can be found (never returns a full URL).
    """
    if _nested > 4:
        raise ValueError(
            "Could not parse a valid YouTube video ID from nested or malformed URLs."
        )

    raw = url_or_id.strip()

    if _VIDEO_ID_RE.match(raw):
        return raw

    parsed = urlparse(raw)
    host = (parsed.netloc or "").lower()
    path = (parsed.path or "").rstrip("/")
    query = parse_qs(parsed.query)

    # youtu.be/<id> or youtube.com/shorts/<id>
    if "youtu.be" in host:
        first = path.split("/")[-1] if path else ""
        first = unquote(first).strip()
        if _VIDEO_ID_RE.match(first):
            return first

    if "youtube.com" in host or "youtube-nocookie.com" in host:
        if "v" in query:
            v = unquote((query["v"][0] or "").strip())
            if _VIDEO_ID_RE.match(v):
                return v
            # Broken paste: v= is itself a URL — try once more on that value
            if v.startswith("http") or "youtu" in v:
                return extract_video_id(v, _nested=_nested + 1)

        for pattern in (
            r"/embed/([a-zA-Z0-9_-]{11})",
            r"/v/([a-zA-Z0-9_-]{11})",
            r"/shorts/([a-zA-Z0-9_-]{11})",
            r"/live/([a-zA-Z0-9_-]{11})",
        ):
            m = re.search(pattern, path)
            if m and _VIDEO_ID_RE.match(m.group(1)):
                return m.group(1)

    # Regex paths (watch URL may appear in non-standard fragments)
    for pattern in (
        r"(?:youtube\.com/watch\?v=)([a-zA-Z0-9_-]{11})\b",
        r"(?:youtu\.be/)([a-zA-Z0-9_-]{11})\b",
        r"(?:youtube\.com/embed/)([a-zA-Z0-9_-]{11})\b",
    ):
        match = re.search(pattern, raw)
        if match:
            return match.group(1)

    # Word-bounded 11-char id anywhere (avoids matching substrings inside longer tokens)
    fb = re.search(r"(?<![a-zA-Z0-9_-])([a-zA-Z0-9_-]{11})(?![a-zA-Z0-9_-])", raw)
    if fb:
        return fb.group(1)

    raise ValueError(
        "Could not parse a valid 11-character YouTube video ID. "
        "Use a URL that includes ?v=VIDEO_ID (e.g. https://www.youtube.com/watch?v=5eMytPBgmVs), "
        "a youtu.be/VIDEO_ID link, or paste the bare 11-character ID."
    )


def format_timestamp(seconds: float) -> str:
    """Convert seconds to H:MM:SS if > 1 hour, else M:SS."""
    total_seconds = int(seconds)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)

    if hours > 0:
        return f"{hours}:{minutes:02}:{secs:02}"
    else:
        return f"{minutes}:{secs:02}"


def make_subtitles(transcript) -> str:
    """Format transcript entries into timestamped subtitle text."""
    lines = []
    for entry in transcript:
        ts = format_timestamp(entry.start)
        text = entry.text.replace("\n", " ")
        lines.append(ts + " " + text)
    return "\n".join(lines)


def _build_proxy_url() -> Optional[str]:
    """Build Oxylabs proxy URL from user, endpoint, and password. Uses one-time sessions (random IP each request)."""
    user = os.environ.get("OXYLABS_USER")
    endpoint = os.environ.get("OXYLABS_ENDPOINT")
    password = os.environ.get("OXYLABS_PASSWORD")
    if not user or not endpoint or not password:
        return None
    username = f"customer-{user}"
    return f"http://{username}:{quote(password, safe='')}@{endpoint}"


def create_api() -> YouTubeTranscriptApi:
    """Create YouTubeTranscriptApi instance, with proxy if Oxylabs credentials are set."""
    # Load .env from the project root (where main.py lives)
    load_dotenv(Path(__file__).resolve().parent / ".env")
    proxy_url = _build_proxy_url()

    if proxy_url:
        proxy_config = GenericProxyConfig(
            http_url=proxy_url,
            https_url=proxy_url,
        )
        return YouTubeTranscriptApi(proxy_config=proxy_config)

    return YouTubeTranscriptApi()


def fetch_transcript_data(video_id: str, retries: int = 3) -> dict:
    """
    Fetch transcript and return in the same structure as Whisper output used
    in the rest of the pipeline:
        {
            "text": "<full transcript text>",
            "segments": [
                {"start": float, "end": float, "text": str},
                ...
            ]
        }
    """
    for attempt in range(retries):
        try:
            api = create_api()
            transcript = api.fetch(video_id)

            segments: list[dict] = []
            full_text_parts: list[str] = []

            for entry in transcript:
                start = float(entry.start)
                duration = float(entry.duration)
                end = start + duration
                text = entry.text.replace("\n", " ").strip()

                segments.append(
                    {
                        "start": start,
                        "end": end,
                        "text": text,
                    }
                )
                if text:
                    full_text_parts.append(text)

            return {
                "text": " ".join(full_text_parts),
                "segments": segments,
            }
        except Exception as e:
            if attempt < retries - 1:
                wait = 2**attempt
                print(
                    f"Attempt {attempt + 1} failed: {e}. Retrying in {wait}s...",
                    file=sys.stderr,
                )
                time.sleep(wait)
            else:
                raise


def fetch_transcript_text(video_id: str, retries: int = 3) -> str:
    """Fetch transcript and return as formatted subtitle text. Retries on failure."""
    for attempt in range(retries):
        try:
            api = create_api()
            transcript = api.fetch(video_id)
            return make_subtitles(transcript)
        except Exception as e:
            if attempt < retries - 1:
                wait = 2**attempt
                print(f"Attempt {attempt + 1} failed: {e}. Retrying in {wait}s...", file=sys.stderr)
                time.sleep(wait)
            else:
                raise


def fetch_transcript_cached(video_id: str) -> str:
    """Fetch transcript with local file caching."""
    cache_dir = Path.home() / ".cache" / "youtube_transcripts"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{video_id}.txt"

    if cache_file.exists():
        return cache_file.read_text(encoding="utf-8")

    subtitles = fetch_transcript_text(video_id)
    cache_file.write_text(subtitles, encoding="utf-8")
    return subtitles


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/youtube.py <video-url-or-id>", file=sys.stderr)
        sys.exit(1)

    raw_input = sys.argv[1]
    video_id = extract_video_id(raw_input)

    # Fetch transcript data in structured JSON form
    data = fetch_transcript_data(video_id)

    # Save under outputs/transcripts/<video_id>/full_transcript.json
    project_root = Path(__file__).resolve().parent.parent
    out_dir = project_root / video_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "full_transcript.json"

    import json

    out_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Wrote transcript JSON to: {out_path}")


#!/usr/bin/env python3
"""
Create Typefully drafts for each chapter that has a social post.

For each row in `chapters-table.csv` where `social_post` is non-empty, this script:
- Finds the corresponding MP4 file (e.g. `chapter_0003.mp4`) in the same folder.
- Uploads the media to Typefully for social set 182343.
- Creates a draft on the configured platforms with the chapter's `social_post` text and the uploaded media attached.

Environment:
- TYPEFULLY_API_KEY must be set (e.g. in `.env`).

Usage examples (from project root):
  python3 scripts/create_typefully_drafts.py oMmJvlNuDZE/chapters-table.csv
  python3 scripts/create_typefully_drafts.py --csv oMmJvlNuDZE/chapters-table.csv --folder oMmJvlNuDZE
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import requests
from dotenv import load_dotenv


TYPEFULLY_BASE_URL = "https://api.typefully.com/v2"
SOCIAL_SET_ID = 182343
SOCIAL_POST_COL = "social_post"


@dataclass
class ChapterRow:
    chapter_id: str
    social_post: str
    title: str | None = None


def load_env_api_key() -> str:
    load_dotenv()
    api_key = os.getenv("TYPEFULLY_API_KEY")
    if not api_key:
        raise RuntimeError(
            "TYPEFULLY_API_KEY is not set. Add it to your environment or .env file."
        )
    return api_key


def read_chapters(csv_path: Path) -> List[ChapterRow]:
    rows: List[ChapterRow] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise SystemExit(f"CSV has no header: {csv_path}")
        required = {"chapter", SOCIAL_POST_COL}
        if not required.issubset(set(reader.fieldnames)):
            raise SystemExit(
                f"CSV missing required columns {sorted(required)} in {csv_path}"
            )
        for row in reader:
            chapter_id = (row.get("chapter") or "").strip()
            social_post = (row.get(SOCIAL_POST_COL) or "").strip()
            title = (row.get("title") or "").strip() or None
            if not chapter_id or not social_post:
                continue
            rows.append(ChapterRow(chapter_id=chapter_id, social_post=social_post, title=title))
    if not rows:
        raise SystemExit(f"No rows with non-empty {SOCIAL_POST_COL} in {csv_path}")
    return rows


def find_mp4_for_chapter(folder: Path, chapter_id: str) -> Path:
    candidate = folder / f"{chapter_id}.mp4"
    if candidate.is_file():
        return candidate
    raise FileNotFoundError(f"MP4 not found for {chapter_id}: {candidate}")


def _request_typefully(
    method: str,
    api_key: str,
    path: str,
    json_body: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    url = f"{TYPEFULLY_BASE_URL}{path}"
    resp = requests.request(
        method,
        url,
        json=json_body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        timeout=60,
    )
    if resp.status_code >= 400:
        raise RuntimeError(
            f"Typefully API error {resp.status_code} on {method} {path}: {resp.text}"
        )
    if resp.text.strip():
        return resp.json()
    return {}


def post_typefully(
    api_key: str,
    path: str,
    json_body: Dict[str, Any],
) -> Dict[str, Any]:
    return _request_typefully("POST", api_key, path, json_body)


def patch_typefully(
    api_key: str,
    path: str,
    json_body: Dict[str, Any],
) -> Dict[str, Any]:
    return _request_typefully("PATCH", api_key, path, json_body)


def upload_media(api_key: str, social_set_id: int, file_path: Path) -> str:
    """
    1) Call Typefully media/upload to get presigned S3 URL + media_id.
    2) PUT raw file bytes to the upload URL.
    3) Return media_id for attaching to drafts.
    """
    body = {"file_name": file_path.name}
    data = post_typefully(
        api_key,
        f"/social-sets/{social_set_id}/media/upload",
        body,
    )
    media_id = data.get("media_id")
    upload_url = data.get("upload_url")
    if not media_id or not upload_url:
        raise RuntimeError(f"Unexpected media/upload response: {data}")

    with file_path.open("rb") as f:
        put_resp = requests.put(upload_url, data=f.read(), timeout=300)
    if put_resp.status_code not in (200, 204):
        raise RuntimeError(
            f"Failed to upload media to S3 (status {put_resp.status_code}): {put_resp.text}"
        )
    return media_id


def get_media_status(api_key: str, social_set_id: int, media_id: str) -> Dict[str, Any]:
    """
    Fetch media processing status from Typefully.
    """
    url = f"{TYPEFULLY_BASE_URL}/social-sets/{social_set_id}/media/{media_id}"
    resp = requests.get(
        url,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30,
    )
    if resp.status_code >= 400:
        raise RuntimeError(
            f"Typefully API error {resp.status_code} on /social-sets/{social_set_id}/media/{media_id}: {resp.text}"
        )
    return resp.json()


def wait_for_media_ready(
    api_key: str,
    social_set_id: int,
    media_id: str,
    *,
    max_wait_seconds: int = 600,
    poll_interval: float = 5.0,
    initial_sleep_seconds: int = 120,
) -> None:
    """
    Wait for media processing to complete before attaching it to a draft.

    Strategy:
    - Sleep for `initial_sleep_seconds` first to give Typefully time to process.
    - Then poll the media status endpoint until the media is ready or times out.
    """
    deadline = time.time() + max_wait_seconds

    if initial_sleep_seconds > 0:
        time.sleep(initial_sleep_seconds)

    while True:
        status_data = get_media_status(api_key, social_set_id, media_id)
        status = status_data.get("status")
        if status == "ready":
            return
        if status == "error":
            raise RuntimeError(
                f"Media {media_id} failed processing: {status_data.get('error_reason')}"
            )
        if time.time() >= deadline:
            raise RuntimeError(
                f"Media {media_id} still not ready after {max_wait_seconds}s (status={status!r})"
            )
        time.sleep(poll_interval)


def attach_media_to_draft(
    api_key: str,
    social_set_id: int,
    draft_id: int,
    text: str,
    media_id: str,
) -> Dict[str, Any]:
    """
    PATCH the draft to attach the uploaded media.
    """
    payload = {
        "platforms": build_platforms_payload(text, media_id),
    }
    return patch_typefully(
        api_key,
        f"/social-sets/{social_set_id}/drafts/{draft_id}",
        payload,
    )


def build_platforms_payload(text: str, media_id: str | None = None) -> Dict[str, Any]:
    """
    Build the `platforms` section for the create-draft request.

    This targets X (Twitter) only, using the schema from the Typefully docs:
    {
      "platforms": {
        "x": {
          "enabled": true,
          "posts": [
            { "text": "...", "media_ids": ["..."] }
          ],
          "settings": { ... }
        }
      }
    }

    If you want to add LinkedIn or others, extend this with additional
    platform keys following the same shape.
    """
    post: Dict[str, Any] = {"text": text}
    if media_id:
        post["media_ids"] = [media_id]

    return {
        "x": {
            "enabled": True,
            "posts": [post],
            "settings": {},
        }
    }


def create_draft_for_chapter(
    api_key: str,
    social_set_id: int,
    chapter: ChapterRow,
    media_id: str | None = None,
) -> Dict[str, Any]:
    draft_title = chapter.title or chapter.chapter_id
    payload = {
        "draft_title": draft_title,
        "scratchpad_text": None,
        "platforms": build_platforms_payload(chapter.social_post, media_id),
    }
    return post_typefully(
        api_key,
        f"/social-sets/{social_set_id}/drafts",
        payload,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create Typefully drafts for each chapter in chapters-table.csv "
            "that has a non-empty social_post, and attach the corresponding MP4."
        )
    )
    parser.add_argument(
        "csv",
        help="Path to chapters-table.csv",
    )
    parser.add_argument(
        "--folder",
        help="Folder containing chapter_XXXX.mp4 files (default: CSV parent folder).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be done without calling the Typefully API.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    project_root = Path(__file__).resolve().parent.parent

    csv_path = Path(args.csv)
    if not csv_path.is_absolute():
        csv_path = project_root / csv_path
    if not csv_path.is_file():
        print(f"ERROR: CSV not found: {csv_path}", file=sys.stderr)
        raise SystemExit(1)

    folder = Path(args.folder) if args.folder else csv_path.parent
    if not folder.is_absolute():
        folder = project_root / folder

    chapters = read_chapters(csv_path)

    if args.dry_run:
        print(f"Would process {len(chapters)} chapters from {csv_path}")
        for ch in chapters:
            mp4 = find_mp4_for_chapter(folder, ch.chapter_id)
            print(f"- {ch.chapter_id}: MP4={mp4.name}, title={ch.title!r}")
        return

    api_key = load_env_api_key()

    for ch in chapters:
        # 1) Create a text-only draft first
        print(f"Creating text draft for {ch.chapter_id} …", file=sys.stderr)
        draft = create_draft_for_chapter(api_key, SOCIAL_SET_ID, ch, media_id=None)
        draft_id = draft.get("id")
        print(f"  Created draft id={draft_id}", file=sys.stderr)

        # 2) Then upload the video, without attaching it to the draft
        try:
            mp4_path = find_mp4_for_chapter(folder, ch.chapter_id)
        except FileNotFoundError as e:
            print(f"SKIP upload for {ch.chapter_id}: {e}", file=sys.stderr)
            continue

        print(f"Uploading media for {ch.chapter_id} ({mp4_path.name}) …", file=sys.stderr)
        media_id = upload_media(api_key, SOCIAL_SET_ID, mp4_path)
        print(f"  Uploaded media_id={media_id}", file=sys.stderr)

        if draft_id is None:
            print(
                f"  WARN: no draft id for {ch.chapter_id}; cannot attach media {media_id}",
                file=sys.stderr,
            )
            continue

        # 3) Wait for media to be ready and attach it to the draft
        print(f"  Waiting for media to be ready …", file=sys.stderr)
        wait_for_media_ready(api_key, SOCIAL_SET_ID, media_id)

        print(f"  Attaching media to draft {draft_id} …", file=sys.stderr)
        attach_media_to_draft(api_key, SOCIAL_SET_ID, int(draft_id), ch.social_post, media_id)
        print(f"  Attached media to draft {draft_id}", file=sys.stderr)


if __name__ == "__main__":
    main()


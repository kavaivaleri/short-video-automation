#!/usr/bin/env python3
"""
Generate educational social media posts from video chapters.

This script can:
- Take a single `chapter_XXXX.json` file (with title/summary/text) and produce one polished explainer post using the OpenAI API.
- Or, in batch mode, scan a `chapters/` directory for `chapter_*.json` files marked `standalone_post_candidate == "yes"`, generate posts for them, and write the results into a `chapters-table.csv` (creating/updating the `social_post` column).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from openai import OpenAI


SYSTEM_PROMPT = """You are a social media editor for technical educational content.

The user message is one JSON object. It includes chapter fields from this project's chapter transcript files (`chapter_*.json` in a `chapters/` folder), serialized as:
- `title` — chapter title
- `summary` — chapter summary
- `transcript_excerpt` — the chapter transcript text (same content as in those JSON files)

It may also include:
- `event_description` — a short description of the full workshop, livestream, or video you are promoting (may be an empty string if not provided)

Your task:

1. Decide whether the material contains a clear, self-sufficient idea for a stand-alone post that can promote the full event. When `event_description` is non-empty, align framing and the CTA with that event; when it is empty, still end with a light CTA to watch the full video.
2. If yes, write the post directly around that idea.
3. If not, ignore the chapter and move on to the next one.

Writing rules:
- Use the format that best fits the topic, such as: how-to, what/why explanation, short tutorial, checklist, listicle.
- The final post must feel complete and useful even for someone who has not watched the video.
- Do not summarize the transcript line by line.
- Do not mention weak or missing context.
- Do not use expressions like "this isn't just ..., it's ..."
- Do not use hype, dramatic contrast, or exaggerated marketing language.
- Use only straight quotes (" and ').
- Keep the wording factual, direct, precise, and natural.
- Write a self-contained explainer post.
- Use general knowledge only to clarify the idea, not to invent unsupported claims.
- Stay grounded in the provided material.
- Do not invent examples, numbers, or claims.
- Include one practical takeaway.
- End with a light CTA to watch the full video.

Quality check:

- The post must contain one clear educational point.
- It must be understandable and useful without video context.
- If it does not feel complete on its own, rewrite it around the broader topic.

Context:
DataTalksClub is an educational community for data science, machine learning, and data engineering. It shares free courses, workshops, webinars, and practical learning resources for aspiring and current data professionals.

Voice and style:

- Clear, direct, practical, intelligent, non-hype
- Concise and engaging
- Community-focused, not corporate
- No formatting
- No hashtags unless requested
- No em dashes
- Max 2 emojis, used sparingly
- Avoid filler transitions and overused AI-sounding phrases

"""


def chapter_to_payload(
    chapter: dict[str, Any],
    *,
    event_description: str = "",
) -> dict[str, Any]:
    title = chapter.get("title", "")
    summary = chapter.get("summary", "")
    text = chapter.get("text", "")
    if not any([title, summary, text]):
        raise ValueError(
            "Chapter has no usable content. Expected at least one of "
            "`title`, `summary`, or `text`."
        )
    return {
        "event_description": event_description.strip(),
        "title": title,
        "summary": summary,
        "transcript_excerpt": text,
    }


def load_chapter_payload(
    chapter_json_path: Path,
    *,
    event_description: str = "",
) -> dict[str, Any]:
    data = json.loads(chapter_json_path.read_text(encoding="utf-8"))
    chapter = data.get("chapter", {})
    return chapter_to_payload(chapter, event_description=event_description)


def _openai_client() -> OpenAI:
    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to your environment or .env file.")
    return OpenAI(api_key=api_key)


def generate_post_text(client: OpenAI, payload: dict[str, Any], model: str) -> str:
    response = client.responses.create(
        model=model,
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps(payload, ensure_ascii=False),
            },
        ],
    )
    post = response.output_text.strip()
    if not post:
        raise RuntimeError("Model response was empty.")
    return post


def create_social_post(
    chapter_json_path: Path,
    model: str,
    output_path: Optional[Path] = None,
    client: Optional[OpenAI] = None,
    *,
    event_description: str = "",
) -> str:
    payload = load_chapter_payload(
        chapter_json_path,
        event_description=event_description,
    )
    own_client = client is None
    if own_client:
        client = _openai_client()
    assert client is not None
    post = generate_post_text(client, payload, model)

    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(post + "\n", encoding="utf-8")

    return post


def _chapter_json_sort_key(path: Path) -> int:
    m = re.match(r"chapter_(\d+)", path.stem, re.I)
    if m:
        return int(m.group(1))
    return 0


def read_chapters_table(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    return fieldnames, rows


def write_chapters_table(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


SOCIAL_POST_COL = "social_post"


def run_batch_chapters(
    chapters_dir: Path,
    table_path: Path,
    model: str,
    *,
    event_description: str = "",
) -> None:
    client = _openai_client()

    if not table_path.is_file():
        print(f"ERROR: chapters table not found: {table_path}", file=sys.stderr)
        raise SystemExit(1)

    fieldnames, rows = read_chapters_table(table_path)
    if SOCIAL_POST_COL not in fieldnames:
        fieldnames = fieldnames + [SOCIAL_POST_COL]
    for row in rows:
        row.setdefault(SOCIAL_POST_COL, "")

    by_chapter = {row["chapter"]: row for row in rows if row.get("chapter")}

    chapter_paths = sorted(chapters_dir.glob("chapter_*.json"), key=_chapter_json_sort_key)
    if not chapter_paths:
        print(f"No chapter_*.json files in: {chapters_dir}", file=sys.stderr)
        raise SystemExit(1)

    n_yes = 0
    n_written = 0
    for p in chapter_paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        chapter = data.get("chapter", {})
        cid = p.stem
        if str(chapter.get("standalone_post_candidate", "")).lower().strip() != "yes":
            continue

        n_yes += 1
        if cid not in by_chapter:
            print(
                f"  WARN: {cid} not in {table_path.name}; skipping API call.",
                file=sys.stderr,
            )
            continue

        print(f"Generating post for {cid} …", file=sys.stderr)
        try:
            payload = chapter_to_payload(chapter, event_description=event_description)
        except ValueError as e:
            print(f"  SKIP {cid}: {e}", file=sys.stderr)
            continue

        try:
            post = generate_post_text(client, payload, model)
        except Exception as e:
            print(f"  ERROR {cid}: {e}", file=sys.stderr)
            raise

        by_chapter[cid][SOCIAL_POST_COL] = post
        n_written += 1

    write_chapters_table(table_path, fieldnames, rows)
    print(
        f"Updated {table_path} ({n_written} posts written, {n_yes} yes chapters processed).",
        file=sys.stderr,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create educational social posts from chapter JSON, or batch-update chapters-table.csv.",
    )
    parser.add_argument(
        "path",
        help="Path to one chapter_XXXX.json file, or one chapters/ directory of them.",
    )
    parser.add_argument(
        "--model",
        default="gpt-5.4-mini",
        help="OpenAI model to use (default: gpt-5.4-mini).",
    )
    parser.add_argument(
        "--output",
        help="(Single-file mode) optional output path for the post text.",
    )
    parser.add_argument(
        "--table",
        help=(
            "(Batch mode) path to chapters-table.csv. "
            "Default: <parent of chapters dir>/chapters-table.csv"
        ),
    )
    parser.add_argument(
        "--event-description",
        metavar="TEXT",
        help="Short description of the full event/workshop (overrides SOCIAL_POST_EVENT_DESCRIPTION).",
    )
    parser.add_argument(
        "--event-description-file",
        metavar="PATH",
        help="Read event description from this UTF-8 text file (overrides --event-description).",
    )
    return parser.parse_args()


def resolve_event_description(args: argparse.Namespace, project_root: Path) -> str:
    if getattr(args, "event_description_file", None):
        p = Path(args.event_description_file)
        if not p.is_absolute():
            p = project_root / p
        return p.read_text(encoding="utf-8").strip()
    if getattr(args, "event_description", None):
        return str(args.event_description).strip()
    load_dotenv()
    return (os.getenv("SOCIAL_POST_EVENT_DESCRIPTION") or "").strip()


def main() -> None:
    args = parse_args()
    project_root = Path(__file__).resolve().parent.parent
    event_description = resolve_event_description(args, project_root)

    target = Path(args.path)
    if not target.is_absolute():
        target = project_root / target

    if target.is_dir():
        table_path = Path(args.table) if args.table else target.parent / "chapters-table.csv"
        if args.table and not table_path.is_absolute():
            table_path = project_root / table_path
        run_batch_chapters(
            target,
            table_path,
            args.model,
            event_description=event_description,
        )
        return

    output_path = Path(args.output) if args.output else None
    if output_path and not output_path.is_absolute():
        output_path = project_root / output_path

    post = create_social_post(
        chapter_json_path=target,
        model=args.model,
        output_path=output_path,
        event_description=event_description,
    )

    print(post)
    if output_path:
        print(f"\nWrote post to: {output_path}")


if __name__ == "__main__":
    main()

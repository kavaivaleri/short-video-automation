"""
Create topic-based chapters for a video transcript.

This script:
- Reads `full_transcript.json` from a given folder.
- Sends the transcript segments to OpenAI to detect topic-based chapters.
- Writes a `chapters.json` file in the same folder with chapter start times, titles, summaries, and a `standalone_post_candidate` flag for each chapter.
"""

from openai import OpenAI
from pydantic import BaseModel, Field
from typing import List, Literal
from pathlib import Path
import json
import os
import sys

from dotenv import load_dotenv


load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


class Chapter(BaseModel):
    start: float
    title: str
    summary: str
    standalone_post_candidate: Literal["yes", "no"] = Field(
        ...,
        description='Required for every chapter: "yes" if it has enough teachable substance for a stand-alone post; "no" if it is intro/housekeeping/thin content only.',
    )


class ChaptersResponse(BaseModel):
    chapters: List[Chapter]


def resolve_transcript_dir(arg_path: Path, project_root: Path) -> Path:
    """
    Accept either a folder that contains full_transcript.json or the path to
    full_transcript.json itself.
    """
    p = arg_path if arg_path.is_absolute() else project_root / arg_path
    p = p.resolve()
    if p.is_file() and p.name == "full_transcript.json":
        return p.parent
    return p


def create_chapters(transcript_dir: Path) -> None:
    """
    Use a full transcript JSON in a given folder to create topic-based chapters.

    Input (within `transcript_dir`):
      full_transcript.json
      {
        "segments": [
          {"start": float, "end": float, "text": str},
          ...
        ]
      }

    Output (within `transcript_dir`):
      chapters.json
      {
        "chapters": [
          {
            "start": float,
            "title": str,
            "summary": str,
            "standalone_post_candidate": "yes" | "no",
          },
          ...
        ]
      }
    transcript_dir: Path
        Directory that contains `full_transcript.json`. A `chapters.json`
        file will be written next to it.
    """
    transcript_path = transcript_dir / "full_transcript.json"
    out_path = transcript_dir / "chapters.json"

    print(f"Loading transcript from: {transcript_path}")
    data = json.loads(transcript_path.read_text(encoding="utf-8"))
    segments = data.get("segments", [])
    print(f"Loaded {len(segments)} cleaned segments.")

    prompt = """
You are creating chapters for a video transcript.

Task:
Divide this transcript into coherent chapters based on topic shifts.

Rules:
- Use the provided timestamps only.
- Choose chapter starts that align with actual transcript segment boundaries.
- Create concise, descriptive chapter titles.
- Avoid overly short chapters unless there is a clear structural reason.
- Prefer practical titles that would make sense to a viewer.

For EVERY chapter object, include standalone_post_candidate as "yes" or "no" only.

Set "yes" only if the chapter contains a self-contained, broadly useful educational idea that could work as a stand-alone post for someone without workshop context.

Set "no" if the chapter is mainly:

* intro, outro, agenda, housekeeping, or transition
* vague framing, motivation, or filler
* workshop-specific setup or instructions
* navigation of a notebook, repo, UI, or demo without a transferable lesson
* troubleshooting or operational commentary
* context-dependent discussion that is not useful on its own

A chapter can be "yes" only if it includes at least one of:

* a clear concept or explanation
* a practical takeaway
* a process, framework, or method
* a useful distinction or transferable insight

Return valid JSON with this shape:
{
  "chapters": [
    {
      "start": number,
      "title": string,
      "summary": string,
      "standalone_post_candidate": "yes"
    }
  ]
}
Use "yes" or "no" for standalone_post_candidate on each chapter (example shows "yes" only as illustration).
"""

    print("Requesting chapters from OpenAI...")
    response = client.responses.parse(
        model="gpt-5-mini-2025-08-07",
        input=[
            {
                "role": "system",
                "content": prompt,
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "segments": segments,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        text_format=ChaptersResponse,
    )

    chapters = response.output_parsed
    print(f"Received {len(chapters.chapters)} chapters.")

    out_path.write_text(
        chapters.model_dump_json(indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Wrote chapters to: {out_path}")


if __name__ == "__main__":
    # Usage:
    #   python scripts/create_chapters.py /path/to/folder
    #   python scripts/create_chapters.py /path/to/full_transcript.json
    #
    # Example (using a video ID folder created by scripts/youtube.py):
    #   python scripts/create_chapters.py 5eMytPBgmVs
    #
    # If only a bare folder name or video ID is provided, it is resolved
    # relative to the project root.
    if len(sys.argv) < 2:
        print(
            "Usage: python scripts/create_chapters.py <folder> | <path/to/full_transcript.json>",
            file=sys.stderr,
        )
        raise SystemExit(1)

    project_root = Path(__file__).resolve().parent.parent
    transcript_dir = resolve_transcript_dir(Path(sys.argv[1]), project_root)

    create_chapters(transcript_dir)


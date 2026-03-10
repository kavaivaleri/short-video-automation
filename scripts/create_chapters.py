from openai import OpenAI
from pydantic import BaseModel
from typing import List
from pathlib import Path
import json
import os

from dotenv import load_dotenv


load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


class Chapter(BaseModel):
    start: float
    title: str
    summary: str


class ChaptersResponse(BaseModel):
    chapters: List[Chapter]


def create_chapters() -> None:
    """
    Use the cleaned full transcript to create topic-based chapters.

    Input:
      outputs/transcripts/full_transcript_cleaned.json
      {
        "segments": [
          {"start": float, "end": float, "text": str},
          ...
        ]
      }

    Output:
      outputs/transcripts/chapters.json
      {
        "chapters": [
          {"start": float, "title": str, "summary": str},
          ...
        ]
      }
    """
    base_dir = Path(__file__).resolve().parent.parent
    cleaned_path = base_dir / "outputs" / "transcripts" / "full_transcript_cleaned.json"
    out_path = base_dir / "outputs" / "transcripts" / "chapters.json"

    print(f"Loading cleaned transcript from: {cleaned_path}")
    data = json.loads(cleaned_path.read_text(encoding="utf-8"))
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

Return valid JSON with this shape:
{
  "chapters": [
    {
      "start": number,
      "title": string,
      "summary": string
    }
  ]
}
"""

    print("Requesting chapters from OpenAI...")
    response = client.responses.parse(
        model="gpt-5.4",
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
    create_chapters()


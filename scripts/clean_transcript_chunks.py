from openai import OpenAI
from pydantic import BaseModel
from typing import List, Iterable
from pathlib import Path
import json
import os

from dotenv import load_dotenv


load_dotenv()  # this reads .env into the environment
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str


class CleanedSegmentText(BaseModel):
    cleaned_text: str


class CleanedChunk(BaseModel):
    cleaned_segments: List[CleanedSegmentText]


def chunk_segments_by_duration(
    segments: List[TranscriptSegment],
    chunk_duration_seconds: float = 15 * 60.0,
) -> Iterable[List[TranscriptSegment]]:
    """
    Chunk a list of segments so that the **sum of segment durations**
    in each chunk is at most `chunk_duration_seconds`, while preserving
    each segment's original start/end timestamps.
    """
    if not segments:
        return

    current_chunk: List[TranscriptSegment] = []
    current_duration = 0.0

    for seg in segments:
        seg_duration = seg.end - seg.start

        # If adding this segment would exceed the duration budget and
        # we already have something in the chunk, yield current and
        # start a new chunk.
        if current_chunk and (current_duration + seg_duration) > chunk_duration_seconds:
            yield current_chunk
            current_chunk = [seg]
            current_duration = seg_duration
        else:
            current_chunk.append(seg)
            current_duration += seg_duration

    if current_chunk:
        yield current_chunk


def clean_chunk_segments(originals: List[dict]) -> List[str]:
    """
    Clean all segments in a chunk with a single OpenAI call.

    `originals` is a list of {"start": float, "end": float, "text": str}.
    Returns a list of cleaned texts in the same order.
    """
    segment_texts = [seg.get("text", "") for seg in originals]

    response = client.responses.parse(
        model="gpt-5-mini-2025-08-07",
        input=[
            {
                "role": "system",
                "content": (
                """
                You are editing a spoken video transcript.

                Task:
                Clean each of the transcript segments you receive by removing filler words,
                false starts, and repeated fragments that do not change meaning.

                Rules:
                - Preserve meaning exactly.
                - Preserve technical terminology exactly.
                - Do not add new information.
                - Do not summarize or shorten aggressively.
                - Keep edits light and natural.
                - If a segment contains only filler, return an empty string for that segment.

                You will receive JSON like:
                {
                  "segments": [
                    {"index": 0, "text": "segment text 1"},
                    {"index": 1, "text": "segment text 2"},
                    ...
                  ]
                }

                Return JSON with this shape:
                {
                  "cleaned_segments": [
                    {"cleaned_text": "cleaned text for index 0"},
                    {"cleaned_text": "cleaned text for index 1"},
                    ...
                  ]
                }
                The number and order of cleaned_segments MUST match the input segments array.
                """
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "segments": [
                            {"index": i, "text": t} for i, t in enumerate(segment_texts)
                        ]
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        text_format=CleanedChunk,
    )

    return [s.cleaned_text for s in response.output_parsed.cleaned_segments]


if __name__ == "__main__":
    # Base paths
    base_dir = Path(__file__).resolve().parent.parent
    transcript_path = base_dir / "outputs" / "transcripts" / "full_transcript.json"
    output_dir = base_dir / "outputs" / "transcripts" / "segments_before_after"
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Step 1/2: creating chunk files with original segments...")
    # --- 1) CREATE CHUNK FILES WITH ORIGINAL SEGMENTS ONLY ---
    data = json.loads(transcript_path.read_text(encoding="utf-8"))
    segments = [TranscriptSegment(**s) for s in data.get("segments", [])]

    for chunk_idx, chunk in enumerate(
        chunk_segments_by_duration(
            segments,
            chunk_duration_seconds=15 * 60.0,
        ),
        start=1,
    ):
        total_duration = sum(seg.end - seg.start for seg in chunk)
        print(
            f"  - Chunk {chunk_idx:05d}: {len(chunk)} segments, "
            f"total_duration={total_duration:.1f}s"
        )

        original_segments = [
            {"start": seg.start, "end": seg.end, "text": seg.text} for seg in chunk
        ]

        out_path = output_dir / f"segment_{chunk_idx:05d}.json"
        out_path.write_text(
            json.dumps({"original": original_segments}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    print("Step 1/2 complete.")

    # --- 2) READ EACH CHUNK FILE, CLEAN, AND WRITE BACK ---
    print("Step 2/2: cleaning chunks with OpenAI...")
    for path in sorted(output_dir.glob("segment_*.json")):
        print(f"  - Cleaning file {path.name}...")
        chunk_data = json.loads(path.read_text(encoding="utf-8"))
        originals = chunk_data.get("original", [])

        cleaned_texts = clean_chunk_segments(originals)
        cleaned_segments = []
        for seg, cleaned_text in zip(originals, cleaned_texts):
            cleaned_segments.append(
                {
                    "start": seg.get("start"),
                    "end": seg.get("end"),
                    "text": cleaned_text,
                }
            )

        chunk_data["cleaned"] = cleaned_segments

        path.write_text(
            json.dumps(chunk_data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
from pathlib import Path
from typing import Optional

from openai import OpenAI

from config import TRANSCRIPTS_DIR, GPT_MODEL, OPENAI_API_KEY

def _check_openai_key() -> None:
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set in environment")


def clean_transcript_file(
    input_path: Optional[str] = None,
    output_path: Optional[str] = None,
    model: Optional[str] = None,
) -> str:
    """
    Send a full transcript JSON file to the model and save
    the model's response to disk *as-is* (no post-processing).

    Args:
        input_path: Path to input ``full_transcript.json``
                    (default: ``outputs/transcripts/full_transcript.json``)
        output_path: Path to save model output
                     (default: ``outputs/transcripts/full_transcript_cleaned.json``)
        model: Optional override for the GPT model name.

    Returns:
        Path to the file with the raw model output.
    """
    _check_openai_key()

    client = OpenAI(api_key=OPENAI_API_KEY)
    model_name = model or GPT_MODEL

    input_file = (
        Path(input_path)
        if input_path is not None
        else TRANSCRIPTS_DIR / "full_transcript.json"
    )
    if not input_file.exists():
        raise FileNotFoundError(f"Transcript JSON not found: {input_file}")

    output_file = (
        Path(output_path)
        if output_path is not None
        else TRANSCRIPTS_DIR / "full_transcript_cleaned.json"
    )

    with open(input_file, "r", encoding="utf-8") as f:
        transcript_json_str = f.read()

    prompt = f"""
You are a transcript editing assistant.

You will receive the *full* transcript JSON from a video.

Your job:
- Improve the text for readability and correctness
- Remove filler words, stutters, and obvious repetitions (e.g. "yeah, yeah", "uh", "you know")
- Fix grammar, punctuation, and casing
- Keep the meaning and timing of each segment intact
- Preserve the overall JSON structure (same keys, same fields),
  only adjust the text-related fields.

Important:
- Respond with *only* the JSON payload.
- Do not add any explanation, comments, or Markdown fences.

Here is the full transcript JSON:

{transcript_json_str}
"""

    response = client.chat.completions.create(
        model=model_name,
        messages=[
            {
                "role": "system",
                "content": "You are a careful transcript editor that only improves wording and correctness while preserving the JSON structure and timing information.",
            },
            {"role": "user", "content": prompt},
        ],
    )

    content = response.choices[0].message.content

    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Model output saved to: {output_file}")

    return str(output_file)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Clean a transcript JSON file using OpenAI GPT while preserving timings."
    )
    parser.add_argument(
        "--input",
        help="Path to input full_transcript.txt (default: outputs/transcripts/full_transcript.txt)",
    )
    parser.add_argument(
        "--output",
        help="Path to save cleaned transcript text (default: outputs/transcripts/full_transcript_cleaned.txt)",
    )

    args = parser.parse_args()

    try:
        clean_transcript_file(args.input, args.output)
    except Exception as e:
        print(f"ERROR: {e}")
        raise SystemExit(1)


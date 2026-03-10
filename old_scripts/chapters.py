import json
from openai import OpenAI
from config import GPT_MODEL, OPENAI_API_KEY


def detect_chapters(transcript_data: dict) -> list[dict]:
    """
    Use GPT to detect chapter boundaries from the transcript.
    
    Args:
        transcript_data: Dictionary with 'text' and 'segments' from Whisper
        
    Returns:
        List of chapters: [{"start": float, "end": float, "title": str}, ...]
        
    Raises:
        RuntimeError: If GPT API call fails or returns invalid JSON
    """
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set in environment")
    
    full_text = transcript_data.get("text", "")
    segments = transcript_data.get("segments", [])
    
    if not segments:
        raise ValueError("No segments found in transcript data")
    
    segment_summary = "\n".join([
        f"Segment {i}: {seg['start']:.1f}s - {seg['end']:.1f}s | {seg['text']}"
        for i, seg in enumerate(segments)
    ])
    
    prompt = f"""You are analyzing a video transcript with timestamps to identify natural chapter boundaries.

Given the following timestamped transcript segments, identify logical chapters based on topic changes, natural breaks, or narrative shifts.

Return ONLY a valid JSON array of chapters with this exact format:
[
  {{"start": 0.0, "end": 45.2, "title": "Introduction"}},
  {{"start": 45.2, "end": 120.5, "title": "Main Topic"}},
  ...
]

Requirements:
- start/end must be floats in seconds
- Chapters should not overlap
- Chapters should cover the entire video from first to last segment
- Each title should be concise (3-6 words)
- Aim for 3-8 chapters depending on video length and content

Transcript segments:
{segment_summary}

Full transcript text:
{full_text}

Return ONLY the JSON array, no other text."""

    client = OpenAI(api_key=OPENAI_API_KEY)
    
    print(f"Detecting chapters using {GPT_MODEL}...")
    
    try:
        response = client.chat.completions.create(
            model=GPT_MODEL,
            messages=[
                {"role": "system", "content": "You are a video editor assistant that identifies chapter boundaries in transcripts."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        content = response.choices[0].message.content.strip()
        
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        content = content.strip()
        
        chapters = json.loads(content)
        
        if not isinstance(chapters, list):
            raise ValueError("GPT response is not a list")
        
        for i, chapter in enumerate(chapters):
            if not all(k in chapter for k in ["start", "end", "title"]):
                raise ValueError(f"Chapter {i} missing required fields")
            if chapter["start"] >= chapter["end"]:
                raise ValueError(f"Chapter {i} has invalid time range")
        
        print(f"Detected {len(chapters)} chapters")
        for i, ch in enumerate(chapters, 1):
            print(f"  Chapter {i}: {ch['start']:.1f}s - {ch['end']:.1f}s | {ch['title']}")
        
        return chapters
        
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Failed to parse GPT response as JSON: {e}\nResponse: {content}")
    except Exception as e:
        raise RuntimeError(f"GPT chapter detection failed: {e}")

from pathlib import Path
from config import TRANSCRIPTS_DIR


def save_full_transcript(transcript_data: dict) -> str:
    """
    Save the full transcript text to a file.
    
    Args:
        transcript_data: Dictionary with 'text' from Whisper
        
    Returns:
        Path to the saved transcript file
    """
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    
    full_text = transcript_data.get("text", "")
    transcript_path = TRANSCRIPTS_DIR / "full_transcript.txt"
    
    with open(transcript_path, "w", encoding="utf-8") as f:
        f.write(full_text)
    
    print(f"Full transcript saved to: {transcript_path}")
    return str(transcript_path)


def save_chapter_transcripts(transcript_data: dict, chapters: list[dict]) -> list[str]:
    """
    Save transcript text for each chapter to separate files.
    
    Args:
        transcript_data: Dictionary with 'segments' from Whisper
        chapters: List of chapter dicts with 'start', 'end', 'title'
        
    Returns:
        List of paths to saved chapter transcript files
    """
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    
    segments = transcript_data.get("segments", [])
    chapter_paths = []
    
    for i, chapter in enumerate(chapters, 1):
        chapter_start = chapter["start"]
        chapter_end = chapter["end"]
        title_slug = chapter["title"].lower().replace(" ", "_").replace("/", "_")
        
        chapter_segments = [
            seg for seg in segments
            if seg["start"] >= chapter_start and seg["end"] <= chapter_end
        ]
        
        chapter_text = " ".join(seg["text"].strip() for seg in chapter_segments)
        
        filename = f"chapter_{i:02d}_{title_slug}.txt"
        chapter_path = TRANSCRIPTS_DIR / filename
        
        with open(chapter_path, "w", encoding="utf-8") as f:
            f.write(f"Title: {chapter['title']}\n")
            f.write(f"Time: {chapter_start:.1f}s - {chapter_end:.1f}s\n\n")
            f.write(chapter_text)
        
        chapter_paths.append(str(chapter_path))
        print(f"Chapter {i} transcript saved to: {chapter_path}")
    
    return chapter_paths

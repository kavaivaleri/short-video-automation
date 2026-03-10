from pathlib import Path


def format_timestamp_srt(seconds: float) -> str:
    """
    Convert seconds to SRT timestamp format (HH:MM:SS,mmm).
    
    Args:
        seconds: Time in seconds
        
    Returns:
        Formatted timestamp string
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def generate_srt(segments: list[dict], chapter_start: float, chapter_end: float, output_path: str) -> str:
    """
    Generate an SRT subtitle file for a chapter from transcript segments.
    
    Args:
        segments: List of segment dicts with 'start', 'end', 'text' from Whisper
        chapter_start: Start time of the chapter in seconds
        chapter_end: End time of the chapter in seconds
        output_path: Path to save the SRT file
        
    Returns:
        Path to the generated SRT file
    """
    chapter_segments = [
        seg for seg in segments
        if seg["start"] >= chapter_start and seg["end"] <= chapter_end
    ]
    
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, "w", encoding="utf-8") as f:
        for idx, seg in enumerate(chapter_segments, 1):
            start_shifted = seg["start"] - chapter_start
            end_shifted = seg["end"] - chapter_start
            
            start_ts = format_timestamp_srt(start_shifted)
            end_ts = format_timestamp_srt(end_shifted)
            text = seg["text"].strip()
            
            f.write(f"{idx}\n")
            f.write(f"{start_ts} --> {end_ts}\n")
            f.write(f"{text}\n\n")
    
    print(f"SRT file generated: {output_path}")
    return str(output_path)

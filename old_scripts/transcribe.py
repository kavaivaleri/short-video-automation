import json
from pathlib import Path
from openai import OpenAI
from config import TRANSCRIPTS_DIR, WHISPER_MODEL, OPENAI_API_KEY
from src.audio import split_audio_into_chunks, get_audio_duration

WHISPER_MAX_SIZE_MB = 25


def _transcribe_single_chunk(client: OpenAI, audio_path: Path) -> dict:
    """Transcribe a single audio file (must be under 25 MB)."""
    with open(audio_path, "rb") as audio_file:
        transcription = client.audio.transcriptions.create(
            model=WHISPER_MODEL,
            file=audio_file,
            response_format="verbose_json"
        )
    return transcription.model_dump()


def transcribe_audio(audio_path: str) -> dict:
    """
    Transcribe audio using OpenAI Whisper API with timestamps.
    
    If the audio file exceeds 25 MB, it is automatically split into chunks,
    each chunk is transcribed separately, and the results are merged.
    
    Args:
        audio_path: Path to the audio file
        
    Returns:
        Dictionary with 'text' and 'segments' (each segment has start/end timestamps)
        
    Raises:
        RuntimeError: If transcription fails
    """
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set in environment")
    
    audio_path = Path(audio_path)
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    
    file_size_mb = audio_path.stat().st_size / (1024 * 1024)
    print(f"Audio file size: {file_size_mb:.1f} MB")
    
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    client = OpenAI(api_key=OPENAI_API_KEY)
    
    chunk_paths = split_audio_into_chunks(str(audio_path))
    
    if len(chunk_paths) == 1:
        print(f"Transcribing audio with Whisper ({WHISPER_MODEL})...")
        transcript_data = _transcribe_single_chunk(client, audio_path)
    else:
        all_segments = []
        full_text_parts = []
        time_offset = 0.0
        
        for i, chunk_path in enumerate(chunk_paths, 1):
            chunk_path = Path(chunk_path)
            print(f"Transcribing chunk {i}/{len(chunk_paths)} ({chunk_path.name})...")
            
            chunk_data = _transcribe_single_chunk(client, chunk_path)
            segments = chunk_data.get("segments", [])
            text = chunk_data.get("text", "").strip()
            
            for seg in segments:
                seg_copy = dict(seg)
                seg_copy["start"] = seg["start"] + time_offset
                seg_copy["end"] = seg["end"] + time_offset
                all_segments.append(seg_copy)
            
            if text:
                full_text_parts.append(text)
            
            time_offset += get_audio_duration(str(chunk_path))
        
        transcript_data = {
            "text": " ".join(full_text_parts),
            "segments": all_segments,
            "language": chunk_data.get("language", "en"),
            "duration": time_offset,
        }
    
    transcript_json_path = TRANSCRIPTS_DIR / "full_transcript.json"
    with open(transcript_json_path, "w", encoding="utf-8") as f:
        json.dump(transcript_data, f, indent=2, ensure_ascii=False)
    
    print(f"Transcription saved to: {transcript_json_path}")
    print(f"Total segments: {len(transcript_data.get('segments', []))}")
    
    return transcript_data

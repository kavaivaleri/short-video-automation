import subprocess
import json
from pathlib import Path
from config import AUDIO_DIR

WHISPER_MAX_SIZE_MB = 25
CHUNK_SIZE_MB = 24  # Stay under limit with some margin


def get_audio_duration(audio_path: str) -> float:
    """
    Get audio duration in seconds using ffprobe.
    
    Args:
        audio_path: Path to the audio file
        
    Returns:
        Duration in seconds
    """
    audio_path = Path(audio_path)
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-show_entries", "format=duration",
        "-of", "json",
        str(audio_path)
    ]
    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True
        )
        data = json.loads(result.stdout)
        return float(data["format"]["duration"])
    except (subprocess.CalledProcessError, json.JSONDecodeError, KeyError) as e:
        raise RuntimeError(f"Failed to get audio duration: {e}")


def split_audio_into_chunks(audio_path: str, max_size_mb: float = CHUNK_SIZE_MB) -> list[str]:
    """
    Split audio into chunks under the size limit for Whisper API.
    
    Uses duration-based splitting (-segment_time) for compatibility with FFmpeg 8+.
    Chunk duration is calculated from file size so each chunk stays under max_size_mb.
    
    Args:
        audio_path: Path to the audio file
        max_size_mb: Maximum chunk size in MB (default 24 to stay under 25 MB limit)
        
    Returns:
        List of paths to chunk files (or single-element list if no split needed)
        
    Raises:
        RuntimeError: If FFmpeg split fails
    """
    audio_path = Path(audio_path)
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    
    file_size_mb = audio_path.stat().st_size / (1024 * 1024)
    
    if file_size_mb <= max_size_mb:
        return [str(audio_path)]
    
    duration = get_audio_duration(str(audio_path))
    segment_time_sec = int((max_size_mb / file_size_mb) * duration)
    segment_time_sec = max(10, segment_time_sec)
    
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    
    chunk_pattern = AUDIO_DIR / f"{audio_path.stem}_chunk_%03d{audio_path.suffix}"
    
    cmd = [
        "ffmpeg",
        "-i", str(audio_path),
        "-f", "segment",
        "-segment_time", str(segment_time_sec),
        "-c", "copy",
        "-reset_timestamps", "1",
        "-y",
        str(chunk_pattern)
    ]
    
    try:
        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True
        )
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"FFmpeg audio split failed: {e.stderr}")
    
    chunk_paths = sorted(chunk_pattern.parent.glob(chunk_pattern.name.replace("%03d", "*")))
    chunk_paths = [p for p in chunk_paths if p.exists()]
    
    if not chunk_paths:
        raise RuntimeError("FFmpeg split produced no output files")
    
    print(f"Split {file_size_mb:.1f} MB audio into {len(chunk_paths)} chunks")
    return [str(p) for p in chunk_paths]


def extract_audio(video_path: str) -> str:
    """
    Extract audio from a video file using FFmpeg.
    
    Args:
        video_path: Path to the input video file
        
    Returns:
        Path to the extracted audio file
        
    Raises:
        RuntimeError: If FFmpeg command fails
    """
    video_path = Path(video_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    
    audio_filename = f"{video_path.stem}.m4a"
    audio_path = AUDIO_DIR / audio_filename
    
    cmd = [
        "ffmpeg",
        "-i", str(video_path),
        "-vn",
        "-acodec", "copy",
        "-y",
        str(audio_path)
    ]
    
    try:
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True
        )
        print(f"Audio extracted successfully to: {audio_path}")
        return str(audio_path)
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"FFmpeg audio extraction failed: {e.stderr}")
    except FileNotFoundError:
        raise RuntimeError(
            "FFmpeg not found. Please install FFmpeg and ensure it's in your PATH."
        )

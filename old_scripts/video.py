import subprocess
from pathlib import Path
from config import CHAPTERS_DIR, CHAPTERS_WITH_CAPTIONS_DIR


def cut_video_chapters(video_path: str, chapters: list[dict]) -> list[str]:
    """
    Cut the video into separate chapter clips using FFmpeg.
    
    Args:
        video_path: Path to the source video file
        chapters: List of chapter dicts with 'start', 'end', 'title'
        
    Returns:
        List of paths to chapter video files
    """
    video_path = Path(video_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    
    CHAPTERS_DIR.mkdir(parents=True, exist_ok=True)
    
    chapter_paths = []
    
    for i, chapter in enumerate(chapters, 1):
        start = chapter["start"]
        end = chapter["end"]
        duration = end - start
        
        title_slug = chapter["title"].lower().replace(" ", "_").replace("/", "_")
        filename = f"chapter_{i:02d}_{title_slug}.mp4"
        output_path = CHAPTERS_DIR / filename
        
        cmd = [
            "ffmpeg",
            "-ss", str(start),
            "-i", str(video_path),
            "-t", str(duration),
            "-c", "copy",
            "-avoid_negative_ts", "make_zero",
            "-y",
            str(output_path)
        ]
        
        print(f"Cutting chapter {i}: {chapter['title']} ({start:.1f}s - {end:.1f}s)...")
        
        try:
            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True
            )
            chapter_paths.append(str(output_path))
            print(f"Chapter {i} saved to: {output_path}")
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"FFmpeg chapter cutting failed for chapter {i}: {e.stderr}")
    
    return chapter_paths


def burn_captions(chapter_video_path: str, srt_path: str, output_path: str) -> str:
    """
    Burn subtitles into a video using FFmpeg.
    
    Args:
        chapter_video_path: Path to the chapter video file
        srt_path: Path to the SRT subtitle file
        output_path: Path for the output video with burned captions
        
    Returns:
        Path to the output video file
    """
    chapter_video_path = Path(chapter_video_path)
    srt_path = Path(srt_path)
    output_path = Path(output_path)
    
    if not chapter_video_path.exists():
        raise FileNotFoundError(f"Chapter video not found: {chapter_video_path}")
    if not srt_path.exists():
        raise FileNotFoundError(f"SRT file not found: {srt_path}")
    
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    srt_filter = f"subtitles={srt_path}:force_style='FontSize=24,PrimaryColour=&Hffffff,OutlineColour=&H000000,Outline=2'"
    
    cmd = [
        "ffmpeg",
        "-i", str(chapter_video_path),
        "-vf", srt_filter,
        "-c:a", "copy",
        "-y",
        str(output_path)
    ]
    
    try:
        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True
        )
        print(f"Captions burned to: {output_path}")
        return str(output_path)
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"FFmpeg caption burning failed: {e.stderr}")


def burn_captions_batch(chapter_video_paths: list[str], srt_paths: list[str]) -> list[str]:
    """
    Burn captions for all chapter videos.
    
    Args:
        chapter_video_paths: List of paths to chapter video files
        srt_paths: List of paths to corresponding SRT files
        
    Returns:
        List of paths to output videos with burned captions
    """
    CHAPTERS_WITH_CAPTIONS_DIR.mkdir(parents=True, exist_ok=True)
    
    output_paths = []
    
    for i, (video_path, srt_path) in enumerate(zip(chapter_video_paths, srt_paths), 1):
        video_path = Path(video_path)
        filename = video_path.stem + "_captions.mp4"
        output_path = CHAPTERS_WITH_CAPTIONS_DIR / filename
        
        print(f"Burning captions for chapter {i}...")
        result_path = burn_captions(video_path, srt_path, str(output_path))
        output_paths.append(result_path)
    
    return output_paths

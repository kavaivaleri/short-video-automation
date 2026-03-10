#!/usr/bin/env python3
"""
Short Video Automation Pipeline

Automates the process of:
1. Extracting audio from video
2. Transcribing with OpenAI Whisper (timestamps)
3. Detecting chapters with GPT
4. Saving transcripts (full + per-chapter)
5. Generating social media posts
6. Cutting video into chapters
7. Generating SRT captions
8. Burning captions into chapter videos
"""

import argparse
import sys
import subprocess
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the project directory (where main.py lives)
load_dotenv(Path(__file__).parent / ".env")

import config
from src.audio import extract_audio
from src.transcribe import transcribe_audio
from src.chapters import detect_chapters
from src.transcripts import save_full_transcript, save_chapter_transcripts
from src.social import generate_social_posts
from src.video import cut_video_chapters, burn_captions_batch
from src.srt import generate_srt
from src.clean_transcript import clean_transcript_file
from youtube import extract_video_id, fetch_transcript_data


def check_ffmpeg():
    """Check if FFmpeg is installed and accessible."""
    try:
        subprocess.run(
            ["ffmpeg", "-version"],
            check=True,
            capture_output=True
        )
    except FileNotFoundError:
        print("ERROR: FFmpeg not found in PATH.")
        print("Please install FFmpeg: https://ffmpeg.org/download.html")
        sys.exit(1)
    except subprocess.CalledProcessError:
        print("ERROR: FFmpeg check failed.")
        sys.exit(1)


def check_openai_key():
    """Check if OpenAI API key is set."""
    if not config.OPENAI_API_KEY:
        print("ERROR: OPENAI_API_KEY not set in environment.")
        print("Create a .env file with your OpenAI API key (see .env.example)")
        sys.exit(1)


def run_full_pipeline(video_path: str):
    """Run the complete video automation pipeline."""
    print("=" * 60)
    print("SHORT VIDEO AUTOMATION PIPELINE")
    print("=" * 60)
    
    check_ffmpeg()
    check_openai_key()
    config.ensure_output_dirs()
    
    video_path = Path(video_path)
    if not video_path.exists():
        print(f"ERROR: Video file not found: {video_path}")
        sys.exit(1)
    
    print(f"\nInput video: {video_path}")
    print(f"Video size: {video_path.stat().st_size / (1024*1024):.1f} MB\n")
    
    print("\n[1/8] Extracting audio...")
    audio_path = extract_audio(str(video_path))
    
    print("\n[2/8] Transcribing audio with Whisper...")
    transcript_data = transcribe_audio(audio_path)
    
    print("\n[3/8] Detecting chapters with GPT...")
    chapters = detect_chapters(transcript_data)
    
    print("\n[4/8] Saving full transcript...")
    save_full_transcript(transcript_data)
    
    print("\n[5/8] Saving chapter transcripts...")
    chapter_transcript_paths = save_chapter_transcripts(transcript_data, chapters)
    
    print("\n[6/8] Generating social media posts...")
    social_post_paths = generate_social_posts(chapters, chapter_transcript_paths)
    
    print("\n[7/8] Cutting video into chapters...")
    chapter_video_paths = cut_video_chapters(str(video_path), chapters)
    
    print("\n[8/8] Generating SRT files and burning captions...")
    segments = transcript_data.get("segments", [])
    srt_paths = []
    
    for i, chapter in enumerate(chapters, 1):
        title_slug = chapter["title"].lower().replace(" ", "_").replace("/", "_")
        srt_filename = f"chapter_{i:02d}_{title_slug}.srt"
        srt_path = config.CAPTIONS_DIR / srt_filename
        
        generate_srt(
            segments,
            chapter["start"],
            chapter["end"],
            str(srt_path)
        )
        srt_paths.append(str(srt_path))
    
    print("\nBurning captions into chapter videos...")
    captioned_video_paths = burn_captions_batch(chapter_video_paths, srt_paths)
    
    print("\n" + "=" * 60)
    print("PIPELINE COMPLETE!")
    print("=" * 60)
    print(f"\nOutputs saved to: {config.OUTPUTS_DIR}")
    print(f"  - Full transcript: {config.TRANSCRIPTS_DIR / 'full_transcript.txt'}")
    print(f"  - Chapter transcripts: {len(chapter_transcript_paths)} files in {config.TRANSCRIPTS_DIR}")
    print(f"  - Social posts: {len(social_post_paths)} files in {config.SOCIAL_DIR}")
    print(f"  - Chapter videos: {len(chapter_video_paths)} files in {config.CHAPTERS_DIR}")
    print(f"  - Chapter videos with captions: {len(captioned_video_paths)} files in {config.CHAPTERS_WITH_CAPTIONS_DIR}")
    print(f"  - SRT files: {len(srt_paths)} files in {config.CAPTIONS_DIR}")


def run_full_pipeline_youtube(video_path: str, youtube_url_or_id: str):
    """Run the complete video automation pipeline using YouTube transcripts instead of Whisper."""
    print("=" * 60)
    print("SHORT VIDEO AUTOMATION PIPELINE (YouTube transcript)")
    print("=" * 60)

    check_ffmpeg()
    config.ensure_output_dirs()

    video_path = Path(video_path)
    if not video_path.exists():
        print(f"ERROR: Video file not found: {video_path}")
        sys.exit(1)

    print(f"\nInput video: {video_path}")
    print(f"Video size: {video_path.stat().st_size / (1024*1024):.1f} MB\n")

    print("\n[1/7] Fetching transcript from YouTube...")
    video_id = extract_video_id(youtube_url_or_id)
    transcript_data = fetch_transcript_data(video_id)

    # Save JSON transcript in the same format/path as the Whisper-based pipeline
    transcript_json_path = config.TRANSCRIPTS_DIR / "full_transcript.json"
    transcript_json_path.parent.mkdir(parents=True, exist_ok=True)
    import json

    with open(transcript_json_path, "w", encoding="utf-8") as f:
        json.dump(transcript_data, f, indent=2, ensure_ascii=False)

    print(f"Transcription (YouTube) saved to: {transcript_json_path}")
    print(f"Total segments: {len(transcript_data.get('segments', []))}")

    print("\n[2/7] Detecting chapters with GPT...")
    chapters = detect_chapters(transcript_data)

    print("\n[3/7] Saving full transcript...")
    save_full_transcript(transcript_data)

    print("\n[4/7] Saving chapter transcripts...")
    chapter_transcript_paths = save_chapter_transcripts(transcript_data, chapters)

    print("\n[5/7] Generating social media posts...")
    social_post_paths = generate_social_posts(chapters, chapter_transcript_paths)

    print("\n[6/7] Cutting video into chapters...")
    chapter_video_paths = cut_video_chapters(str(video_path), chapters)

    print("\n[7/7] Generating SRT files and burning captions...")
    segments = transcript_data.get("segments", [])
    srt_paths = []

    for i, chapter in enumerate(chapters, 1):
        title_slug = chapter["title"].lower().replace(" ", "_").replace("/", "_")
        srt_filename = f"chapter_{i:02d}_{title_slug}.srt"
        srt_path = config.CAPTIONS_DIR / srt_filename

        generate_srt(
            segments,
            chapter["start"],
            chapter["end"],
            str(srt_path),
        )
        srt_paths.append(str(srt_path))

    print("\nBurning captions into chapter videos...")
    captioned_video_paths = burn_captions_batch(chapter_video_paths, srt_paths)

    print("\n" + "=" * 60)
    print("PIPELINE COMPLETE!")
    print("=" * 60)
    print(f"\nOutputs saved to: {config.OUTPUTS_DIR}")
    print(f"  - Full transcript: {config.TRANSCRIPTS_DIR / 'full_transcript.txt'}")
    print(f"  - Chapter transcripts: {len(chapter_transcript_paths)} files in {config.TRANSCRIPTS_DIR}")
    print(f"  - Social posts: {len(social_post_paths)} files in {config.SOCIAL_DIR}")
    print(f"  - Chapter videos: {len(chapter_video_paths)} files in {config.CHAPTERS_DIR}")
    print(f"  - Chapter videos with captions: {len(captioned_video_paths)} files in {config.CHAPTERS_WITH_CAPTIONS_DIR}")
    print(f"  - SRT files: {len(srt_paths)} files in {config.CAPTIONS_DIR}")


def run_extract_audio(args):
    """Run only audio extraction step."""
    check_ffmpeg()
    config.ensure_output_dirs()
    audio_path = extract_audio(args.video)
    print(f"\nAudio extracted to: {audio_path}")


def run_transcribe(args):
    """Run only transcription step."""
    check_openai_key()
    config.ensure_output_dirs()
    transcript_data = transcribe_audio(args.audio)
    print(f"\nTranscription complete. Segments: {len(transcript_data.get('segments', []))}")


def run_chapters(args):
    """Run only chapter detection step."""
    import json

    check_openai_key()

    transcript_path = Path(args.transcript)
    if not transcript_path.exists():
        print(f"ERROR: Transcript JSON not found: {transcript_path}")
        sys.exit(1)

    with open(transcript_path, "r", encoding="utf-8") as f:
        transcript_data = json.load(f)

    chapters = detect_chapters(transcript_data)

    output_path = Path(args.output) if args.output else config.TRANSCRIPTS_DIR / "chapters.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(chapters, f, indent=2, ensure_ascii=False)

    print(f"\nChapters saved to: {output_path}")


def run_youtube_transcript(args):
    """Fetch transcript from YouTube and save full_transcript.json and .txt."""
    import json

    config.ensure_output_dirs()

    video_id = extract_video_id(args.youtube)
    print(f"Fetching transcript from YouTube for video ID: {video_id}")
    transcript_data = fetch_transcript_data(video_id)

    transcript_json_path = config.TRANSCRIPTS_DIR / "full_transcript.json"
    transcript_txt_path = config.TRANSCRIPTS_DIR / "full_transcript.txt"
    transcript_json_path.parent.mkdir(parents=True, exist_ok=True)

    with open(transcript_json_path, "w", encoding="utf-8") as f:
        json.dump(transcript_data, f, indent=2, ensure_ascii=False)

    with open(transcript_txt_path, "w", encoding="utf-8") as f:
        f.write(transcript_data.get("text", ""))

    print(f"\nYouTube transcript JSON saved to: {transcript_json_path}")
    print(f"YouTube transcript text saved to: {transcript_txt_path}")


def run_save_transcripts(args):
    """Save full + per-chapter transcripts from existing transcript and chapters JSON."""
    import json

    config.ensure_output_dirs()

    transcript_path = Path(args.transcript)
    chapters_path = Path(args.chapters)

    if not transcript_path.exists():
        print(f"ERROR: Transcript JSON not found: {transcript_path}")
        sys.exit(1)
    if not chapters_path.exists():
        print(f"ERROR: Chapters JSON not found: {chapters_path}")
        sys.exit(1)

    with open(transcript_path, "r", encoding="utf-8") as f:
        transcript_data = json.load(f)
    with open(chapters_path, "r", encoding="utf-8") as f:
        chapters = json.load(f)

    print("\nSaving full transcript...")
    save_full_transcript(transcript_data)

    print("\nSaving chapter transcripts...")
    save_chapter_transcripts(transcript_data, chapters)


def run_social(args):
    """Generate social posts from existing chapters and chapter transcripts."""
    import json
    from glob import glob

    check_openai_key()
    config.ensure_output_dirs()

    chapters_path = Path(args.chapters)
    if not chapters_path.exists():
        print(f"ERROR: Chapters JSON not found: {chapters_path}")
        sys.exit(1)

    with open(chapters_path, "r", encoding="utf-8") as f:
        chapters = json.load(f)

    # Infer chapter transcript files from outputs/transcripts
    pattern = str(config.TRANSCRIPTS_DIR / "chapter_*.txt")
    chapter_transcript_paths = sorted(glob(pattern))
    if not chapter_transcript_paths:
        print(f"ERROR: No chapter transcripts found matching {pattern}")
        sys.exit(1)

    print(f"Found {len(chapter_transcript_paths)} chapter transcript files")
    generate_social_posts(chapters, chapter_transcript_paths)


def run_cut_chapters(args):
    """Cut video into chapter clips using an existing chapters JSON file."""
    import json

    check_ffmpeg()
    config.ensure_output_dirs()

    chapters_path = Path(args.chapters)
    if not chapters_path.exists():
        print(f"ERROR: Chapters JSON not found: {chapters_path}")
        sys.exit(1)

    with open(chapters_path, "r", encoding="utf-8") as f:
        chapters = json.load(f)

    cut_video_chapters(args.video, chapters)


def run_captions(args):
    """Generate SRT files and burn captions using existing transcript and chapters JSON."""
    import json

    check_ffmpeg()
    config.ensure_output_dirs()

    transcript_path = Path(args.transcript)
    chapters_path = Path(args.chapters)

    if not transcript_path.exists():
        print(f"ERROR: Transcript JSON not found: {transcript_path}")
        sys.exit(1)
    if not chapters_path.exists():
        print(f"ERROR: Chapters JSON not found: {chapters_path}")
        sys.exit(1)

    with open(transcript_path, "r", encoding="utf-8") as f:
        transcript_data = json.load(f)
    with open(chapters_path, "r", encoding="utf-8") as f:
        chapters = json.load(f)

    segments = transcript_data.get("segments", [])
    srt_paths: list[str] = []

    for i, chapter in enumerate(chapters, 1):
        title_slug = chapter["title"].lower().replace(" ", "_").replace("/", "_")
        srt_filename = f"chapter_{i:02d}_{title_slug}.srt"
        srt_path = config.CAPTIONS_DIR / srt_filename

        generate_srt(
            segments,
            chapter["start"],
            chapter["end"],
            str(srt_path),
        )
        srt_paths.append(str(srt_path))

    # Infer chapter video files from outputs/chapters
    chapter_video_paths = sorted(str(p) for p in config.CHAPTERS_DIR.glob("chapter_*.mp4"))
    if not chapter_video_paths:
        print(f"ERROR: No chapter videos found in {config.CHAPTERS_DIR}")
        sys.exit(1)

    print("\nBurning captions into chapter videos...")
    burn_captions_batch(chapter_video_paths, srt_paths)


def main():
    parser = argparse.ArgumentParser(
        description="Automate short video processing: transcription, chapters, captions, and social posts"
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    run_parser = subparsers.add_parser("run", help="Run the full pipeline (Whisper transcription)")
    run_parser.add_argument("--video", required=True, help="Path to input video file")

    yt_run_parser = subparsers.add_parser(
        "run-youtube",
        help="Run the full pipeline using YouTube transcripts instead of Whisper",
    )
    yt_run_parser.add_argument(
        "--video",
        required=True,
        help="Path to input video file (downloaded from YouTube or matching the YouTube source)",
    )
    yt_run_parser.add_argument(
        "--youtube",
        required=True,
        help="YouTube video URL or ID to fetch the transcript from",
    )
    
    extract_parser = subparsers.add_parser("extract-audio", help="Extract audio only")
    extract_parser.add_argument("--video", required=True, help="Path to input video file")
    
    transcribe_parser = subparsers.add_parser("transcribe", help="Transcribe audio only")
    transcribe_parser.add_argument("--audio", required=True, help="Path to audio file")
    
    chapters_parser = subparsers.add_parser("chapters", help="Detect chapters only")
    chapters_parser.add_argument(
        "--transcript",
        required=True,
        help="Path to full_transcript.json",
    )
    chapters_parser.add_argument(
        "--output",
        help="Path to save chapters JSON (default: outputs/transcripts/chapters.json)",
    )

    yt_transcript_parser = subparsers.add_parser(
        "youtube-transcript",
        help="Fetch transcript from YouTube and save full_transcript.json and .txt",
    )
    yt_transcript_parser.add_argument(
        "--youtube",
        required=True,
        help="YouTube video URL or ID to fetch the transcript from",
    )

    save_transcripts_parser = subparsers.add_parser(
        "save-transcripts",
        help="Save full + per-chapter transcripts from existing transcript and chapters JSON",
    )
    save_transcripts_parser.add_argument(
        "--transcript",
        default=str(config.TRANSCRIPTS_DIR / "full_transcript.json"),
        help="Path to full_transcript.json (default: outputs/transcripts/full_transcript.json)",
    )
    save_transcripts_parser.add_argument(
        "--chapters",
        default=str(config.TRANSCRIPTS_DIR / "chapters.json"),
        help="Path to chapters.json (default: outputs/transcripts/chapters.json)",
    )

    social_parser = subparsers.add_parser(
        "social",
        help="Generate social posts from existing chapters and chapter transcripts",
    )
    social_parser.add_argument(
        "--chapters",
        default=str(config.TRANSCRIPTS_DIR / "chapters.json"),
        help="Path to chapters.json (default: outputs/transcripts/chapters.json)",
    )

    cut_parser = subparsers.add_parser(
        "cut-chapters",
        help="Cut video into chapter clips using an existing chapters JSON file",
    )
    cut_parser.add_argument(
        "--video",
        required=True,
        help="Path to input video file",
    )
    cut_parser.add_argument(
        "--chapters",
        default=str(config.TRANSCRIPTS_DIR / "chapters.json"),
        help="Path to chapters.json (default: outputs/transcripts/chapters.json)",
    )

    captions_parser = subparsers.add_parser(
        "captions",
        help="Generate SRT files and burn captions using existing transcript and chapters JSON",
    )
    captions_parser.add_argument(
        "--transcript",
        default=str(config.TRANSCRIPTS_DIR / "full_transcript.json"),
        help="Path to full_transcript.json (default: outputs/transcripts/full_transcript.json)",
    )
    captions_parser.add_argument(
        "--chapters",
        default=str(config.TRANSCRIPTS_DIR / "chapters.json"),
        help="Path to chapters.json (default: outputs/transcripts/chapters.json)",
    )

    clean_parser = subparsers.add_parser(
        "clean-transcript",
        help="Improve transcript text with GPT while preserving timings",
    )
    clean_parser.add_argument(
        "--input",
        help="Path to input full_transcript.json (default: outputs/transcripts/full_transcript.json)",
    )
    clean_parser.add_argument(
        "--output",
        help="Path to save cleaned transcript JSON (default: outputs/transcripts/full_transcript_cleaned.json)",
    )
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    try:
        if args.command == "run":
            run_full_pipeline(args.video)
        elif args.command == "run-youtube":
            run_full_pipeline_youtube(args.video, args.youtube)
        elif args.command == "extract-audio":
            run_extract_audio(args)
        elif args.command == "transcribe":
            run_transcribe(args)
        elif args.command == "chapters":
            run_chapters(args)
        elif args.command == "youtube-transcript":
            run_youtube_transcript(args)
        elif args.command == "save-transcripts":
            run_save_transcripts(args)
        elif args.command == "social":
            run_social(args)
        elif args.command == "cut-chapters":
            run_cut_chapters(args)
        elif args.command == "captions":
            run_captions(args)
        elif args.command == "clean-transcript":
            clean_transcript_file(args.input, args.output)
    except Exception as e:
        print(f"\nERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

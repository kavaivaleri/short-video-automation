import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
OUTPUTS_DIR = BASE_DIR / "outputs"
AUDIO_DIR = OUTPUTS_DIR / "audio"
TRANSCRIPTS_DIR = OUTPUTS_DIR / "transcripts"
CHAPTERS_DIR = OUTPUTS_DIR / "chapters"
CHAPTERS_WITH_CAPTIONS_DIR = OUTPUTS_DIR / "chapters_with_captions"
CAPTIONS_DIR = OUTPUTS_DIR / "captions"
SOCIAL_DIR = OUTPUTS_DIR / "social"

WHISPER_MODEL = "whisper-1"
# Use a GPT model with a larger context window for processing full transcripts
GPT_MODEL = "gpt-5-nano-2025-08-07"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

def ensure_output_dirs():
    """Create all output directories if they don't exist."""
    for directory in [
        AUDIO_DIR,
        TRANSCRIPTS_DIR,
        CHAPTERS_DIR,
        CHAPTERS_WITH_CAPTIONS_DIR,
        CAPTIONS_DIR,
        SOCIAL_DIR,
    ]:
        directory.mkdir(parents=True, exist_ok=True)

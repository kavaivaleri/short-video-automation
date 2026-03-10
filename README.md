## Short Video Automation – YouTube Transcript Pipeline

Automates turning a long YouTube video into cleaned transcripts, chaptered text, chapter clips, and SRT captions using the YouTube transcript as the main source.

### High‑Level Pipeline

1. **Download the YouTube transcript** into `outputs/transcripts/full_transcript.json` (and `full_transcript.txt`).
2. **Chunk the full transcript** into duration‑bounded JSON chunks.
3. **Send each chunk through the OpenAI API** to lightly clean the text (remove filler words, repetitions, false starts) while keeping timestamps.
4. **Merge all cleaned chunks** into `outputs/transcripts/full_transcript_cleaned.json`.
5. **Use the cleaned full transcript with OpenAI** to create topic‑based chapters in `outputs/transcripts/chapters.json`.
6. **Use `chapters.json` + the cleaned transcript** to create per‑chapter transcript JSON files.
7. **Use `chapters.json` + the original video** to cut the big video into chapter clips.
8. **Generate a full‑video SRT file** from the cleaned transcript in `outputs/captions/full_transcript_cleaned.srt` (uploadable to YouTube as captions).

---

## Prerequisites

- **Python 3.10+**
- **FFmpeg** installed and available on `PATH` (for video cutting).
- **OpenAI API key** in a `.env` file at the project root (for cleaning + chapter creation).
- (Optional) **Oxylabs / proxy credentials** in `.env` if you want to fetch YouTube transcripts via a proxy.

---

## Installation

1. **Go to the project directory:**

   ```bash
   cd short-video-automation
   ```

2. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**

   ```bash
   cp .env.example .env
   ```

   - Set at least:
     - `OPENAI_API_KEY`
     - (optional) `OXYLABS_USER`, `OXYLABS_PASSWORD`, `OXYLABS_ENDPOINT`

---

## Script‑Level Overview (`scripts/` directory)

### `scripts/youtube.py`

- **Purpose**: Fetch YouTube transcripts as timestamped subtitles and/or as a JSON‑like structure that mimics Whisper output.
- **Input**:
  - CLI: `python scripts/youtube.py <video-url-or-id>`
  - Library (used by `main.py`): YouTube URL or 11‑character video ID.
- **Output**:
  - CLI: human‑readable timestamped subtitles printed to stdout.
  - Library:
    - `{"text": "<full transcript>", "segments": [{"start": float, "end": float, "text": str}, ...]}`.
- **Important elements**:
  - `extract_video_id()` – extracts the video ID from full URLs or returns the ID as‑is.
  - `fetch_transcript_data(video_id)` – main entry point used by the pipeline; returns the normalized JSON structure.
  - Optional proxy support via Oxylabs credentials from `.env`.

### `scripts/download_youtube_video.py`

- **Purpose**: Download the original YouTube video file so you can later cut it into chapter clips.
- **Input**:
  - CLI: `python scripts/download_youtube_video.py <video-url-or-id>`
- **Output**:
  - Video file saved into `inputs/videos/`.
- **Notes**:
  - Uses `pytube.YouTube` to download the highest‑resolution stream.
  - Reuses `extract_video_id()` logic to normalize the YouTube URL/ID.

### `scripts/clean_transcript_chunks.py`

- **Purpose**: Take the raw transcript, split it into reasonably long chunks, and clean each chunk’s text with a single OpenAI call per chunk.
- **Input**:
  - `outputs/transcripts/full_transcript.json` with:
    - `segments`: list of `{ "start": float, "end": float, "text": str }`.
- **Output**:
  - Chunk files in `outputs/transcripts/segments_before_after/`:
    - `segment_00001.json`, `segment_00002.json`, ...
    - Each file has:
      - `"original"`: the original list of segments for that chunk.
      - `"cleaned"`: the same segments with `text` cleaned by OpenAI.
- **What it does**:
  - `chunk_segments_by_duration()` groups segments so total duration per chunk is at most ~15 minutes (default).
  - For each chunk:
    - Writes `"original"` segments to `segment_XXXXX.json`.
    - Sends all segment texts to the OpenAI API in one request:
      - Removes filler words, false starts, repeated fragments.
      - Preserves meaning and technical terms.
      - Returns empty strings for segments that are only filler.
    - Writes `"cleaned"` segments back into the same JSON file, preserving `start`/`end` timestamps.

### `scripts/merge_cleaned_chunks.py`

- **Purpose**: Merge all per‑chunk cleaned segments into a single cleaned transcript.
- **Input**:
  - `outputs/transcripts/segments_before_after/segment_*.json` (output of `clean_transcript_chunks.py`).
- **Output**:
  - `outputs/transcripts/full_transcript_cleaned.json`:
    - `{ "segments": [ { "start": float, "end": float, "text": str }, ... ] }`
- **What it does**:
  - Iterates through sorted `segment_*.json` files.
  - Reads the `"cleaned"` list from each file and skips completely empty texts.
  - Appends all cleaned segments into a single list and writes it to `full_transcript_cleaned.json`.

### `scripts/create_chapters.py`

- **Purpose**: Use the cleaned full transcript to create topic‑based chapters with titles and summaries.
- **Input**:
  - `outputs/transcripts/full_transcript_cleaned.json` with `"segments"`.
- **Output**:
  - `outputs/transcripts/chapters.json`:
    - `{ "chapters": [ { "start": float, "title": str, "summary": str }, ... ] }`
- **What it does**:
  - Loads all cleaned segments and sends them to the OpenAI API.
  - The model:
    - Finds coherent chapter boundaries based on topic shifts.
    - Selects chapter `start` values that align with real segment boundaries.
    - Generates concise viewer‑friendly titles and short summaries.
  - Pydantic models (`Chapter`, `ChaptersResponse`) ensure the response has the exact structure the rest of the pipeline expects.

### `scripts/split_cleaned_into_chapters.py`

- **Purpose**: Turn `chapters.json` + the cleaned transcript into one JSON file per chapter.
- **Inputs**:
  - `outputs/transcripts/full_transcript_cleaned.json`
  - `outputs/transcripts/chapters.json`
- **Outputs**:
  - Per‑chapter JSON files in `outputs/transcripts/chapters/`:
    - `chapter_0001.json`, `chapter_0002.json`, ...
    - Each file has:
      - `"chapter"`: `{ "index", "start", "end", "title", "summary", "text" }`.
      - `"segments"`: the list of segments that fall inside that chapter’s time window.
- **What it does**:
  - Sorts chapters by `start`.
  - Computes each chapter’s time window as `[chapter_start, next_chapter_start)` (last chapter runs until the end of the final segment).
  - Collects segments whose `start` falls inside the window.
  - Concatenates all segment texts into a `chapter["text"]` field.

### `scripts/cut_video_by_chapters.py`

- **Purpose**: Cut a long video into separate chapter clips based on `chapters.json`.
- **Inputs**:
  - `video_path`: path to the big video file (e.g. in `inputs/videos/`).
  - `chapters_path`: `outputs/transcripts/chapters.json`.
- **Outputs**:
  - One `.mp4` per chapter in `outputs/video_chapters/` (or a chosen directory):
    - `chapter_0001.mp4`, `chapter_0002.mp4`, ...
- **What it does**:
  - Validates that the video file and `chapters.json` exist.
  - Sorts chapters by `start`.
  - For each chapter:
    - Uses `ffmpeg` with:
      - `-ss <start>` and `-to <next_chapter_start>` (or until EOF for the last chapter).
      - `-c copy` to avoid re‑encoding (fast cutting at keyframe boundaries).

### `scripts/generate_srt_from_cleaned.py`

- **Purpose**: Generate a full‑video SRT file from the cleaned transcript JSON that can be [uploaded to YouTube as subtitles](https://support.google.com/youtube/answer/2734698).
- **Inputs** (defaults if not overridden):
  - `outputs/transcripts/full_transcript_cleaned.json`:
    - `{ "segments": [ { "start": float, "end": float, "text": str }, ... ] }`
- **Outputs** (defaults if not overridden):
  - `outputs/captions/full_transcript_cleaned.srt`.
- **What it does**:
  - Converts each segment’s `start` and `end` into SRT timestamps (`HH:MM:SS,mmm`).
  - Writes blocks of:
    - Index number.
    - `start --> end`.
    - Cleaned `text`.
  - Creates `outputs/captions/` if it does not yet exist.
- **Use case**:
  - Upload `full_transcript_cleaned.srt` directly to YouTube as subtitles for the full video.

---

## End‑to‑End YouTube Transcript Pipeline (Suggested Commands)

Assuming you already installed dependencies and configured `.env`:

1. **(Optional) Download the video file from YouTube** – so you can cut local chapter clips later:

   ```bash
   python scripts/download_youtube_video.py "https://www.youtube.com/watch?v=VIDEO_ID"
   # saves video into inputs/videos/
   ```

2. **Fetch and save the YouTube transcript using `main.py`:**

   ```bash
   python3 main.py youtube-transcript --youtube "https://www.youtube.com/watch?v=VIDEO_ID"
   # writes:
   #   outputs/transcripts/full_transcript.json
   #   outputs/transcripts/full_transcript.txt
   ```

3. **Create chunk files and clean them with OpenAI:**

   ```bash
   python3 scripts/clean_transcript_chunks.py
   # writes:
   #   outputs/transcripts/segments_before_after/segment_*.json
   # with both "original" and "cleaned" segments
   ```

4. **Merge cleaned chunks into a single cleaned transcript:**

   ```bash
   python3 scripts/merge_cleaned_chunks.py
   # writes:
   #   outputs/transcripts/full_transcript_cleaned.json
   ```

5. **Create chapters from the cleaned transcript:**

   ```bash
   python3 scripts/create_chapters.py
   # writes:
   #   outputs/transcripts/chapters.json
   ```

6. **Split the cleaned transcript into per‑chapter JSON files (optional but helpful):**

   ```bash
   python3 scripts/split_cleaned_into_chapters.py
   # writes:
   #   outputs/transcripts/chapters/chapter_0001.json, ...
   ```

7. **Cut the big video into chapter clips (requires a local video file):**

   ```bash
   python3 scripts/cut_video_by_chapters.py
   # or import and call:
   #   cut_video_by_chapters(video_path, chapters_json_path, output_dir)
   ```

8. **Generate a full‑video SRT file from the cleaned transcript:**

   ```bash
   python3 scripts/generate_srt_from_cleaned.py
   # writes:
   #   outputs/captions/full_transcript_cleaned.srt
   ```

You can now:

- Upload `full_transcript_cleaned.srt` to YouTube as captions for the full video.
- Use chapter clips from `outputs/video_chapters/` for short‑form content on other platforms.

---

## Old Descriptions (Whisper‑Based Pipeline)

The project originally also supported a Whisper‑based audio transcription flow with social media post generation and burned‑in captions via `main.py`. That older description is preserved here for reference:

```text
Short Video Automation Pipeline

Automate the creation of short-form video content with AI-powered transcription, chapter detection, caption generation, and social media post creation.

Features:
- Audio extraction from video files using FFmpeg
- AI transcription with OpenAI Whisper API (timestamped segments)
- Smart chapter detection using GPT to identify topic boundaries
- Automatic transcript organization (full + per-chapter files)
- Social media post generation (Twitter/X and Instagram) for each chapter
- Video splitting into chapter clips
- Caption generation (SRT files) with burned-in subtitles

Workflow (Whisper-based):
Video → Extract Audio → Transcribe (Whisper) → Detect Chapters (GPT)
                                                       ↓
        Full Transcript ← Chapter Transcripts ← Social Posts
                               ↓
                   Cut Video into Chapters → Generate SRTs → Burn Captions

See `main.py` and earlier versions of this README for details on the older Whisper-based commands (`run`, `run-youtube`, `extract-audio`, `transcribe`, `social`, etc.).
```

# Short Video Automation Pipeline

Automate the creation of short-form video content with AI-powered transcription, chapter detection, caption generation, and social media post creation.

## Features

- **Audio extraction** from video files using FFmpeg
- **AI transcription** with OpenAI Whisper API (timestamped segments)
- **Smart chapter detection** using GPT to identify topic boundaries
- **Automatic transcript organization** (full + per-chapter files)
- **Social media post generation** (Twitter/X and Instagram) for each chapter
- **Video splitting** into chapter clips
- **Caption generation** (SRT files) with burned-in subtitles

## Workflow (Whisper-based)

```
Video → Extract Audio → Transcribe (Whisper) → Detect Chapters (GPT)
                                                        ↓
        Full Transcript ← Chapter Transcripts ← Social Posts
                                ↓
                    Cut Video into Chapters → Generate SRTs → Burn Captions
```

## Prerequisites

1. **python3 3.10+**
2. **FFmpeg** installed and in your PATH
   - macOS: `brew install ffmpeg`
   - Ubuntu: `sudo apt install ffmpeg`
   - Windows: Download from [ffmpeg.org](https://ffmpeg.org/download.html)
3. **OpenAI API key** with access to Whisper and Chat APIs

## Installation

1. Clone or navigate to this directory:
   ```bash
   cd short-video-automation
   ```

2. Install python3 dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Set up your OpenAI API key:
   ```bash
   cp .env.example .env
   # Edit .env and add your OpenAI API key
   ```

4. Verify FFmpeg is installed:
   ```bash
   ffmpeg -version
   ```

## Steps

1. Extract podcast transcript from YouTube

```bash
python3 main.py youtube-transcript --youtube "VIDEO_ID"
```

where VIDEO_ID is the ID of the YouTube video, e.g. https://www.youtube.com/watch?v=VIDEO_ID

Example:
```bash
python3 main.py youtube-transcript --youtube "YDUgFeHQzJU"
```



## Usage

### Run Full Pipeline (Whisper transcription)

Process a video end-to-end:

```bash
python3 main.py run --video path/to/your/video.mp4
```

This will:
1. Extract audio
2. Transcribe with timestamps
3. Detect chapters
4. Save all transcripts
5. Generate social posts
6. Cut video into chapters
7. Create SRT caption files
8. Burn captions into chapter videos

### Run Full Pipeline (YouTube transcript, no audio extraction)

If your video is on YouTube and you want to reuse the platform transcript (instead of paying for Whisper and extracting audio), you can run:

```bash
python3 main.py run-youtube \
  --video path/to/your/local_video.mp4 \
  --youtube "https://www.youtube.com/watch?v=VIDEO_ID"
```

This will:
1. Fetch the transcript directly from YouTube
2. Detect chapters
3. Save all transcripts
4. Generate social posts
5. Cut video into chapters
6. Create SRT caption files
7. Burn captions into chapter videos

### Run Individual Steps

Extract audio only:
```bash
python3 main.py extract-audio --video path/to/video.mp4
```

Transcribe audio only:
```bash
python3 main.py transcribe --audio outputs/audio/video_name.m4a
```

Detect chapters only:
```bash
python3 main.py chapters --transcript outputs/transcripts/full_transcript.json

Fetch transcript from YouTube only (no audio extraction, no Whisper):

```bash
python3 main.py youtube-transcript --youtube "https://www.youtube.com/watch?v=VIDEO_ID"
```

Save full + per-chapter transcripts from existing JSON files:

```bash
python3 main.py save-transcripts \
  --transcript outputs/transcripts/full_transcript.json \
  --chapters outputs/transcripts/chapters.json
```

Generate social posts only:

```bash
python3 main.py social --chapters outputs/transcripts/chapters.json
```

Cut video into chapter clips only:

```bash
python3 main.py cut-chapters \
  --video path/to/your/video.mp4 \
  --chapters outputs/transcripts/chapters.json
```

Generate SRTs and burn captions only:

```bash
python3 main.py captions \
  --transcript outputs/transcripts/full_transcript.json \
  --chapters outputs/transcripts/chapters.json
```

Clean/improve transcript text (grammar, repetitions) while keeping timings:

```bash
python3 main.py clean-transcript \
  --input outputs/transcripts/full_transcript.json \
  --output outputs/transcripts/full_transcript_cleaned.json
```

## Output Structure

All outputs are saved in the `outputs/` directory:

```
outputs/
├── audio/
│   └── video_name.m4a              # Extracted audio
├── transcripts/
│   ├── full_transcript.json        # Raw Whisper API response
│   ├── full_transcript.txt         # Full transcript text
│   └── chapter_01_intro.txt        # Per-chapter transcripts
├── social/
│   └── chapter_01_intro_posts.txt  # Social media post text
├── chapters/
│   └── chapter_01_intro.mp4        # Chapter video clips
├── captions/
│   └── chapter_01_intro.srt        # SRT subtitle files
└── chapters_with_captions/
    └── chapter_01_intro_captions.mp4  # Final videos with burned captions
```

## Configuration

Edit `config.py` to customize:
- Output directory paths
- OpenAI model names (`whisper-1`, `gpt-4.1-mini`)
- Default settings

## Technical Details

### Audio Extraction
Uses FFmpeg with `-vn -acodec copy` to extract audio without re-encoding for speed.

### Transcription
OpenAI Whisper API with `response_format="verbose_json"` provides segment-level timestamps with start/end times in seconds.

### Chapter Detection
GPT analyzes the full transcript with timestamps to identify natural chapter boundaries based on topic changes and narrative shifts.

### Caption Burning
FFmpeg's `subtitles` filter burns SRT captions directly into the video with customizable styling.

## Limitations

- **Audio file size**: Whisper API has a 25 MB limit. Files larger than 24 MB are automatically split into chunks, transcribed separately, and merged with correct timestamps.
- **Video accuracy**: Chapter cuts use `-c copy` for speed but may have slight timing inaccuracies at non-keyframes.
- **Caption styling**: Currently uses default SRT styling. ASS format support for custom fonts/colors is planned.

## Troubleshooting

**"FFmpeg not found"**
- Install FFmpeg and ensure it's in your system PATH

**"OPENAI_API_KEY not set"**
- Create a `.env` file with your API key (see `.env.example`)

**"Audio file exceeds 25 MB limit"**
- The pipeline automatically splits large audio into ~24 MB chunks and merges transcripts. If you still see this error, the chunking may have failed—check that FFmpeg is installed.

## Example

```bash
# Full pipeline
python3 main.py run --video demo.mp4

# Outputs:
# - outputs/transcripts/full_transcript.txt
# - outputs/transcripts/chapter_01_introduction.txt
# - outputs/transcripts/chapter_02_main_topic.txt
# - outputs/social/chapter_01_introduction_posts.txt
# - outputs/chapters_with_captions/chapter_01_introduction_captions.mp4
```

## License

MIT

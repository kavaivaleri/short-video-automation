from pathlib import Path
from openai import OpenAI
from config import GPT_MODEL, OPENAI_API_KEY, SOCIAL_DIR


def generate_social_posts(chapters: list[dict], chapter_transcript_paths: list[str]) -> list[str]:
    """
    Generate social media post text for each chapter.
    
    Args:
        chapters: List of chapter dicts with 'title'
        chapter_transcript_paths: List of paths to chapter transcript files
        
    Returns:
        List of paths to saved social post files
    """
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set in environment")
    
    SOCIAL_DIR.mkdir(parents=True, exist_ok=True)
    
    client = OpenAI(api_key=OPENAI_API_KEY)
    social_post_paths = []
    
    for i, (chapter, transcript_path) in enumerate(zip(chapters, chapter_transcript_paths), 1):
        with open(transcript_path, "r", encoding="utf-8") as f:
            transcript_content = f.read()
        
        prompt = f"""Based on the following video chapter transcript, create engaging social media posts.

Chapter: {chapter['title']}
Transcript:
{transcript_content}

Create:
1. A Twitter/X post (max 280 characters, engaging hook)
2. An Instagram caption (2-3 sentences, include relevant hashtags)

Format your response as:
TWITTER:
[your twitter post]

INSTAGRAM:
[your instagram caption]
"""

        print(f"Generating social posts for chapter {i}...")
        
        try:
            response = client.chat.completions.create(
                model=GPT_MODEL,
                messages=[
                    {"role": "system", "content": "You are a social media content creator specializing in short-form video content."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7
            )
            
            social_content = response.choices[0].message.content
            
            title_slug = chapter["title"].lower().replace(" ", "_").replace("/", "_")
            filename = f"chapter_{i:02d}_{title_slug}_posts.txt"
            social_path = SOCIAL_DIR / filename
            
            with open(social_path, "w", encoding="utf-8") as f:
                f.write(f"Chapter {i}: {chapter['title']}\n")
                f.write(f"Time: {chapter['start']:.1f}s - {chapter['end']:.1f}s\n\n")
                f.write(social_content)
            
            social_post_paths.append(str(social_path))
            print(f"Social posts saved to: {social_path}")
            
        except Exception as e:
            print(f"Warning: Failed to generate social posts for chapter {i}: {e}")
            continue
    
    return social_post_paths

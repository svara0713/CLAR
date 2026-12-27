import os
import json
import feedparser
import time
from datetime import datetime
from google import genai

# Initialize Gemini client (reads GEMINI_API_KEY from environment)
client = genai.Client()

FEEDS = [
    "https://techcrunch.com/category/artificial-intelligence/feed/",
    "https://openai.com/news/rss.xml",
    "https://www.technologyreview.com/topic/artificial-intelligence/feed/"
]

def extract_image(entry):
    # 1. Check media:content
    media_content = getattr(entry, "media_content", None)
    if media_content and isinstance(media_content, list):
        for m in media_content:
            if m.get("url"):
                return m["url"]

    # 2. Check media:thumbnail
    media_thumb = getattr(entry, "media_thumbnail", None)
    if media_thumb and isinstance(media_thumb, list):
        for t in media_thumb:
            if t.get("url"):
                return t["url"]

    # 3. Check enclosures
    enclosures = getattr(entry, "enclosures", None)
    if enclosures and isinstance(enclosures, list):
        for e in enclosures:
            if e.get("href") and "image" in e.get("type", "image"):
                return e["href"]

    return ""

def get_raw_articles(limit_per_feed=3):
    articles = []
    for url in FEEDS:
        feed = feedparser.parse(url)
        for entry in feed.entries[:limit_per_feed]:
            articles.append({
                "title": entry.title,
                "link": entry.link,
                "image": extract_image(entry),
                "raw_summary": getattr(entry, "summary", "")[:300]
            })
    return articles[:6]

def summarize_with_gemini(articles):
    prompt = f"""
You are curating a daily, zero-noise AI briefing for a minimalist learning-and-earning app.
For each article below, return a strict JSON array where each object has:
- "title": crisp, clickbait-free title (max 10 words)
- "category": one word (e.g., "Model", "Tool", "Research", "Industry")
- "summary": 2 clean, direct sentences explaining what happened and why it matters
- "earn": an object with 4 distinct, practical monetization angles:
  - "freelance": 1 concrete paid service a student/dev could offer around this
  - "content": 1 high-engagement Reel/post idea around this
  - "product": 1 small digital template, tool, or guide to build/sell
  - "skill": 1 specific technical skill worth learning from this
- "link": exact original URL from input
- "image": exact image URL from input (or "" if empty)

Articles:
{json.dumps(articles)}

Return ONLY valid JSON. No markdown fences, no extra text.
"""
    models_to_try = ["gemini-2.5-flash-lite", "gemini-2.5-flash"]
    response = None
    last_error = None

    for model_name in models_to_try:
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt
                )
                break
            except Exception as e:
                last_error = e
                time.sleep(2 * (attempt + 1))
        if response is not None:
            break

    if response is None:
        raise last_error    
    text = response.text.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(text)

if __name__ == "__main__":
    raw = get_raw_articles()
    curated = summarize_with_gemini(raw)
    output = {
        "date": datetime.now().strftime("%B %d, %Y"),
        "updates": curated
    }
    path = "updates.json"
    history = []

    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            try:
                existing = json.load(f)
                history = existing if isinstance(existing, list) else [existing]
            except json.JSONDecodeError:
                history = []

    # Replace today's entry if it already exists, otherwise add to the top
    history = [entry for entry in history if entry.get("date") != output["date"]]
    history.insert(0, output)
    history = history[:30]

    with open(path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(curated)} AI updates for {output['date']}")

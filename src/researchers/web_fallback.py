"""AI-powered fallback for TikTok and Instagram research.

When Apify hits its monthly limit, this module uses Claude to generate
research-informed content signals based on its knowledge of trending
content, viral formats, and creator strategies on TikTok and Instagram.

This produces synthetic research data that the scoring and idea generation
modules can consume in the same format as real API data.
"""

import sys
import os
import json
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import anthropic
from config import ANTHROPIC_API_KEY, SEARCH_QUERIES, SEED_CREATORS

FALLBACK_SYSTEM_PROMPT = """You are a social media research analyst. Your job is to identify viral content trends on TikTok and Instagram.

Based on your knowledge of what performs well on these platforms (up to your knowledge cutoff), generate realistic research data about high-performing content in specific niches.

For each piece of content, provide:
- A realistic title/caption that would appear on the platform
- The creator or account name (real creators you know, or realistic names for smaller accounts)
- Estimated view count based on what you know about viral performance in this niche
- Whether it's from a small creator (under 50K followers) punching above their weight
- What made it perform well (the hook, angle, or topic)

Be specific and grounded in real trends you know about. Don't make up generic content — reference actual formats, angles, and topics that have proven to work on these platforms."""

FALLBACK_USER_PROMPT = """Generate {count} pieces of high-performing {platform} content data for these search topics:
{queries}

Also include content from or inspired by these creators: {creators}

Focus on content from the last 6 months that performed significantly above average.
Prioritize: opinion/perspective content, contrarian takes, AI/business/psychology topics.

Return ONLY valid JSON in this exact format:
{{
  "videos": [
    {{
      "title": "the video title or caption",
      "channel": "creator name",
      "views": 500000,
      "followers": 25000,
      "is_small_creator": true,
      "what_worked": "brief note on why this performed well"
    }}
  ]
}}

Return ONLY the JSON. No explanation."""


def run_tiktok_web_fallback():
    """Fallback TikTok research using Claude's knowledge."""
    return _run_ai_fallback("TikTok")


def run_instagram_web_fallback():
    """Fallback Instagram research using Claude's knowledge."""
    return _run_ai_fallback("Instagram Reels")


def _run_ai_fallback(platform):
    """Use Claude to generate research-informed content signals."""
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    queries_text = "\n".join(f"- {q}" for q in SEARCH_QUERIES[:10])
    creators_text = ", ".join(SEED_CREATORS)

    print(f"[{platform} AI Fallback] Generating research signals via Claude...")

    try:
        # Claude Sonnet 5.5 since 2026-10-14. Thinking is always on and counts toward
        # max_tokens, so the budget is larger than the 4000 used with Sonnet 4.6.
        response = client.messages.create(
            model="claude-sonnet-5-5",
            max_tokens=16000,
            extra_body={"output_config": {"effort": "low"}},
            system=FALLBACK_SYSTEM_PROMPT,
            messages=[{
                "role": "user",
                "content": FALLBACK_USER_PROMPT.format(
                    count=40,
                    platform=platform,
                    queries=queries_text,
                    creators=creators_text,
                )
            }],
        )

        # Thinking blocks come first on this model; only the text blocks hold the answer.
        response_text = "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        )

        # Parse JSON
        if "```json" in response_text:
            response_text = response_text.split("```json")[1].split("```")[0]
        elif "```" in response_text:
            response_text = response_text.split("```")[1].split("```")[0]

        data = json.loads(response_text)
        raw_videos = data.get("videos", [])

    except Exception as e:
        print(f"  ✗ AI fallback failed: {e}")
        return []

    # Convert to standard video format
    platform_name = "tiktok" if "tiktok" in platform.lower() else "instagram"
    videos = []
    for item in raw_videos:
        views = item.get("views", 0)
        followers = item.get("followers", 0)
        is_small = item.get("is_small_creator", False)
        punch_ratio = views / max(followers, 1) if is_small else 0

        videos.append({
            "platform": platform_name,
            "video_id": str(hash(item.get("title", "")) & 0xFFFFFFFF),
            "title": item.get("title", "")[:300],
            "description": item.get("what_worked", "")[:500],
            "channel": item.get("channel", "Unknown"),
            "channel_id": "",
            "published_at": "",
            "views": views,
            "likes": 0,
            "comments": 0,
            "shares": 0,
            "followers": followers,
            "engagement_rate": 0,
            "punch_ratio": punch_ratio,
            "is_small_creator": is_small,
            "url": "",
            "search_query": "",
            "source_type": "ai_fallback",
            "is_outlier": views > 1_000_000 or (is_small and punch_ratio >= 5),
            "outlier_ratio": punch_ratio if is_small else None,
        })

    print(f"[{platform} AI Fallback] Generated {len(videos)} research signals")
    outliers = sum(1 for v in videos if v["is_outlier"])
    small = sum(1 for v in videos if v["is_small_creator"])
    print(f"  Outliers: {outliers} | Small creators: {small}")

    return videos


if __name__ == "__main__":
    print("Testing TikTok AI fallback...")
    tiktok = run_tiktok_web_fallback()
    print(f"\nTotal TikTok results: {len(tiktok)}")
    if tiktok:
        for v in tiktok[:3]:
            print(f"  - {v['title'][:70]}")
            print(f"    Views: {v['views']:,} | Creator: {v['channel']}")

    print("\n\nTesting Instagram AI fallback...")
    ig = run_instagram_web_fallback()
    print(f"\nTotal Instagram results: {len(ig)}")
    if ig:
        for v in ig[:3]:
            print(f"  - {v['title'][:70]}")
            print(f"    Views: {v['views']:,} | Creator: {v['channel']}")

"""Scoring and filtering engine.

Scores all collected content and selects the top candidates for idea generation.
Priority logic:
- Outlier performance = strong signal
- Strong opinion/perspective angle = strong signal
- Generic "how to" or listicle with no unique angle = deprioritize
- Topics only for the original creator's brand = skip
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


# Signals that content is generic / low-value
# (2026-10-14: "top 10/5/7" removed - ranked lists are one of Murad's formats now)
GENERIC_SIGNALS = [
    "5 ways", "7 ways", "10 ways",
    "how to start", "beginner guide", "step by step tutorial",
    "morning routine", "daily routine", "day in the life",
]

# Signals that content is about buyer psychology / persuasion (Murad's niche since 2026-10-14)
PERSUASION_SIGNALS = [
    "psychology", "persuasion", "persuade", "bias", "trick", "manipulat",
    "your brain", "why you buy", "why we buy", "price", "pricing", "store",
    "brands", "advert", " ad ", "marketing", "scarcity", "social proof",
    "reciprocity", "anchoring", "cialdini", "kahneman", "influence",
    "behavioral", "behavioural", "experiment", "study",
]

# Signals that content is opinion/perspective-driven (higher value)
OPINION_SIGNALS = [
    "why", "wrong about", "nobody talks about", "the truth about",
    "unpopular opinion", "hot take", "controversial", "most people",
    "what i learned", "changed my mind", "the real reason",
    "lie", "myth", "overhyped", "underrated", "misunderstand",
    "won't tell you", "don't realize", "secretly", "actually",
]


def calculate_score(video):
    """Calculate a composite score for a single video/post."""
    score = 0.0

    # 1. Outlier performance (strongest signal)
    if video.get("is_outlier"):
        outlier_ratio = video.get("outlier_ratio", 1.0) or 1.0
        score += min(outlier_ratio * 15, 60)  # Cap at 60 points

    # 2. Raw view performance (normalized by platform)
    views = video.get("views", 0)
    if video["platform"] == "youtube":
        if views > 1_000_000:
            score += 25
        elif views > 500_000:
            score += 20
        elif views > 100_000:
            score += 15
        elif views > 50_000:
            score += 10
    elif video["platform"] == "tiktok":
        if views > 5_000_000:
            score += 25
        elif views > 1_000_000:
            score += 20
        elif views > 500_000:
            score += 15
        elif views > 100_000:
            score += 10
    elif video["platform"] == "instagram":
        if views > 2_000_000:
            score += 25
        elif views > 500_000:
            score += 20
        elif views > 100_000:
            score += 15
        elif views > 50_000:
            score += 10

    # 3. Engagement quality
    engagement_rate = video.get("engagement_rate", 0)
    if engagement_rate > 0.10:
        score += 15
    elif engagement_rate > 0.06:
        score += 10
    elif engagement_rate > 0.03:
        score += 5

    # 4. Small creator punch-above-weight bonus
    if video.get("source_type") == "small_creator":
        punch = video.get("punch_ratio", 0)
        if punch >= 10:
            score += 20
        elif punch >= 5:
            score += 15
        elif punch >= 3:
            score += 10

    # 5. Opinion/perspective signal (check title/description)
    text = (video.get("title", "") + " " + video.get("description", "")).lower()
    opinion_matches = sum(1 for signal in OPINION_SIGNALS if signal in text)
    score += min(opinion_matches * 5, 20)

    # 5b. Persuasion / buyer-psychology topic signal
    persuasion_matches = sum(1 for signal in PERSUASION_SIGNALS if signal in text)
    score += min(persuasion_matches * 5, 15)

    # 6. Generic content penalty
    generic_matches = sum(1 for signal in GENERIC_SIGNALS if signal in text)
    score -= generic_matches * 10

    # 7. Seed creator bonus (proven niche relevance)
    if video.get("source_type") == "seed_creator":
        score += 5

    return max(score, 0)


def deduplicate(videos):
    """Remove duplicate content (same video across searches, similar titles)."""
    seen_ids = set()
    seen_titles = set()
    unique = []

    for video in videos:
        vid_key = f"{video['platform']}_{video.get('video_id', '')}"
        title_key = video.get("title", "").lower().strip()[:60]

        if vid_key in seen_ids or (title_key and title_key in seen_titles):
            continue

        seen_ids.add(vid_key)
        if title_key:
            seen_titles.add(title_key)
        unique.append(video)

    return unique


def filter_and_rank(all_videos, top_n=80):
    """Score, deduplicate, and rank all collected videos.

    Returns top_n candidates (more than 50 to give Claude room to curate).
    """
    # Deduplicate first
    videos = deduplicate(all_videos)
    print(f"[Scoring] After deduplication: {len(videos)} unique videos")

    # Score each video
    for video in videos:
        video["score"] = calculate_score(video)

    # Sort by score descending
    videos.sort(key=lambda v: v["score"], reverse=True)

    # Take top candidates
    top_videos = videos[:top_n]

    # Stats
    outliers = [v for v in top_videos if v.get("is_outlier")]
    platforms = {}
    for v in top_videos:
        platforms[v["platform"]] = platforms.get(v["platform"], 0) + 1

    print(f"[Scoring] Top {len(top_videos)} selected")
    print(f"  Outliers: {len(outliers)}")
    print(f"  By platform: {platforms}")
    print(f"  Score range: {top_videos[-1]['score']:.1f} - {top_videos[0]['score']:.1f}")

    return top_videos


if __name__ == "__main__":
    # Test with sample data
    sample = [
        {
            "platform": "youtube",
            "video_id": "test1",
            "title": "Why Most People Are Wrong About AI",
            "description": "The truth about where AI is heading",
            "channel": "Test",
            "views": 500000,
            "likes": 25000,
            "comments": 1500,
            "is_outlier": True,
            "outlier_ratio": 3.5,
            "source_type": "seed_creator",
            "engagement_rate": 0.05,
        }
    ]
    results = filter_and_rank(sample, top_n=1)
    print(f"Score: {results[0]['score']}")

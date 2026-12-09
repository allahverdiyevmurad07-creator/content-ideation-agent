"""Instagram researcher module.

Since 2026-10-15: scrapes a fixed list of creators (config.IG_CREATORS) by direct profile link with
Apify's Instagram scraper, in ONE actor run, plus Murad's own account. No hashtag search.

For each creator it computes the median views of their recent reels and marks outliers by how far
each reel beats that creator's own median: the strongest "this angle works" signal. A second Apify
account (APIFY_API_TOKEN_2) is used if the first one hits its monthly limit; if both fail, the
Claude-based web fallback runs instead so the pipeline still has Instagram signals.
"""

import sys
import os
import statistics
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from apify_client import ApifyClient
import datetime
from config import (
    APIFY_API_TOKEN, APIFY_API_TOKEN_2, IG_CREATORS, IG_OWN_ACCOUNT, IG_POSTS_PER_CREATOR,
    IG_DISCOVERY_POOL, IG_DISCOVERY_PER_RUN,
)

OUTLIER_RATIO = 3.0   # a reel is an outlier at >= 3x its creator's median views


def is_apify_limit_error(e):
    """Check if an error is an Apify monthly usage limit."""
    return "usage" in str(e).lower() and "limit" in str(e).lower()


def scrape_profiles(token, handles, per_profile):
    """One Apify run over all profiles. Returns raw items."""
    client = ApifyClient(token)
    run_input = {
        "directUrls": [f"https://www.instagram.com/{h}/" for h in handles],
        "resultsType": "posts",
        "resultsLimit": per_profile,
        "addParentData": False,
    }
    run = client.actor("apify/instagram-scraper").call(run_input=run_input)
    return list(client.dataset(run["defaultDatasetId"]).iterate_items())


def to_video(item, own_handle):
    """Convert a scraped item to the pipeline's video dict (videos/reels only)."""
    if item.get("type") not in ("Video", "Reel", "video", "reel"):
        return None
    views = item.get("videoPlayCount", 0) or item.get("videoViewCount", 0) or 0
    likes = item.get("likesCount", 0) or 0
    comments = item.get("commentsCount", 0) or 0
    owner = item.get("ownerUsername", "") or ""
    caption = item.get("caption", "") or ""
    return {
        "platform": "instagram",
        "video_id": item.get("id", ""),
        "title": caption[:300],
        "description": caption[:1200],
        "channel": owner,
        "channel_id": item.get("ownerId", ""),
        "published_at": item.get("timestamp", ""),
        "views": views,
        "likes": likes,
        "comments": comments,
        "engagement_rate": (likes + comments) / max(views, 1),
        "duration": item.get("videoDuration"),
        "is_pinned": bool(item.get("isPinned")),
        "url": item.get("url", f"https://www.instagram.com/p/{item.get('shortCode', '')}"),
        "video_url": item.get("videoUrl", ""),
        "search_query": owner,
        "source_type": "own_account" if owner == own_handle else (
            "discovery" if owner in IG_DISCOVERY_POOL else "seed_creator"),
        "is_outlier": False,
        "outlier_ratio": None,
    }


def mark_outliers(videos):
    """Per creator: median views, outlier ratio vs that median."""
    by_owner = {}
    for v in videos:
        by_owner.setdefault(v["channel"], []).append(v)
    summary = {}
    for owner, vids in by_owner.items():
        views = [v["views"] for v in vids if v["views"] > 0]
        median = statistics.median(views) if views else 0
        for v in vids:
            v["creator_median"] = median
            if median > 0:
                v["outlier_ratio"] = round(v["views"] / median, 2)
                v["is_outlier"] = v["outlier_ratio"] >= OUTLIER_RATIO and v["source_type"] != "own_account"
        summary[owner] = {
            "reels": len(vids),
            "median_views": int(median),
            "outliers": sum(1 for v in vids if v["is_outlier"]),
        }
    return summary


def discovery_slice(today=None):
    """This run's share of the discovery pool: rotates every 14 days, covering the whole pool over a few runs."""
    pool = [h for h in IG_DISCOVERY_POOL if h not in IG_CREATORS]
    if not pool or IG_DISCOVERY_PER_RUN <= 0:
        return []
    today = today or datetime.date.today()
    slices = max(1, -(-len(pool) // IG_DISCOVERY_PER_RUN))
    i = (today.toordinal() // 14) % slices
    return pool[i * IG_DISCOVERY_PER_RUN:(i + 1) * IG_DISCOVERY_PER_RUN]


def run_instagram_research():
    """Main entry point for Instagram research. Falls back to web search if both Apify accounts fail."""
    from researchers.web_fallback import run_instagram_web_fallback

    discovery = discovery_slice()
    handles = list(dict.fromkeys(IG_CREATORS + discovery + [IG_OWN_ACCOUNT]))
    if discovery:
        print(f"[Instagram] Discovery accounts this run: {', '.join(discovery)}")
    tokens = [t for t in (APIFY_API_TOKEN, APIFY_API_TOKEN_2) if t]

    print(f"[Instagram] Scraping {len(handles)} profiles x {IG_POSTS_PER_CREATOR} posts by direct link...")
    items = None
    for n, token in enumerate(tokens, 1):
        try:
            items = scrape_profiles(token, handles, IG_POSTS_PER_CREATOR)
            print(f"  ✓ Apify account {n}: {len(items)} items")
            break
        except Exception as e:
            if is_apify_limit_error(e):
                print(f"  ✗ Apify account {n} hit its monthly limit" + (" — trying the next account" if n < len(tokens) else ""))
            else:
                print(f"  ✗ Apify account {n} error: {e}")

    if items is None:
        print("[Instagram] No Apify account worked. Using web search fallback...")
        return run_instagram_web_fallback()

    # Keep only reels owned by the profiles we asked for (collab posts from other accounts, e.g. a brand
    # that co-posted with a creator, come back too and are noise for per-creator medians)
    wanted = set(handles)
    videos = [v for v in (to_video(i, IG_OWN_ACCOUNT) for i in items) if v and v["channel"] in wanted]
    summary = mark_outliers(videos)
    missing = [h for h in handles if h not in summary]
    for owner, s in sorted(summary.items(), key=lambda x: -x[1]["median_views"]):
        print(f"  {owner}: {s['reels']} reels, median {s['median_views']:,} views, {s['outliers']} outliers")
    if missing:
        print(f"  ! No reels returned for: {', '.join(missing)}")
    print(f"[Instagram] Total: {len(videos)} reels, {sum(1 for v in videos if v['is_outlier'])} outliers")
    return videos


if __name__ == "__main__":
    results = run_instagram_research()
    print(f"\nCollected {len(results)} reels")

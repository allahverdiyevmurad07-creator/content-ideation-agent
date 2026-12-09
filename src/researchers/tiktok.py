"""TikTok researcher module.

Uses Apify TikTok scraper to find high-performing content from seed creators
and broad niche searches.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from apify_client import ApifyClient
from config import APIFY_API_TOKEN, SEED_CREATORS, SEARCH_QUERIES


def get_apify_client():
    return ApifyClient(APIFY_API_TOKEN)


def search_tiktok_hashtags(client, query, max_results=20):
    """Search TikTok for videos matching a query/hashtag."""
    # Using the TikTok Scraper actor on Apify
    run_input = {
        "searchQueries": [query],
        "resultsPerPage": max_results,
        "shouldDownloadVideos": False,
        "shouldDownloadCovers": False,
    }

    try:
        run = client.actor("clockworks/free-tiktok-scraper").call(run_input=run_input)
        items = list(client.dataset(run["defaultDatasetId"]).iterate_items())
    except Exception as e:
        print(f"  [TikTok] Apify actor error: {e}")
        return []

    videos = []
    for item in items:
        author_stats = item.get("authorMeta", {})
        followers = author_stats.get("fans", 0) or 0
        views = item.get("playCount", 0) or 0
        likes = item.get("diggCount", 0) or 0
        comments = item.get("commentCount", 0) or 0
        shares = item.get("shareCount", 0) or 0

        # Calculate engagement and outlier signals
        engagement_rate = (likes + comments + shares) / max(views, 1)
        is_small_creator = followers < 50000
        punch_ratio = views / max(followers, 1) if is_small_creator else 0

        videos.append({
            "platform": "tiktok",
            "video_id": item.get("id", ""),
            "title": item.get("text", "")[:300],
            "description": item.get("text", "")[:500],
            "channel": author_stats.get("nickName", item.get("authorMeta", {}).get("name", "Unknown")),
            "channel_id": author_stats.get("id", ""),
            "published_at": item.get("createTimeISO", ""),
            "views": views,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "followers": followers,
            "engagement_rate": engagement_rate,
            "punch_ratio": punch_ratio,
            "is_small_creator": is_small_creator,
            "url": item.get("webVideoUrl", f"https://tiktok.com/@{author_stats.get('name', '')}/video/{item.get('id', '')}"),
            "search_query": query,
            "source_type": "small_creator" if is_small_creator and punch_ratio >= 5 else "niche_search",
            "is_outlier": engagement_rate > 0.08 or (is_small_creator and punch_ratio >= 5),
            "outlier_ratio": punch_ratio if is_small_creator else engagement_rate * 100,
            "hashtags": [tag.get("name", "") for tag in item.get("hashtags", [])],
        })

    return videos


def search_tiktok_creator(client, creator_name, max_results=15):
    """Search for a specific creator's content on TikTok."""
    run_input = {
        "searchQueries": [creator_name],
        "resultsPerPage": max_results,
        "shouldDownloadVideos": False,
        "shouldDownloadCovers": False,
    }

    try:
        run = client.actor("clockworks/free-tiktok-scraper").call(run_input=run_input)
        items = list(client.dataset(run["defaultDatasetId"]).iterate_items())
    except Exception as e:
        print(f"  [TikTok] Creator search error for {creator_name}: {e}")
        return []

    videos = []
    for item in items:
        author_stats = item.get("authorMeta", {})
        views = item.get("playCount", 0) or 0
        likes = item.get("diggCount", 0) or 0
        comments = item.get("commentCount", 0) or 0
        shares = item.get("shareCount", 0) or 0

        videos.append({
            "platform": "tiktok",
            "video_id": item.get("id", ""),
            "title": item.get("text", "")[:300],
            "description": item.get("text", "")[:500],
            "channel": author_stats.get("nickName", "Unknown"),
            "channel_id": author_stats.get("id", ""),
            "published_at": item.get("createTimeISO", ""),
            "views": views,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "followers": author_stats.get("fans", 0) or 0,
            "url": item.get("webVideoUrl", ""),
            "search_query": creator_name,
            "source_type": "seed_creator",
            "is_outlier": False,
            "outlier_ratio": None,
        })

    # Calculate outliers based on creator's own average
    if len(videos) >= 3:
        avg_views = sum(v["views"] for v in videos) / len(videos)
        for v in videos:
            if avg_views > 0:
                v["outlier_ratio"] = v["views"] / avg_views
                v["is_outlier"] = v["outlier_ratio"] >= 2.0

    return videos


def is_apify_limit_error(e):
    """Check if an error is an Apify monthly usage limit."""
    return "usage" in str(e).lower() and "limit" in str(e).lower()


def run_tiktok_research():
    """Main entry point for TikTok research. Falls back to web search if Apify fails."""
    from researchers.web_fallback import run_tiktok_web_fallback

    client = get_apify_client()
    all_videos = []
    apify_failed = False

    print("[TikTok] Researching seed creators...")
    for creator in SEED_CREATORS:
        if apify_failed:
            break
        try:
            videos = search_tiktok_creator(client, creator, max_results=10)
            all_videos.extend(videos)
            print(f"  ✓ {creator}: {len(videos)} videos found")
        except Exception as e:
            if is_apify_limit_error(e):
                print(f"  ✗ Apify monthly limit hit — switching to web fallback")
                apify_failed = True
            else:
                print(f"  ✗ {creator}: {e}")

    if not apify_failed:
        print("[TikTok] Broad niche search...")
        tiktok_queries = SEARCH_QUERIES[:8]
        for query in tiktok_queries:
            if apify_failed:
                break
            try:
                videos = search_tiktok_hashtags(client, query, max_results=10)
                all_videos.extend(videos)
                print(f"  ✓ '{query}': {len(videos)} results")
            except Exception as e:
                if is_apify_limit_error(e):
                    print(f"  ✗ Apify monthly limit hit — switching to web fallback")
                    apify_failed = True
                else:
                    print(f"  ✗ '{query}': {e}")

    if apify_failed:
        print("[TikTok] Using web search fallback...")
        fallback_videos = run_tiktok_web_fallback()
        all_videos.extend(fallback_videos)

    print(f"[TikTok] Total: {len(all_videos)} videos collected")
    return all_videos


if __name__ == "__main__":
    results = run_tiktok_research()
    print(f"\nCollected {len(results)} videos total")
    outliers = [v for v in results if v.get("is_outlier")]
    print(f"Outliers identified: {len(outliers)}")

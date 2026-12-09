"""YouTube researcher module.

Uses YouTube Data API v3 to find high-performing content from seed creators
and broad niche searches.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from datetime import datetime, timedelta
from googleapiclient.discovery import build
from config import YOUTUBE_API_KEY, SEED_CREATORS, SEARCH_QUERIES


def get_youtube_service():
    return build("youtube", "v3", developerKey=YOUTUBE_API_KEY)


def search_creator_channel(youtube, creator_name, max_results=10):
    """Find a creator's channel and their recent videos."""
    # Search for the channel
    channel_response = youtube.search().list(
        part="snippet",
        q=creator_name,
        type="channel",
        maxResults=1,
    ).execute()

    if not channel_response.get("items"):
        return []

    channel_id = channel_response["items"][0]["snippet"]["channelId"]
    channel_title = channel_response["items"][0]["snippet"]["title"]

    # Get recent videos from the channel (last 90 days for better average calculation)
    published_after = (datetime.utcnow() - timedelta(days=90)).isoformat() + "Z"

    videos_response = youtube.search().list(
        part="snippet",
        channelId=channel_id,
        type="video",
        order="date",
        publishedAfter=published_after,
        maxResults=max_results,
    ).execute()

    if not videos_response.get("items"):
        return []

    video_ids = [item["id"]["videoId"] for item in videos_response["items"]]

    # Get video statistics
    stats_response = youtube.videos().list(
        part="statistics,snippet,contentDetails",
        id=",".join(video_ids),
    ).execute()

    videos = []
    for item in stats_response.get("items", []):
        stats = item.get("statistics", {})
        videos.append({
            "platform": "youtube",
            "video_id": item["id"],
            "title": item["snippet"]["title"],
            "description": item["snippet"].get("description", "")[:500],
            "channel": channel_title,
            "channel_id": channel_id,
            "published_at": item["snippet"]["publishedAt"],
            "views": int(stats.get("viewCount", 0)),
            "likes": int(stats.get("likeCount", 0)),
            "comments": int(stats.get("commentCount", 0)),
            "url": f"https://youtube.com/watch?v={item['id']}",
            "source_type": "seed_creator",
        })

    return videos


def find_outliers(videos):
    """Identify videos that significantly outperform the channel average."""
    if len(videos) < 3:
        return videos

    avg_views = sum(v["views"] for v in videos) / len(videos)

    for video in videos:
        if avg_views > 0:
            video["outlier_ratio"] = video["views"] / avg_views
        else:
            video["outlier_ratio"] = 1.0
        video["is_outlier"] = video["outlier_ratio"] >= 2.0

    return videos


def search_niche_videos(youtube, query, max_results=10):
    """Search for high-performing videos in the niche using broad queries."""
    published_after = (datetime.utcnow() - timedelta(days=180)).isoformat() + "Z"

    search_response = youtube.search().list(
        part="snippet",
        q=query,
        type="video",
        order="viewCount",
        publishedAfter=published_after,
        maxResults=max_results,
        relevanceLanguage="en",
    ).execute()

    if not search_response.get("items"):
        return []

    video_ids = [item["id"]["videoId"] for item in search_response["items"]]

    stats_response = youtube.videos().list(
        part="statistics,snippet",
        id=",".join(video_ids),
    ).execute()

    videos = []
    for item in stats_response.get("items", []):
        stats = item.get("statistics", {})
        videos.append({
            "platform": "youtube",
            "video_id": item["id"],
            "title": item["snippet"]["title"],
            "description": item["snippet"].get("description", "")[:500],
            "channel": item["snippet"]["channelTitle"],
            "published_at": item["snippet"]["publishedAt"],
            "views": int(stats.get("viewCount", 0)),
            "likes": int(stats.get("likeCount", 0)),
            "comments": int(stats.get("commentCount", 0)),
            "url": f"https://youtube.com/watch?v={item['id']}",
            "search_query": query,
            "source_type": "niche_search",
            "outlier_ratio": None,
            "is_outlier": False,
        })

    return videos


def search_small_creators(youtube, query, max_results=10):
    """Search for smaller creators with disproportionate performance."""
    published_after = (datetime.utcnow() - timedelta(days=180)).isoformat() + "Z"

    search_response = youtube.search().list(
        part="snippet",
        q=query,
        type="video",
        order="viewCount",
        publishedAfter=published_after,
        maxResults=max_results,
        relevanceLanguage="en",
    ).execute()

    if not search_response.get("items"):
        return []

    video_ids = [item["id"]["videoId"] for item in search_response["items"]]
    channel_ids = list(set(
        item["snippet"]["channelId"] for item in search_response["items"]
    ))

    # Get video stats
    stats_response = youtube.videos().list(
        part="statistics,snippet",
        id=",".join(video_ids),
    ).execute()

    # Get channel stats to find small creators
    channel_stats = {}
    for i in range(0, len(channel_ids), 50):
        batch = channel_ids[i:i+50]
        ch_response = youtube.channels().list(
            part="statistics",
            id=",".join(batch),
        ).execute()
        for ch in ch_response.get("items", []):
            channel_stats[ch["id"]] = int(
                ch.get("statistics", {}).get("subscriberCount", 0)
            )

    videos = []
    for item in stats_response.get("items", []):
        stats = item.get("statistics", {})
        channel_id = item["snippet"].get("channelId", "")
        subscriber_count = channel_stats.get(channel_id, 0)

        # Only include small creators (under 50K subscribers)
        if subscriber_count > 50000:
            continue

        views = int(stats.get("viewCount", 0))
        # Flag if views significantly exceed subscriber count (punching above weight)
        punch_ratio = views / max(subscriber_count, 1)

        videos.append({
            "platform": "youtube",
            "video_id": item["id"],
            "title": item["snippet"]["title"],
            "description": item["snippet"].get("description", "")[:500],
            "channel": item["snippet"]["channelTitle"],
            "channel_id": channel_id,
            "published_at": item["snippet"]["publishedAt"],
            "views": views,
            "likes": int(stats.get("likeCount", 0)),
            "comments": int(stats.get("commentCount", 0)),
            "subscribers": subscriber_count,
            "punch_ratio": punch_ratio,
            "url": f"https://youtube.com/watch?v={item['id']}",
            "search_query": query,
            "source_type": "small_creator",
            "is_outlier": punch_ratio >= 5.0,
            "outlier_ratio": punch_ratio,
        })

    return videos


def is_quota_error(e):
    """Check if an exception is a YouTube quota error."""
    error_str = str(e)
    return "quota" in error_str.lower() or "quotaExceeded" in error_str


def run_youtube_research():
    """Main entry point for YouTube research."""
    youtube = get_youtube_service()
    all_videos = []
    quota_exhausted = False

    print("[YouTube] Researching seed creators...")
    for creator in SEED_CREATORS:
        if quota_exhausted:
            break
        try:
            videos = search_creator_channel(youtube, creator, max_results=15)
            videos = find_outliers(videos)
            all_videos.extend(videos)
            print(f"  ✓ {creator}: {len(videos)} videos found")
        except Exception as e:
            if is_quota_error(e):
                print(f"  ✗ {creator}: YouTube quota exhausted — skipping remaining queries")
                quota_exhausted = True
            else:
                print(f"  ✗ {creator}: {e}")

    if not quota_exhausted:
        print("[YouTube] Broad niche search...")
        for query in SEARCH_QUERIES:
            if quota_exhausted:
                break
            try:
                videos = search_niche_videos(youtube, query, max_results=5)
                all_videos.extend(videos)
                print(f"  ✓ '{query}': {len(videos)} results")
            except Exception as e:
                if is_quota_error(e):
                    print(f"  ✗ YouTube quota exhausted — skipping remaining queries")
                    quota_exhausted = True
                else:
                    print(f"  ✗ '{query}': {e}")

    if not quota_exhausted:
        print("[YouTube] Searching for small creators punching above weight...")
        small_creator_queries = SEARCH_QUERIES[:5]  # Use subset to save quota
        for query in small_creator_queries:
            if quota_exhausted:
                break
            try:
                videos = search_small_creators(youtube, query, max_results=10)
                all_videos.extend(videos)
                print(f"  ✓ Small creators '{query}': {len(videos)} results")
            except Exception as e:
                if is_quota_error(e):
                    print(f"  ✗ YouTube quota exhausted — skipping remaining queries")
                    quota_exhausted = True
                else:
                    print(f"  ✗ Small creators '{query}': {e}")

    print(f"[YouTube] Total: {len(all_videos)} videos collected")
    return all_videos


if __name__ == "__main__":
    results = run_youtube_research()
    print(f"\nCollected {len(results)} videos total")
    outliers = [v for v in results if v.get("is_outlier")]
    print(f"Outliers identified: {len(outliers)}")

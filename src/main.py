"""Content Ideation Agent — Module 1

Weekly content research pipeline that:
1. Researches Instagram (fixed creator list, direct links) and YouTube for high-performing content
   (TikTok and hashtag search removed 2026-10-15), and transcribes the top Instagram outliers locally
2. Scores and filters to top candidates
3. Generates ~32 high-quality video ideas using Claude (two passes: candidates, then a strict selection)
4. Appends ideas to a Google Doc (organized by topic)
5. Exports structured JSON for downstream pipeline agents
6. Sends email notification when done

Launched by launchd on Sundays; run.sh makes it bi-weekly (skips if the last success was < 13 days ago).
"""

import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

# One-off run options (2026-10-16). The scheduled run (run.sh) passes none, so it behaves as before.
#   --ideas N           make N ideas instead of config.IDEA_COUNT (set before config is imported)
#   --reuse-research    skip scraping and reuse the research saved by the last run (data/research_latest.json)
import argparse
_parser = argparse.ArgumentParser()
_parser.add_argument("--ideas", type=int)
_parser.add_argument("--reuse-research", action="store_true")
ARGS = _parser.parse_args()
if ARGS.ideas:
    os.environ["IDEA_COUNT_OVERRIDE"] = str(ARGS.ideas)

from researchers.youtube import run_youtube_research
from researchers.instagram import run_instagram_research
from scoring.filter import filter_and_rank
from researchers.idea_generator import generate_ideas
from output.airtable import push_ideas_to_airtable
from output.json_export import export_ideas_json
from output.notifier import send_notification
from config import DATA_DIR
import json

RESEARCH_CACHE = os.path.join(DATA_DIR, "research_latest.json")


def _save_research(scored_videos, own_videos):
    """Keep this run's research so ideas can be regenerated without paying for a new scrape."""
    try:
        with open(RESEARCH_CACHE, "w") as f:
            json.dump({"saved_at": datetime.now().isoformat(), "scored": scored_videos, "own": own_videos}, f, default=str)
        print(f"[Research] Saved to {RESEARCH_CACHE}")
    except Exception as e:
        print(f"[WARN] Could not save research cache: {e}")


def run_pipeline():
    """Execute the full content ideation pipeline."""
    start_time = datetime.now()
    week_date = start_time.strftime("%B %d, %Y")

    print(f"{'='*60}")
    print(f"Content Ideation Agent — Week of {week_date}")
    print(f"Started at {start_time.strftime('%H:%M:%S')}")
    print(f"{'='*60}\n")

    if ARGS.reuse_research and os.path.exists(RESEARCH_CACHE):
        with open(RESEARCH_CACHE) as f:
            cached = json.load(f)
        scored_videos, own_videos = cached["scored"], cached["own"]
        print(f"Reusing research from {cached['saved_at']} ({len(scored_videos)} videos)\n")
    else:
        # --- Step 1: Research ---
        print("STEP 1: Research\n")
        all_videos = []

        # YouTube
        try:
            youtube_videos = run_youtube_research()
            all_videos.extend(youtube_videos)
        except Exception as e:
            print(f"[ERROR] YouTube research failed: {e}")

        # Instagram
        try:
            instagram_videos = run_instagram_research()
            all_videos.extend(instagram_videos)
        except Exception as e:
            print(f"[ERROR] Instagram research failed: {e}")

        print(f"\n{'─'*40}")
        print(f"Total raw content collected: {len(all_videos)}")
        print(f"{'─'*40}\n")

        if not all_videos:
            print("[ABORT] No research data collected. Exiting.")
            raise RuntimeError("Both researchers (YouTube, Instagram) returned no data.")

        # Transcribe the top Instagram outliers (optional; never blocks the run)
        try:
            from researchers.transcribe_outliers import transcribe_top_outliers
            transcribe_top_outliers(all_videos)
        except Exception as e:
            print(f"[WARN] Transcription step skipped: {e}")

        # --- Step 2: Score and Filter ---
        print("STEP 2: Score & Filter\n")
        # His own reels go to the generator separately (to learn what works for him), not through scoring
        own_videos = [v for v in all_videos if v.get("source_type") == "own_account"]
        others = [v for v in all_videos if v.get("source_type") != "own_account"]
        scored_videos = filter_and_rank(others, top_n=80)
        _save_research(scored_videos, own_videos)

    # --- Step 3: Generate Ideas ---
    print("\nSTEP 3: Generate Ideas\n")
    ideas = generate_ideas(scored_videos, own_videos=own_videos)

    if not ideas:
        print("[ABORT] Idea generation failed. Exiting.")
        raise RuntimeError("Research succeeded but idea generation returned no ideas (check the Claude API step).")

    # --- Step 4: Output to Airtable ---
    print("\nSTEP 4: Write to Airtable\n")
    try:
        airtable_count = push_ideas_to_airtable(ideas, week_date=start_time.strftime("%Y-%m-%d"))
    except Exception as e:
        print(f"[ERROR] Airtable write failed: {e}")
        airtable_count = 0

    # --- Step 5: Export JSON for pipeline ---
    print("\nSTEP 5: Export JSON\n")
    try:
        json_path = export_ideas_json(
            ideas,
            scored_videos=scored_videos,
            week_date=start_time.strftime("%Y-%m-%d"),
        )
    except Exception as e:
        print(f"[ERROR] JSON export failed: {e}")
        json_path = None

    # --- Step 6: Notify ---
    print("\nSTEP 6: Send Notification\n")
    try:
        send_notification(
            idea_count=len(ideas),
            week_date=week_date,
        )
    except Exception as e:
        print(f"[ERROR] Notification failed: {e}")

    # --- Done ---
    elapsed = (datetime.now() - start_time).total_seconds()
    print(f"\n{'='*60}")
    print(f"Pipeline complete in {elapsed:.1f}s")
    print(f"  Ideas generated: {len(ideas)}")
    print(f"  Airtable: {airtable_count} records written")
    print(f"  JSON export: {json_path or 'FAILED'}")
    print(f"{'='*60}")


if __name__ == "__main__":
    # Any failure (abort or crash) exits non-zero so the runner (run.sh) can
    # detect it, retry through the day, and alert once if the week is missed.
    try:
        run_pipeline()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"[FATAL] Pipeline failed: {e}")
        sys.exit(1)

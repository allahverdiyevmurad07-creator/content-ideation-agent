"""JSON export module for pipeline consumption.

Exports structured idea data so Module 2 (hook-writing agent) and other
downstream agents can consume ideas without re-parsing the Google Doc.
"""

import sys
import os
import json
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from datetime import datetime
from config import DATA_DIR


def export_ideas_json(ideas, scored_videos=None, week_date=None):
    """Export ideas to a structured JSON file for pipeline consumption.

    Args:
        ideas: List of generated idea dicts
        scored_videos: Original scored research data (optional, for provenance)
        week_date: Date string for the week

    Returns:
        Path to the exported JSON file
    """
    if week_date is None:
        week_date = datetime.now().strftime("%Y-%m-%d")

    os.makedirs(DATA_DIR, exist_ok=True)

    # Build export structure
    export = {
        "metadata": {
            "generated_at": datetime.now().isoformat(),
            "week_of": week_date,
            "total_ideas": len(ideas),
            "module": "content_ideation_v1",
            "pipeline_version": "1.0",
        },
        "summary": {
            "opinion_count": sum(1 for i in ideas if i.get("content_type") == "Opinion"),
            "educational_count": sum(1 for i in ideas if i.get("content_type") == "Educational"),
            "by_topic": {},
        },
        "ideas": ideas,
    }

    # Topic distribution
    for idea in ideas:
        tag = idea.get("topic_tag", "Unknown")
        export["summary"]["by_topic"][tag] = export["summary"]["by_topic"].get(tag, 0) + 1

    # Add research provenance if available
    if scored_videos:
        export["research_provenance"] = {
            "total_videos_analyzed": len(scored_videos),
            "platforms": list(set(v["platform"] for v in scored_videos)),
            "outliers_found": sum(1 for v in scored_videos if v.get("is_outlier")),
            "top_score": max(v.get("score", 0) for v in scored_videos),
        }

    # Write weekly file
    filename = f"ideas_{week_date}.json"
    filepath = os.path.join(DATA_DIR, filename)
    with open(filepath, "w") as f:
        json.dump(export, f, indent=2)

    # Also write a "latest" symlink-style file for easy pipeline consumption
    latest_path = os.path.join(DATA_DIR, "latest_ideas.json")
    with open(latest_path, "w") as f:
        json.dump(export, f, indent=2)

    print(f"[Export] Written to {filepath}")
    print(f"[Export] Latest symlink: {latest_path}")

    return filepath


if __name__ == "__main__":
    sample = [
        {
            "video_idea": "Test",
            "why_it_works": "Test",
            "proof_of_concept": "Test",
            "content_type": "Opinion",
            "topic_tag": "AI & Future",
        }
    ]
    path = export_ideas_json(sample)
    print(f"Exported to: {path}")

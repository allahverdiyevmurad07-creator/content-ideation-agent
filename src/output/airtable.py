"""Airtable output module.

Writes content ideas directly to Airtable with structured columns.
Replaces Google Docs as the primary output destination.
"""

import sys
import os
import requests
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from config import AIRTABLE_API_TOKEN, AIRTABLE_BASE_ID, AIRTABLE_TABLE_NAME


AIRTABLE_URL = f"https://api.airtable.com/v0/{AIRTABLE_BASE_ID}/{AIRTABLE_TABLE_NAME}"

HEADERS = {
    "Authorization": f"Bearer {AIRTABLE_API_TOKEN}",
    "Content-Type": "application/json",
}

# Single-select options. Since 2026-10-14 the Topic column holds Murad's formats. Lineup since 2026-11-15:
# Would I Buy It, What I'd Fix, One Side, Animated Reel. The older format names (One Move, Reaction, Realization,
# Ranked, Before You Carousel and the ones before them) stay valid in OLD_FORMAT_TOPICS so earlier ideas still
# read and sort correctly.
# Records are sent with typecast=True so Airtable creates the new options on first use.
# If Airtable refuses (e.g. no permission to add options), the batch is retried with
# the old options via LEGACY_TOPIC_MAP, so the weekly run never loses its ideas.
VALID_TOPICS = {"Would I Buy It", "What I'd Fix", "One Side", "Animated Reel"}
OLD_FORMAT_TOPICS = {
    "Why People Say Yes", "Trusted Minds", "Experiment",
    "Builder", "This Week in Persuasion", "Perspective", "Teardown", "Carousel", "Weekly Picks",
    "One Move", "Reaction", "Realization", "Ranked", "Before You Carousel",
}
VALID_CONTENT_TYPES = {"Educational", "Story", "Opinion"}

LEGACY_TOPIC_MAP = {
    "Would I Buy It": "Marketing & Consumer Behavior",
    "What I'd Fix": "Marketing & Consumer Behavior",
    "One Side": "Ambition & Mindset",
    "One Move": "Marketing & Consumer Behavior",
    "Reaction": "Business Psychology",
    "Animated Reel": "Marketing & Consumer Behavior",
    "Ranked": "Marketing & Consumer Behavior",
    "Realization": "Ambition & Mindset",
    "Before You Carousel": "Marketing & Consumer Behavior",
    "Weekly Picks": "Business Psychology",
    "Why People Say Yes": "Marketing & Consumer Behavior",
    "Trusted Minds": "Business Psychology",
    "Experiment": "Business Psychology",
    "Builder": "AI & Future",
    "This Week in Persuasion": "Marketing & Consumer Behavior",
    "Perspective": "Ambition & Mindset",
    "Teardown": "Marketing & Consumer Behavior",
    "Carousel": "Marketing & Consumer Behavior",
}
LEGACY_CONTENT_TYPES = {"Opinion", "Educational"}


def sanitize_topic(tag):
    """Map Claude's output to one of the lineup format names (2026-11-15)."""
    tag = (tag or "").strip().strip('"').replace("\u2019", "'")
    # Direct match
    if tag in VALID_TOPICS:
        return tag
    tag_lower = tag.lower()
    for valid in VALID_TOPICS:
        if valid.lower() in tag_lower or (tag_lower and tag_lower in valid.lower()):
            return valid
    if "buy it" in tag_lower or "teardown" in tag_lower or "tear down" in tag_lower or "breakdown" in tag_lower:
        return "Would I Buy It"
    if "fix" in tag_lower or "seven days" in tag_lower or "7 days" in tag_lower or "journey" in tag_lower:
        return "What I'd Fix"
    if "animat" in tag_lower or "explainer" in tag_lower:
        return "Animated Reel"
    # One Side is the catch-all: a debate, a take, an Azerbaijani topic, or anything unrecognised
    return "One Side"


def sanitize_content_type(ct):
    """Map to valid content type."""
    ct = (ct or "").strip().strip('"')
    if ct in VALID_CONTENT_TYPES:
        return ct
    if "story" in ct.lower():
        return "Story"
    if "opinion" in ct.lower():
        return "Opinion"
    return "Educational"


def build_concept_text(idea):
    """Concept Summary plus the new short fields (no new Airtable columns needed)."""
    text = idea.get("concept_summary", "")
    # 2026-10-16: his take and his real moment lead every idea (perspective-first)
    lead = []
    for label, key in (("My take", "take"), ("My moment", "his_moment")):
        value = (idea.get(key) or "").strip()
        if value:
            lead.append(f"{label}: {value}")
    if lead:
        text = ("\n".join(lead) + "\n\n" + text).strip()
    extras = []
    for label, key in (("Hook", "hook"), ("Principle", "principle"), ("Example", "example"),
                       ("Source to check", "source"), ("Length", "length")):
        value = (idea.get(key) or "").strip()
        if value:
            extras.append(f"{label}: {value}")
    if extras:
        text = (text + "\n\n" + "\n".join(extras)).strip()
    return text


def to_legacy_fields(fields):
    """Copy of a record's fields using only the pre-2026-10-14 select options."""
    legacy = dict(fields)
    legacy["Topic"] = LEGACY_TOPIC_MAP.get(fields.get("Topic"), "Marketing & Consumer Behavior")
    if legacy.get("Content Type") not in LEGACY_CONTENT_TYPES:
        legacy["Content Type"] = "Opinion"
    return legacy


def fetch_existing_titles():
    """Fetch all existing Video Idea titles from Airtable for deduplication."""
    existing = set()
    offset = None
    while True:
        params = {"pageSize": 100, "fields[]": "Video Idea"}
        if offset:
            params["offset"] = offset
        resp = requests.get(AIRTABLE_URL, headers=HEADERS, params=params)
        if resp.status_code != 200:
            print(f"  [Dedup] Warning: couldn't fetch existing records ({resp.status_code})")
            break
        data = resp.json()
        for record in data.get("records", []):
            title = record.get("fields", {}).get("Video Idea", "").strip().lower()
            if title:
                existing.add(title)
        offset = data.get("offset")
        if not offset:
            break
    return existing


def is_duplicate(title, existing_titles):
    """Check if an idea is too similar to an existing one."""
    normalized = title.strip().lower()
    # Exact match
    if normalized in existing_titles:
        return True
    # Check high overlap (80%+ word match)
    new_words = set(normalized.split())
    for existing in existing_titles:
        existing_words = set(existing.split())
        if not new_words or not existing_words:
            continue
        overlap = len(new_words & existing_words) / max(len(new_words), len(existing_words))
        if overlap >= 0.8:
            return True
    return False


def push_ideas_to_airtable(ideas, week_date=None):
    """Write ideas to Airtable, deduplicating against existing records.

    Args:
        ideas: List of idea dicts from the generator
        week_date: Date string for the Week column

    Returns:
        Number of records successfully created
    """
    if week_date is None:
        week_date = datetime.now().strftime("%Y-%m-%d")

    # Deduplicate against existing Airtable records
    print("  [Dedup] Fetching existing ideas from Airtable...")
    existing_titles = fetch_existing_titles()
    print(f"  [Dedup] Found {len(existing_titles)} existing ideas")

    records = []
    skipped = 0
    for idea in ideas:
        title = idea.get("video_idea", "")
        if is_duplicate(title, existing_titles):
            skipped += 1
            continue
        records.append({
            "fields": {
                "Video Idea": title,
                "Concept Summary": build_concept_text(idea),
                "Why It Works": idea.get("why_it_works", ""),
                "Proof Of Concept": idea.get("proof_of_concept", ""),
                "Content Type": sanitize_content_type(idea.get("content_type", "Opinion")),
                "Topic": sanitize_topic(idea.get("topic_tag", "")),
                "Week": week_date,
                "Status": "Unused",
            }
        })

    if skipped:
        print(f"  [Dedup] Skipped {skipped} duplicate ideas")

    # Airtable allows max 10 records per request
    created = 0
    for i in range(0, len(records), 10):
        batch = records[i:i + 10]
        response = requests.post(
            AIRTABLE_URL,
            headers=HEADERS,
            json={"records": batch, "typecast": True},
        )

        if response.status_code == 422:
            # Most likely Airtable refused to create the new select options.
            # Retry with the old Topic/Content Type options so the ideas still land.
            print(f"  ! Batch {i // 10 + 1} rejected ({response.text[:150]}); retrying with legacy topic options")
            legacy_batch = [{"fields": to_legacy_fields(r["fields"])} for r in batch]
            response = requests.post(
                AIRTABLE_URL,
                headers=HEADERS,
                json={"records": legacy_batch},
            )

        if response.status_code == 200:
            created += len(batch)
            print(f"  ✓ Batch {i // 10 + 1}: {len(batch)} records created")
        else:
            print(f"  ✗ Batch {i // 10 + 1} failed: {response.status_code} — {response.text[:200]}")

    print(f"[Airtable] {created} new ideas written ({skipped} duplicates skipped)")
    return created


if __name__ == "__main__":
    sample = [
        {
            "video_idea": "Test Idea",
            "concept_summary": "This is a test concept summary.",
            "why_it_works": "Test reason",
            "proof_of_concept": "Test proof",
            "content_type": "Opinion",
            "topic_tag": "AI & Future",
        }
    ]
    push_ideas_to_airtable(sample)

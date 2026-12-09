"""Idea generation module using Claude API.

Since 2026-10-15: two passes on Claude Sonnet 5.5.
  1. CANDIDATES: read the research (captions, transcripts, per-creator outliers, his own reels) and write
     ~70 rough ideas across the lineup formats (since 2026-11-15: One Side, What I'd Fix, Animated Reel). Companies already
     used, planned or banked (reel-script move-bank.md + teardown candidates.md) are passed in so ideas don't repeat them.
  2. SELECT: a strict editor pass that drops anything saturated / vague / AI-repetitive and writes the
     best config.IDEA_COUNT ideas in full.
If pass 1 fails or returns too few candidates, pass 2 runs on the research data directly so the run still
produces ideas.
"""

import sys
import os
import json
import statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import anthropic
from config import ANTHROPIC_API_KEY, IDEA_COUNT
from prompts.content_identity import (
    CANDIDATES_SYSTEM_PROMPT, CANDIDATES_USER_PROMPT,
    SELECT_SYSTEM_PROMPT, SELECT_USER_PROMPT,
)

MODEL = "claude-sonnet-5-5"
CANDIDATE_COUNT = 70

# What I'd Fix and Animated Reel use a different company every video, so the prompts get the companies already taken
# (2026-11-04 for One Move; kept 2026-11-15, plus the brands already planned for the Seven Days series).
# Read from the skills at run time; if a file is missing or unreadable the run carries on with the fixed list.
_SKILLS = os.path.expanduser("~/.claude/skills")
_TAKEN_FILES = [
    (os.path.join(_SKILLS, "reel-script", "references", "move-bank.md"), 3),   # (file, column index of the company)
    (os.path.join(_SKILLS, "teardown", "references", "candidates.md"), 1),
]
_TAKEN_FIXED = ["Light Phone", "Sunday Club", "Burger King", "Too Good To Go", "BARK Air", "Fundelivered", "Pack Up + Go",
                "Doneas", "Domino's", "Spotify", "Apple", "Stanley",
                # made since 2026-11-04
                "Costco", "Ziferblat", "HIYD", "Unclaimed Baggage", "Shoji Morimoto",
                # already planned for Seven Days / What I'd Fix (content plan, 2026-11-15)
                "Duolingo", "Ryanair", "Booking.com", "Temu", "Airbnb", "Netflix", "Canva", "LinkedIn", "Wolt",
                "Amazon Prime", "Instagram", "Adobe", "Zara", "YouTube"]


def taken_companies():
    """Companies already used in videos, banked for One Move, or on the Would I Buy It? / animated candidates list."""
    names = list(_TAKEN_FIXED)
    for path, col in _TAKEN_FILES:
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    cells = [c.strip() for c in line.strip().strip("|").split("|")]
                    if len(cells) > col and cells[0] not in ("#", "---", "") and not set(cells[0]) <= set("-: "):
                        name = cells[col].split("(")[0].strip()
                        if name and name.lower() not in ("company", "business") and name not in names:
                            names.append(name)
        except Exception as e:
            print(f"  ! Couldn't read {path} for taken companies ({e}); using the fixed list")
    return ", ".join(names)


def _video_summary(video, rank=None):
    s = {
        "platform": video["platform"],
        "creator": video.get("channel", "Unknown"),
        "views": video.get("views", 0),
        "date": (video.get("published_at") or "")[:10],
        "url": video.get("url", ""),
    }
    if rank is not None:
        s["rank"] = rank
    if video.get("creator_median"):
        s["creator_median_views"] = int(video["creator_median"])
    if video.get("outlier_ratio"):
        s["outlier_ratio"] = round(video["outlier_ratio"], 1)
    if video.get("likes") or video.get("comments"):
        s["likes"], s["comments"] = video.get("likes", 0), video.get("comments", 0)
    if video.get("duration"):
        s["duration_s"] = round(video["duration"])
    text = video.get("description") or video.get("title") or ""
    s["caption_or_title"] = text[:600]
    if video.get("transcript"):
        s["transcript"] = video["transcript"]
    return s


def prepare_research_summary(scored_videos, own_videos=None):
    """Research for the prompt: ranked videos + a per-creator table + his own reels."""
    creators = {}
    for v in scored_videos:
        if v.get("creator_median"):
            creators.setdefault(v["channel"], int(v["creator_median"]))
    data = {
        "ranked_videos": [_video_summary(v, i) for i, v in enumerate(scored_videos, 1)],
        "creator_medians": creators,
    }
    if own_videos:
        own = sorted(own_videos, key=lambda v: v.get("published_at") or "", reverse=True)[:15]
        views = [v.get("views", 0) for v in own if v.get("views")]
        data["his_own_recent_reels"] = {
            "median_views": int(statistics.median(views)) if views else 0,
            "reels": [_video_summary(v) for v in own],
        }
    return json.dumps(data, indent=1, ensure_ascii=False)


def _call(client, system, user, effort):
    """Streamed call (thinking is always on and counts toward max_tokens). Returns the text."""
    request = dict(model=MODEL, max_tokens=64000, system=system, messages=[{"role": "user", "content": user}])
    extra_body = {"output_config": {"effort": effort}, "fallbacks": "default"}
    extra_headers = {"anthropic-beta": "server-side-fallback-2026-07-01"}
    try:
        with client.messages.stream(**request, extra_body=extra_body, extra_headers=extra_headers) as stream:
            response = stream.get_final_message()
    except anthropic.BadRequestError as e:
        # Never let the optional fallback feature break the run.
        if "fallback" not in str(e).lower():
            raise
        print(f"  ! Fallback option rejected ({e}); retrying without it")
        with client.messages.stream(**request, extra_body={"output_config": {"effort": effort}}) as stream:
            response = stream.get_final_message()

    u = response.usage
    print(f"  Stop: {response.stop_reason} | in {u.input_tokens} / out {u.output_tokens} tokens")
    if response.stop_reason == "refusal":
        print("  ✗ The model declined the request (refusal).")
        return ""
    if response.stop_reason == "max_tokens":
        print("  ! Hit max_tokens; the JSON may be cut off.")
    return "".join(b.text for b in response.content if getattr(b, "type", "") == "text")


def _parse(text, key):
    try:
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
        return json.loads(text).get(key, [])
    except (json.JSONDecodeError, AttributeError) as e:
        print(f"  ✗ JSON parse error: {e}; first 300 chars: {text[:300]}")
        return []


def generate_ideas(scored_videos, own_videos=None):
    """Two-pass generation. Returns the final list of ideas (or [] on failure)."""
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    research_data = prepare_research_summary(scored_videos, own_videos)
    print(f"[Ideation] Input: {len(scored_videos)} scored videos"
          f"{f' + {len(own_videos)} of his own reels' if own_videos else ''}"
          f", {sum(1 for v in scored_videos if v.get('transcript'))} with transcripts")

    taken = taken_companies()
    print(f"[Ideation] {len(taken.split(', '))} companies marked as taken")
    print(f"[Ideation] Pass 1: {CANDIDATE_COUNT} candidates...")
    candidates = []
    try:
        candidates = _parse(_call(client, CANDIDATES_SYSTEM_PROMPT,
                                  CANDIDATES_USER_PROMPT.format(research_data=research_data, taken=taken,
                                                                candidate_count=CANDIDATE_COUNT),
                                  "medium"), "candidates")
    except Exception as e:
        print(f"  ✗ Pass 1 failed: {e}")
    print(f"  {len(candidates)} candidates")

    if len(candidates) >= IDEA_COUNT:
        pass2_input = json.dumps(candidates, indent=1, ensure_ascii=False)
    else:
        print("  ! Too few candidates; pass 2 will work from the research data directly")
        pass2_input = "(No candidate list: create the ideas directly from this research data.)\n" + research_data

    print(f"[Ideation] Pass 2: selecting the best {IDEA_COUNT}...")
    ideas = _parse(_call(client, SELECT_SYSTEM_PROMPT,
                         SELECT_USER_PROMPT.format(candidates=pass2_input, idea_count=IDEA_COUNT, taken=taken),
                         "high"), "ideas")
    print(f"[Ideation] Generated {len(ideas)} ideas")

    minimum = int(IDEA_COUNT * 0.6)
    if len(ideas) < minimum:
        print(f"  ✗ Only {len(ideas)} ideas (minimum is {minimum}). Aborting.")
        return []

    counts = {}
    for idea in ideas:
        counts[idea.get("topic_tag", "Unknown")] = counts.get(idea.get("topic_tag", "Unknown"), 0) + 1
    print(f"  Formats: {counts}")
    return ideas


if __name__ == "__main__":
    print("Run main.py for the full pipeline.")

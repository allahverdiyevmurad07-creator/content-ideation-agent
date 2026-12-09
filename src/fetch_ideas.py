"""Read ideas from the Airtable Content Ideas table (used by the reel-script skill).

By default it returns Unused ideas in the lineup formats (2026-11-15: Would I Buy It, What I'd Fix, One Side, Animated Reel), then
Unused ideas in the older formats (One Move, Reaction, Realization, Ranked, Before You Carousel, ...), labelled for re-fitting to the lineup.
Older ideas (the pre-2026-10-14 topics) are only included with --legacy, and only the two topics
that can be re-angled to the new direction (Business Psychology, Marketing & Consumer Behavior).

Usage:
    python fetch_ideas.py                       # Unused lineup ideas, then older-format ideas, newest first
    python fetch_ideas.py --legacy              # ...plus re-angle-able old ideas
    python fetch_ideas.py --limit 30
    python fetch_ideas.py --mark recXXXX "In Progress"   # or "Used" / "Unused"
"""

import sys
import os
import json
import requests

sys.path.insert(0, os.path.dirname(__file__))

from config import AIRTABLE_API_TOKEN, AIRTABLE_BASE_ID, AIRTABLE_TABLE_NAME
from output.airtable import VALID_TOPICS, OLD_FORMAT_TOPICS

AIRTABLE_URL = f"https://api.airtable.com/v0/{AIRTABLE_BASE_ID}/{AIRTABLE_TABLE_NAME}"
HEADERS = {"Authorization": f"Bearer {AIRTABLE_API_TOKEN}", "Content-Type": "application/json"}
LEGACY_REANGLE_TOPICS = {"Business Psychology", "Marketing & Consumer Behavior"}
STATUSES = {"Unused", "In Progress", "Used", "Archived"}


def fetch_all():
    records, offset = [], None
    while True:
        # Unused = new ideas; Archived = the pre-2026-10-14 ideas (kept for --legacy and dedup)
        params = {"pageSize": 100, "filterByFormula": "OR({Status}='Unused',{Status}='Archived')"}
        if offset:
            params["offset"] = offset
        resp = requests.get(AIRTABLE_URL, headers=HEADERS, params=params, timeout=30)
        if resp.status_code != 200:
            raise RuntimeError(f"Airtable read failed: {resp.status_code} {resp.text[:200]}")
        data = resp.json()
        records.extend(data.get("records", []))
        offset = data.get("offset")
        if not offset:
            return records


def mark(record_id, status):
    if status not in STATUSES:
        raise SystemExit(f"Status must be one of {sorted(STATUSES)}")
    resp = requests.patch(f"{AIRTABLE_URL}/{record_id}", headers=HEADERS,
                          json={"fields": {"Status": status}}, timeout=30)
    if resp.status_code != 200:
        raise SystemExit(f"Update failed: {resp.status_code} {resp.text[:200]}")
    print(f"{record_id} -> {status}")


def main():
    args = sys.argv[1:]
    if "--mark" in args:
        i = args.index("--mark")
        mark(args[i + 1], args[i + 2])
        return

    legacy = "--legacy" in args
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else 50

    out = []
    for rec in fetch_all():
        f = rec.get("fields", {})
        topic = f.get("Topic")
        if topic in VALID_TOPICS and f.get("Status") == "Unused":
            kind = "format"
        elif topic in OLD_FORMAT_TOPICS and f.get("Status") == "Unused":
            kind = "older format (re-fit to the lineup)"
        elif legacy and topic in LEGACY_REANGLE_TOPICS:
            kind = "legacy (re-angle to a format)"
        else:
            continue
        out.append({
            "id": rec["id"],
            "kind": kind,
            "format": topic,
            "week": f.get("Week", ""),
            "title": f.get("Video Idea", ""),
            "summary": f.get("Concept Summary", ""),
            "proof": f.get("Proof Of Concept", ""),
        })

    # Lineup ideas first, then older formats, then legacy; newest first inside each group
    formats = sorted([o for o in out if o["kind"] == "format"], key=lambda x: x["week"], reverse=True)
    older = sorted([o for o in out if o["kind"].startswith("older")], key=lambda x: x["week"], reverse=True)
    legacy_items = sorted([o for o in out if o["kind"].startswith("legacy")], key=lambda x: x["week"], reverse=True)
    result = (formats + older + legacy_items)[:limit]

    print(json.dumps({"count_format_ideas": len(formats), "count_older_format": len(older), "count_legacy": len(legacy_items),
                      "ideas": result}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

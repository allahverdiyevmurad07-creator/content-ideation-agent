"""One-off: regenerate Video Idea / Concept Summary / Why It Works for existing
Airtable records, in place, using the updated prompt rules.

Anchors each rewrite on the record's existing Proof Of Concept (which holds the
original creator + view count). Does NOT touch Proof Of Concept, Topic,
Content Type, Status, or Week. Research input data is not persisted, so this
rewrites existing ideas rather than regenerating from scratch.

Usage:
    python regenerate_fields.py            # dry run: regenerate + print, NO write
    python regenerate_fields.py --write     # regenerate + PATCH Airtable in place
"""

import sys, os, json, time
sys.path.insert(0, os.path.dirname(__file__))

import requests
import anthropic
from config import (
    ANTHROPIC_API_KEY, AIRTABLE_API_TOKEN, AIRTABLE_BASE_ID, AIRTABLE_TABLE_NAME,
)
from prompts.content_identity import IDEA_GENERATION_SYSTEM_PROMPT

AIRTABLE_URL = f"https://api.airtable.com/v0/{AIRTABLE_BASE_ID}/{AIRTABLE_TABLE_NAME}"
HEADERS = {"Authorization": f"Bearer {AIRTABLE_API_TOKEN}", "Content-Type": "application/json"}

BATCH = 8  # records per Claude call

REWRITE_USER_PROMPT = """Below are {n} of my existing video ideas. For EACH one, rewrite three fields to follow my current standards. Keep everything else the same.

Rewrite these fields:
- "video_idea": a clear, conversational title. Someone should instantly know what the video is about. No clever wordplay that hides the point. Keep it the same topic as the original — just sharpen it.
- "concept_summary": describe exactly what MY video is about. What do I say in it? What's my main point? What example or argument do I use? Write it like a short description of the actual video content. Do NOT mention who inspired it or what another creator did. Max 3 short sentences, simplest words, like texting a friend.
- "why_it_works": EXACTLY 2 simple sentences on why this specific topic would do well for my audience — just why people would want to watch this from me. NO references to other creators or their numbers. No buzzwords; never use 'leverages', 'resonates with', or 'aligns with'.

Each idea has a "ref" number, its existing fields, and a "proof_of_concept" you can use as background context (it tells you the original inspiration — but that creator info belongs ONLY in proof_of_concept, never in the rewritten fields).

Existing ideas:
{ideas}

Return ONLY valid JSON in this exact shape, one object per idea, echoing the same "ref":
{{
  "rewrites": [
    {{ "ref": 1, "video_idea": "...", "concept_summary": "...", "why_it_works": "..." }}
  ]
}}
No markdown, no explanation outside the JSON.
"""


def fetch_all_records():
    recs, offset = [], None
    while True:
        params = {"pageSize": 100}
        if offset:
            params["offset"] = offset
        r = requests.get(AIRTABLE_URL, headers=HEADERS, params=params)
        r.raise_for_status()
        d = r.json()
        recs += d.get("records", [])
        offset = d.get("offset")
        if not offset:
            break
    return recs


def parse_json(text):
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0]
    elif "```" in text:
        text = text.split("```")[1].split("```")[0]
    return json.loads(text)


def regenerate_batch(client, batch):
    """batch: list of (ref, record). Returns {ref: {video_idea, concept_summary, why_it_works}}."""
    payload = []
    for ref, rec in batch:
        f = rec["fields"]
        payload.append({
            "ref": ref,
            "video_idea": f.get("Video Idea", ""),
            "concept_summary": f.get("Concept Summary", ""),
            "why_it_works": f.get("Why It Works", ""),
            "proof_of_concept": f.get("Proof Of Concept", ""),
            "content_type": f.get("Content Type", ""),
            "topic": f.get("Topic", ""),
        })
    user_prompt = REWRITE_USER_PROMPT.format(n=len(payload), ideas=json.dumps(payload, indent=2))
    resp = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4000,
        system=IDEA_GENERATION_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    rewrites = parse_json(resp.content[0].text).get("rewrites", [])
    return {r["ref"]: r for r in rewrites}


def main(write):
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    records = fetch_all_records()
    print(f"Fetched {len(records)} Airtable records\n")

    # ref -> airtable record id
    ref_to_id = {i + 1: rec["id"] for i, rec in enumerate(records)}
    indexed = [(i + 1, rec) for i, rec in enumerate(records)]

    all_rewrites = {}
    for start in range(0, len(indexed), BATCH):
        batch = indexed[start:start + BATCH]
        bn = start // BATCH + 1
        try:
            res = regenerate_batch(client, batch)
        except Exception as e:
            print(f"  ✗ Batch {bn} failed: {e}")
            continue
        # only keep refs that belong to this batch
        for ref, _ in batch:
            if ref in res:
                all_rewrites[ref] = res[ref]
        print(f"  ✓ Batch {bn}: {len(batch)} sent, {sum(1 for ref,_ in batch if ref in res)} returned")
        time.sleep(0.5)

    print(f"\nRegenerated {len(all_rewrites)}/{len(records)} records")

    # Show a few before/after samples
    print("\n" + "=" * 75 + "\nSAMPLES (first 3):")
    for ref in list(all_rewrites)[:3]:
        rec = records[ref - 1]; old = rec["fields"]; new = all_rewrites[ref]
        print(f"\n--- ref {ref} ---")
        print(f"TITLE  old: {old.get('Video Idea','')}")
        print(f"       new: {new.get('video_idea','')}")
        print(f"CONCEPT new: {new.get('concept_summary','')}")
        print(f"WHY     new: {new.get('why_it_works','')}")
        print(f"PROOF (kept): {old.get('Proof Of Concept','')[:120]}")

    if not write:
        print("\n[DRY RUN] No records written. Re-run with --write to PATCH Airtable.")
        return

    # PATCH in place, 10 per request
    updates = []
    for ref, r in all_rewrites.items():
        updates.append({
            "id": ref_to_id[ref],
            "fields": {
                "Video Idea": r.get("video_idea", ""),
                "Concept Summary": r.get("concept_summary", ""),
                "Why It Works": r.get("why_it_works", ""),
            },
        })

    patched = 0
    print()
    for i in range(0, len(updates), 10):
        chunk = updates[i:i + 10]
        resp = requests.patch(AIRTABLE_URL, headers=HEADERS, json={"records": chunk})
        if resp.status_code == 200:
            patched += len(chunk)
            print(f"  ✓ PATCH batch {i//10+1}: {len(chunk)} records updated")
        else:
            print(f"  ✗ PATCH batch {i//10+1} failed: {resp.status_code} — {resp.text[:200]}")
    print(f"\n[Airtable] {patched}/{len(updates)} records updated in place")


if __name__ == "__main__":
    main(write="--write" in sys.argv)

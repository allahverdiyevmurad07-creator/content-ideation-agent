"""Push ideas from a JSON file to Airtable (used by the creator-scan skill).

The JSON is either a list of ideas or {"ideas": [...]}, with the same fields the weekly
agent produces (video_idea, concept_summary, why_it_works, proof_of_concept, principle,
example, source, hook, content_type, topic_tag). Deduplication and the format-name
mapping are the same as the weekly run (output/airtable.py).

Usage:
    python push_ideas.py IDEAS.json            # dry run: validate and print, NO write
    python push_ideas.py IDEAS.json --write    # write to Airtable
"""

import sys
import os
import json
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

REQUIRED = ["video_idea", "concept_summary", "why_it_works", "proof_of_concept", "topic_tag"]


def load_ideas(path):
    with open(path) as f:
        data = json.load(f)
    ideas = data.get("ideas", []) if isinstance(data, dict) else data
    problems = []
    for i, idea in enumerate(ideas, 1):
        missing = [k for k in REQUIRED if not (idea.get(k) or "").strip()]
        if missing:
            problems.append(f"idea {i}: missing {', '.join(missing)}")
    return ideas, problems


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    path, write = sys.argv[1], "--write" in sys.argv[2:]

    ideas, problems = load_ideas(path)
    if problems:
        print("Not pushing; fix these first:")
        for p in problems:
            print("  -", p)
        sys.exit(1)

    from output.airtable import sanitize_topic, sanitize_content_type
    print(f"{len(ideas)} ideas in {path}")
    for idea in ideas:
        print(f"  [{sanitize_topic(idea.get('topic_tag'))} / {sanitize_content_type(idea.get('content_type'))}] {idea['video_idea']}")

    if not write:
        print("\nDry run only. Add --write to send them to Airtable.")
        return

    from output.airtable import push_ideas_to_airtable
    created = push_ideas_to_airtable(ideas, week_date=datetime.now().strftime("%Y-%m-%d"))
    if created == 0 and ideas:
        print("[FAIL] No records were written to Airtable.")
        sys.exit(1)


if __name__ == "__main__":
    main()

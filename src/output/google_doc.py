"""Google Docs output module.

Appends weekly content ideas to the Google Doc, organized by topic tag.
Each week's batch is clearly dated and separated.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from datetime import datetime
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

from config import GOOGLE_DOC_ID, GOOGLE_CREDENTIALS_PATH, GOOGLE_TOKEN_PATH

SCOPES = [
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/drive",
]


def get_google_credentials():
    """Get or refresh Google OAuth credentials."""
    creds = None

    if os.path.exists(GOOGLE_TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(GOOGLE_TOKEN_PATH, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                GOOGLE_CREDENTIALS_PATH, SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open(GOOGLE_TOKEN_PATH, "w") as token:
            token.write(creds.to_json())

    return creds


def build_doc_content(ideas, week_date=None):
    """Build the formatted content to append to the Google Doc."""
    if week_date is None:
        week_date = datetime.now().strftime("%B %d, %Y")

    # Group ideas by topic tag
    topic_groups = {}
    for idea in ideas:
        tag = idea.get("topic_tag", "Uncategorized")
        if tag not in topic_groups:
            topic_groups[tag] = []
        topic_groups[tag].append(idea)

    # Count content types
    opinion_count = sum(1 for i in ideas if i.get("content_type") == "Opinion")
    educational_count = sum(1 for i in ideas if i.get("content_type") == "Educational")

    # Build requests for Google Docs API (batch update)
    requests = []
    insert_index = None  # Will append at end

    # First, get current doc length to know where to insert
    # We'll handle this in the write function

    # Build text content
    lines = []
    lines.append(f"\n{'='*60}\n")
    lines.append(f"Content Ideas — Week of {week_date}\n")
    lines.append(f"{'='*60}\n\n")

    # Summary header
    lines.append("SUMMARY\n")
    lines.append(f"Total ideas: {len(ideas)}\n")
    lines.append(f"Opinion: {opinion_count} | Educational: {educational_count}\n")

    # Top 3 outlier-inspired ideas
    outlier_ideas = [i for i in ideas if "outlier" in i.get("proof_of_concept", "").lower()
                     or "outperform" in i.get("proof_of_concept", "").lower()][:3]
    if outlier_ideas:
        lines.append("\nTop 3 Outlier-Inspired Ideas:\n")
        for i, idea in enumerate(outlier_ideas, 1):
            lines.append(f"  {i}. {idea['video_idea']}\n")

    lines.append(f"\n{'-'*40}\n\n")

    # Ideas organized by topic tag
    tag_order = [
        "AI & Future",
        "Business Psychology",
        "Unconventional Thinking",
        "Ambition & Mindset",
        "Marketing & Consumer Behavior",
    ]

    for tag in tag_order:
        group = topic_groups.get(tag, [])
        if not group:
            continue

        lines.append(f"\n{'─'*40}\n")
        lines.append(f"📌 {tag} ({len(group)} ideas)\n")
        lines.append(f"{'─'*40}\n\n")

        for idx, idea in enumerate(group, 1):
            lines.append(f"{idx}. Video Idea: {idea['video_idea']}\n")
            lines.append(f"   Why it works for me: {idea['why_it_works']}\n")
            lines.append(f"   Proof of concept: {idea['proof_of_concept']}\n")
            lines.append(f"   Content type: {idea['content_type']}\n\n")

    return "".join(lines)


def append_to_google_doc(ideas, week_date=None):
    """Append the weekly ideas to the Google Doc."""
    creds = get_google_credentials()
    service = build("docs", "v1", credentials=creds)

    # Get current document to find end index
    doc = service.documents().get(documentId=GOOGLE_DOC_ID).execute()
    end_index = doc["body"]["content"][-1]["endIndex"] - 1

    # Build content
    content = build_doc_content(ideas, week_date)

    # Append content
    requests = [
        {
            "insertText": {
                "location": {"index": end_index},
                "text": content,
            }
        }
    ]

    result = service.documents().batchUpdate(
        documentId=GOOGLE_DOC_ID,
        body={"requests": requests},
    ).execute()

    doc_url = f"https://docs.google.com/document/d/{GOOGLE_DOC_ID}/edit"
    print(f"[Google Doc] Successfully appended {len(ideas)} ideas")
    print(f"  Doc URL: {doc_url}")

    return doc_url


if __name__ == "__main__":
    # Test with sample ideas
    sample_ideas = [
        {
            "video_idea": "Test Idea",
            "why_it_works": "Test reason",
            "proof_of_concept": "Outlier video proof",
            "content_type": "Opinion",
            "topic_tag": "AI & Future",
        }
    ]
    content = build_doc_content(sample_ideas)
    print(content)

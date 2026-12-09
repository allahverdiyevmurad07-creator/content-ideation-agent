"""Email notification module.

Sends Gmail notification when the weekly content ideas are ready.
Uses Gmail App Password for SMTP authentication.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from config import GMAIL_ADDRESS, GMAIL_APP_PASSWORD, AIRTABLE_BASE_ID

# Where the summary and failure alerts go (defaults to the sending address).
NOTIFY_TO = os.getenv("NOTIFY_EMAIL") or GMAIL_ADDRESS


AIRTABLE_URL = f"https://airtable.com/{AIRTABLE_BASE_ID}"


def send_notification(idea_count=50, week_date=None):
    """Send email notification that ideas are ready in Airtable."""
    subject = f"Your {idea_count} new content ideas are ready"

    html_body = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
        <h2 style="color: #1a1a1a;">Weekly Content Ideas Ready</h2>
        <p style="color: #333; font-size: 16px; line-height: 1.6;">
            Your content ideation agent just finished researching YouTube, TikTok, and Instagram.
        </p>
        <p style="color: #333; font-size: 16px; line-height: 1.6;">
            <strong>{idea_count} curated video ideas</strong> have been added to your Airtable base, organized by topic.
        </p>
        <p style="margin: 30px 0;">
            <a href="{AIRTABLE_URL}" style="background: #1a1a1a; color: #fff; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: 600;">
                Open Airtable
            </a>
        </p>
        <p style="color: #666; font-size: 14px;">
            Week of: {week_date or 'this week'}<br>
            Ideas breakdown: ~60% opinion, ~40% educational<br>
            Sources: YouTube, TikTok, Instagram (outliers + niche search)
        </p>
        <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
        <p style="color: #999; font-size: 12px;">
            Sent by your Content Ideation Agent (Module 1)
        </p>
    </div>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = GMAIL_ADDRESS
    msg["To"] = NOTIFY_TO

    plain_text = f"""Weekly Content Ideas Ready

Your content ideation agent just finished researching YouTube, TikTok, and Instagram.

{idea_count} curated video ideas have been added to your Airtable base, organized by topic.

Open Airtable: {AIRTABLE_URL}

Week of: {week_date or 'this week'}
Ideas breakdown: ~60% opinion, ~40% educational
Sources: YouTube, TikTok, Instagram (outliers + niche search)
"""

    msg.attach(MIMEText(plain_text, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.send_message(msg)

        print(f"[Notify] Email sent to {NOTIFY_TO}")
        print(f"  Subject: {subject}")
        return True
    except Exception as e:
        print(f"[Notify] Email failed: {e}")
        return False


def send_failure_notification(reason="Unknown error", week_date=None):
    """Alert that the weekly run failed, so it never fails silently."""
    subject = "[ALERT] Content Ideation Agent — weekly run FAILED"

    log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "data")
    plain_text = f"""Your weekly content ideation run did NOT complete.

Week of: {week_date or 'this week'}
Reason: {reason}

No new ideas were written to Airtable. Check the latest dated log in:
{os.path.abspath(log_dir)}
"""

    msg = MIMEText(plain_text, "plain")
    msg["Subject"] = subject
    msg["From"] = GMAIL_ADDRESS
    msg["To"] = NOTIFY_TO

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            server.send_message(msg)
        print(f"[Notify] Failure alert sent")
        return True
    except Exception as e:
        print(f"[Notify] Failure alert could not be sent: {e}")
        return False


if __name__ == "__main__":
    send_notification(idea_count=50, week_date="May 25, 2026")

#!/bin/bash
# Content Ideation Agent — Weekly Runner
# Pipeline: research → score → generate → publish → notify
#
# Launched by launchd several times on Sunday (plus a Monday fallback). The
# marker logic below makes every extra fire a cheap no-op once the week has
# succeeded, so it effectively "retries through the day" if the Mac was asleep
# at the first slot, and pings you once if the whole week is missed.

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR" || exit 1

# We do NOT `source .env` here — config.py loads it via python-dotenv, which
# parses spaces/quotes safely. A malformed .env line can no longer abort the run.

PYTHON="$PROJECT_DIR/venv/bin/python"
DATA_DIR="$PROJECT_DIR/data"
mkdir -p "$DATA_DIR"

WEEK="$(date +%G-W%V)"                       # ISO year-week, e.g. 2026-W23
SUCCESS_MARK="$DATA_DIR/.last_success_week"
NOTIFY_MARK="$DATA_DIR/.failure_notified_week"
LOG="$DATA_DIR/run_$(date +%Y-%m-%d).log"

# Already produced ideas this week? Every later retry/fallback fire is a no-op.
if [ -f "$SUCCESS_MARK" ] && [ "$(cat "$SUCCESS_MARK")" = "$WEEK" ]; then
    echo "[run.sh] Ideas already generated for $WEEK — nothing to do." >> "$LOG"
    exit 0
fi

# Bi-weekly cadence (2026-06-21): also skip if the last success was within
# the past 13 days. Uses the success-marker file's mtime as the timestamp.
if [ -f "$SUCCESS_MARK" ]; then
    AGE_DAYS=$(( ($(date +%s) - $(stat -f %m "$SUCCESS_MARK")) / 86400 ))
    if [ "$AGE_DAYS" -lt 13 ]; then
        echo "[run.sh] Bi-weekly cadence: last success ${AGE_DAYS}d ago (<13). Skipping." >> "$LOG"
        exit 0
    fi
fi

# Attempt the pipeline. PIPESTATUS[0] is python's real exit code (not tee's).
"$PYTHON" "$PROJECT_DIR/src/main.py" 2>&1 | tee -a "$LOG"
STATUS=${PIPESTATUS[0]}

if [ "$STATUS" -eq 0 ]; then
    echo "$WEEK" > "$SUCCESS_MARK"
    rm -f "$NOTIFY_MARK"
    echo "[run.sh] Success — marked $WEEK complete." >> "$LOG"
    exit 0
fi

echo "[run.sh] Attempt failed (status $STATUS) for $WEEK." >> "$LOG"

# Stay quiet on daytime retries; alert only in the final window of the week,
# and at most once per week, so you're told only if the week is truly missed.
DOW="$(date +%u)"    # 1=Mon ... 7=Sun
HOUR="$(date +%H)"   # 00-23
FINAL_WINDOW=0
if [ "$DOW" -eq 1 ]; then
    FINAL_WINDOW=1                            # Monday fallback
elif [ "$DOW" -eq 7 ] && [ "$HOUR" -ge 22 ]; then
    FINAL_WINDOW=1                            # last Sunday slot
fi

ALREADY_NOTIFIED=0
if [ -f "$NOTIFY_MARK" ] && [ "$(cat "$NOTIFY_MARK")" = "$WEEK" ]; then
    ALREADY_NOTIFIED=1
fi

if [ "$FINAL_WINDOW" -eq 1 ] && [ "$ALREADY_NOTIFIED" -eq 0 ]; then
    "$PYTHON" "$PROJECT_DIR/src/notify_failure.py" \
        "Weekly run did not complete after all Sunday retries (week $WEEK). Reply so I can run it manually." \
        >> "$LOG" 2>&1
    echo "$WEEK" > "$NOTIFY_MARK"
    echo "[run.sh] Failure alert sent for $WEEK." >> "$LOG"
fi

exit "$STATUS"

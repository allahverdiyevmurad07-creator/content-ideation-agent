"""Transcribe the top Instagram outlier reels locally with Parakeet (free, on-device).

Added 2026-10-15 so idea generation sees what outlier videos actually SAY, not just their captions.
Strictly optional: any failure (no parakeet-mlx, a download error, a timeout) skips that reel and the
pipeline carries on. Total time is capped so a slow run can't block the weekly job.
"""

import os
import time
import shutil
import tempfile
import subprocess
import requests

PARAKEET = os.path.expanduser("~/.local/bin/parakeet-mlx")
ENV_PATH = "/opt/homebrew/bin:" + os.path.expanduser("~/.local/bin") + ":/usr/local/bin:/usr/bin:/bin"
MAX_REELS = 25
PER_REEL_TIMEOUT = 180      # seconds
TOTAL_BUDGET = 20 * 60      # seconds


def transcribe_top_outliers(videos, max_reels=MAX_REELS):
    """Adds video["transcript"] to the top outlier reels (by outlier ratio). Returns how many succeeded."""
    if not os.path.exists(PARAKEET):
        print("[Transcribe] parakeet-mlx not found; skipping transcripts")
        return 0

    picks = sorted(
        [v for v in videos if v.get("platform") == "instagram" and v.get("is_outlier") and v.get("video_url")],
        key=lambda v: v.get("outlier_ratio") or 0, reverse=True,
    )[:max_reels]
    if not picks:
        return 0

    print(f"[Transcribe] Transcribing {len(picks)} outlier reels locally...")
    work = tempfile.mkdtemp(prefix="ideation-transcripts-")
    env = dict(os.environ, PATH=ENV_PATH)
    started, done = time.time(), 0
    try:
        for i, v in enumerate(picks, 1):
            if time.time() - started > TOTAL_BUDGET:
                print("  ! Time budget reached; stopping transcripts")
                break
            mp4 = os.path.join(work, f"r{i}.mp4")
            try:
                r = requests.get(v["video_url"], timeout=60)
                r.raise_for_status()
                with open(mp4, "wb") as f:
                    f.write(r.content)
                subprocess.run(
                    [PARAKEET, mp4, "--output-format", "txt", "--output-dir", work],
                    env=env, timeout=PER_REEL_TIMEOUT, check=True,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                with open(os.path.join(work, f"r{i}.txt")) as f:
                    text = " ".join(f.read().split())
                if text:
                    v["transcript"] = text[:2500]
                    done += 1
            except Exception as e:
                print(f"  ✗ {v.get('channel')} reel skipped ({type(e).__name__})")
            finally:
                if os.path.exists(mp4):
                    os.remove(mp4)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(f"[Transcribe] {done} transcripts in {int(time.time() - started)}s")
    return done

# Content ideation agent

I make short videos about business and consumer psychology. Coming up with ideas meant scrolling Instagram and YouTube for hours, trying to remember which videos were doing unusually well and why. So I built this pipeline with Claude Code. Every two weeks it researches the creators I follow, finds the videos that beat their own average, transcribes the best ones, and has Claude turn that research into about 32 scored video ideas in my Airtable. Then it emails me. If a run fails, it tells me instead of failing silently.

It has been running on a schedule on my Mac since summer 2026.

## How it works

```
run.sh  ->  src/main.py
             1. research   researchers/instagram.py, researchers/youtube.py
             2. transcribe researchers/transcribe_outliers.py
             3. score      scoring/filter.py
             4. generate   researchers/idea_generator.py   (Claude API)
             5. publish    output/airtable.py, output/json_export.py
             6. notify     output/notifier.py
```

1. **Research.**
   - **Instagram:** about 30 creator profiles and my own account in one Apify scraper run, plus 10 more accounts per run from a rotating "discovery" pool so the whole pool is covered every few runs without the cost going up (about $2 a run).
   - **YouTube:** the YouTube Data API, for a few seed channels and niche searches.
2. **Find outliers.** For each creator, a reel's views are compared to that creator's own median (Instagram) or channel average (YouTube). A video that does 2x or more of its creator's usual is an outlier. That's a much stronger "this angle works" signal than raw views.
3. **Transcribe the best ones.** The top Instagram outliers are downloaded and transcribed locally with Parakeet, so Claude sees what was actually said, not just the caption.
4. **Score.** `scoring/filter.py` ranks everything: outliers and strong opinion or psychology angles go up; generic "5 ways to…" and morning-routine content goes down.
5. **Generate.** Claude gets the research summary and my content rules (`prompts/content_identity.py`) and works in two passes: first a wide list of candidate ideas, then a strict selection down to about 32.
6. **Publish.** Ideas are written to Airtable. Titles already in the table are skipped, so ideas never repeat across runs. A JSON copy is saved too.
7. **Notify.** An email says how many ideas were added, with a link.

## Scheduling and reliability

launchd starts `run.sh` several times every Sunday, plus once on Monday as a fallback. `run.sh`:

- writes a "success" marker for the week, so every later start that week does nothing;
- skips the run if the last success was less than 13 days ago (this makes it every two weeks);
- if every attempt fails, it sends **one** failure email in the last slot, so I'm told only when a run has really been missed, not on every retry.

## How I check that it works

- Every run writes a dated log with counts per step (profiles scraped, outliers found, ideas generated, ideas written).
- After each run I read the new ideas in Airtable. If they're weak, I change the scoring or the prompt, not the output.
- `main.py --reuse-research` reruns only the Claude part on the last research, so I can test a prompt change without paying for scraping again. `main.py --ideas N` makes a different number of ideas for a one-off run.

## Problems I hit and what I changed

- **The Mac was asleep at the scheduled time**, so the run never happened and I didn't know. That's why it now starts several times on Sunday, keeps a success marker, and sends a failure email if the week is missed.
- **One badly formatted line in `.env` stopped the whole run** when the shell script loaded it. Now the Python side loads `.env` with python-dotenv instead, which handles that safely.
- **Apify's free monthly limit ran out mid-month.** Now a second account's token is tried, and if both fail, a Claude web-search fallback still gives the run some Instagram signal.
- **Transcription can fail** (a model missing, a download error, a timeout). It's optional by design: a failed reel is skipped and the run continues.
- **TikTok and hashtag search added noise, not ideas.** I removed them (October 2026) and switched to a fixed list of creators I trust, read by direct profile link.
- **YouTube's daily quota.** Quota errors are detected and research stops cleanly with what it already has, instead of crashing.

## Setup

```
python3 -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example src/.env   # fill in your own keys
./run.sh
```

You need your own keys for YouTube Data API, Apify, Anthropic and Airtable, and a Gmail app password for the emails. Transcription needs `parakeet-mlx` (Apple Silicon); without it the run just skips transcripts.

The creator lists and my content rules are in `src/config.py` and `src/prompts/content_identity.py`. Change those to make it work for your own niche.

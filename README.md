# PCOS / PCOD / PMOS Trends Agent

An AI agent that scans public PCOS/PCOD/PMOS community discussion and news, uses a
Cursor agent to cluster the week's top items into trending topics and extract the
questions people are asking, and publishes a static webpage.

> ⚠️ **Not medical advice.** This tool summarizes public community discussion.
> It is not a substitute for a qualified healthcare professional.

**Live digest (GitHub Pages):** https://neha.github.io/pcos-trends-agent/

![Weekly digest webpage](docs/screenshot.png)

## About

PCOS (Polycystic Ovary Syndrome) / PCOD / PMOS (Polyendocrine Metabolic Ovarian
Syndrome) communities are large, active, and full of lived-experience
discussion — but that signal is scattered across hundreds of posts a week and
hard to keep up with. This project distills it into a single, glanceable weekly
page.

**What it does**

- **Listens** to recent PCOS/PCOD/PMOS subreddit posts (via Arctic Shift archive +
  Reddit RSS fallbacks) plus Google News RSS — no Reddit API keys required.
  Read-only; it never posts, comments, or votes.
- **Understands** them with a Cursor agent, grouping semantically similar items
  into 5–7 trending topics and pulling out the 8–10 questions people are
  actually asking — in warm, plain language, never as medical advice.
- **Publishes** the result as a clean, self-contained static webpage that can be
  opened locally or auto-deployed weekly (Mondays) to GitHub Pages.

**Who it's for** — anyone wanting a fast weekly pulse on what the PCOS/PCOD/PMOS
community is discussing: people managing the condition, support-community
moderators, or health content creators looking for real questions to address.

**Design goals** — cheap (one Cursor agent call per run; fetch is free), simple
(a three-step file-based pipeline, no server or database), and safe (secrets
stay in `.env`, all published text is HTML-escaped, and every output carries a
not-medical-advice disclaimer).

## How it works

```
fetch.py   →  raw_posts.json   (Arctic Shift / Reddit RSS + Google News RSS)
analyze.py →  digest.json      (Cursor agent clusters + summarizes)
render.py  →  index.html       (static page, no LLM, free;
                                compares vs previous_digest.json)
```

`run.py` runs all three in order. The page includes a brief **Since last publish**
section (new / continued / dropped topics, post coverage, question counts) and a
right-hand **Timeline** of past publish dates. Each publish is also saved under
`archives/YYYY-MM-DD.html` so readers can move between weeks.

## Setup

1. **Install dependencies** (Python 3.10+):
   ```bash
   pip install -r requirements.txt
   ```

2. **Cursor API key** — https://cursor.com/dashboard/api  
   (This is the only key you need. Fetching uses public endpoints.)

3. **Create your `.env`** from the template and fill it in:
   ```bash
   cp .env.example .env
   ```

## Run it

**First-time setup** (once):

```bash
python -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt                     # install dependencies
cp .env.example .env                                # then edit .env with your Cursor API key
```

**Run the full pipeline:**

```bash
python run.py
```

This runs all three steps in order and produces `index.html` in the project
root. Open it in any browser to view the digest:

```bash
open index.html        # macOS
# xdg-open index.html  # Linux
```

**Run a single step** (each reads the previous step's output file):

```bash
python fetch.py     # → raw_posts.json   (pull posts; no API key)
python analyze.py   # → digest.json      (Cursor agent clusters + summarizes)
python render.py    # → index.html       (build the static page, no LLM)
```

### Where the data goes

| Output | Committed? | Purpose |
|---|---|---|
| `raw_posts.json` | No (gitignored) | Intermediate — raw posts + news |
| `digest.json` | No (gitignored) | Intermediate — Cursor agent's structured summary |
| `previous_digest.json` | No (gitignored; also published to Pages) | Last digest, used for the “Since last publish” comparison |
| `timeline.json` | No (gitignored; also published to Pages) | Ordered list of publish dates for the right-hand timeline |
| `archives/` | No (gitignored; also published to Pages) | Dated HTML snapshots linked from the timeline |
| `index.html` | Optional | The final page — the only file meant to be published |

`raw_posts.json` and `digest.json` are regenerated on every run and stay local.
The self-contained `index.html` is the only artifact you publish — open it
locally, or let the GitHub Actions workflow deploy it to GitHub Pages (see
below).

## Configuration

Non-secret settings live in `config.py` — subreddits, how many posts to pull,
the time window, news query, and which Cursor model to use (default
`composer-2.5`; set `CURSOR_MODEL = "auto"` to let the server pick).

## Cost

The only paid step is the one weekly Cursor agent call (billed against your
Cursor usage). Fetching and static hosting are free at this scale.

## Automated weekly runs (GitHub Actions + Pages)

`.github/workflows/daily.yml` runs the pipeline every Monday at 08:00 UTC and
deploys `index.html` to GitHub Pages.

After a successful deploy, the digest is published at:

**https://neha.github.io/pcos-trends-agent/**

1. Push this repo to GitHub.
2. Add `CURSOR_API_KEY` under **Settings → Secrets and variables → Actions**.
3. Enable Pages under **Settings → Pages → Source: GitHub Actions**.

To run locally on a schedule instead, use cron (Mondays at 08:00):
```bash
0 8 * * 1 cd /path/to/pcos-trends-agent && python run.py
```

## Contributing

Contributions are welcome. A good path:

1. Fork the repo and create a branch from `main`.
2. Make a focused change (config, fetch sources, prompt, or docs).
3. Test locally with `python run.py` (or the relevant single step).
4. Open a pull request describing what changed and why.

Please keep the medical disclaimer intact, do not commit secrets (`.env`), and
avoid committing generated intermediates (`raw_posts.json`, `digest.json`)
unless there is a clear reason. For larger ideas (new sources, digest schema
changes), open an issue first so we can align on approach.

## License

This project is licensed under the [MIT License](LICENSE).

## Files

| File | Purpose |
|---|---|
| `.env.example` | Template for secrets — copy to `.env` |
| `config.py` | Loads secrets; holds tunable settings |
| `fetch.py` | Step 1: pull posts (Arctic Shift / RSS / news; no Reddit key) |
| `analyze.py` | Step 2: Cursor agent clustering + summarization |
| `render.py` | Step 3: build the HTML page |
| `run.py` | Runs all three steps |
| `LICENSE` | MIT license |
| `docs/screenshot.png` | README screenshot of the digest page |

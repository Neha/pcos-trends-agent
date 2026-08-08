"""Central configuration. Loads secrets from .env and defines tunable settings.

Secrets live in .env (see .env.example). Everything else is a plain constant
here so you can tweak behavior without touching the scripts.
"""

import os

from dotenv import load_dotenv

# Load .env from the project root into environment variables.
load_dotenv()


def require(name: str) -> str:
    """Return an env var or raise a clear error if it's missing."""
    value = os.environ.get(name)
    if not value or value.startswith("your_"):
        raise SystemExit(
            f"Missing config: {name}. Copy .env.example to .env and fill it in."
        )
    return value


def cursor_api_key() -> str:
    """Cursor API key — only needed for analyze.py, not for fetching."""
    return require("CURSOR_API_KEY")


# ── Tunable settings (edit freely) ──

# Descriptive User-Agent for public HTTP requests (Reddit rejects empty/default UAs).
USER_AGENT = "pcos-trends-agent/0.2 (weekly digest; educational)"

# Subreddits to scan via public JSON / PullPush fallback.
SUBREDDITS = ["PCOS", "PCOD", "TTC_PCOS", "PcosIndia", "PCOSloseit"]

# How many top posts to pull per subreddit.
POSTS_PER_SUB = 40

# Reddit sort window for "trending": "day", "week", or "month".
TIME_FILTER = "week"

# Google News RSS query + how many articles to keep.
NEWS_QUERY = "PCOS OR PCOD"
NEWS_LIMIT = 20

# Cursor model for analyze.py. "composer-2.5" is the usual default; "auto" lets
# the server pick. List available IDs with: python -c "from cursor_sdk import Cursor; print([m.id for m in Cursor.models.list()])"
CURSOR_MODEL = "composer-2.5"

# File paths (kept in the project root).
RAW_POSTS_FILE = "raw_posts.json"
DIGEST_FILE = "digest.json"
PREVIOUS_DIGEST_FILE = "previous_digest.json"
TIMELINE_FILE = "timeline.json"
ARCHIVE_DIR = "archives"
OUTPUT_HTML = "index.html"

# Published site base — used to pull previous digest / timeline / archives in CI.
PAGES_BASE_URL = "https://neha.github.io/pcos-trends-agent"
PREVIOUS_DIGEST_URL = f"{PAGES_BASE_URL}/previous_digest.json"
TIMELINE_URL = f"{PAGES_BASE_URL}/timeline.json"

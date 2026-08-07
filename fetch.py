"""Step 1 — Fetch trending PCOS/PCOD posts (no API keys).

Pulls:
  1. Recent Reddit posts via Arctic Shift (free archive API).
  2. Reddit public Atom RSS as fallback.
  3. Google News RSS for PCOS/PCOD headlines.

Also tries Reddit JSON / PullPush if the above fail.
Writes raw_posts.json. Read-only; never posts or comments.
"""

from __future__ import annotations

import datetime
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import config

_HEADERS = {
    "User-Agent": config.USER_AGENT,
    "Accept": "application/json, application/atom+xml, application/rss+xml, */*",
}

_TAG_RE = re.compile(r"<[^>]+>")


def _get(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _strip_html(text: str) -> str:
    return _TAG_RE.sub("", text or "").strip()


def _week_ago() -> datetime.datetime:
    return datetime.datetime.now(tz=datetime.timezone.utc) - datetime.timedelta(days=7)


def _normalize_reddit(item: dict, sub: str) -> dict:
    permalink = item.get("permalink") or ""
    if permalink.startswith("/"):
        url = f"https://reddit.com{permalink}"
    else:
        url = item.get("url") or f"https://reddit.com/r/{sub}"
    created = item.get("created_utc") or time.time()
    return {
        "id": str(item.get("id") or item.get("fullname") or url),
        "subreddit": sub,
        "source": "reddit",
        "title": item.get("title") or "(no title)",
        "body": (item.get("selftext") or "")[:2000],
        "score": int(item.get("score") or 0),
        "num_comments": int(item.get("num_comments") or 0),
        "url": url,
        "created": datetime.datetime.fromtimestamp(
            float(created), tz=datetime.timezone.utc
        ).isoformat(),
    }


def fetch_arctic_shift(sub: str, limit: int) -> list[dict]:
    """Free Reddit archive API — no key. Returns recent posts."""
    params = urllib.parse.urlencode({"subreddit": sub, "limit": min(limit, 100)})
    url = f"https://arctic-shift.photon-reddit.com/api/posts/search?{params}"
    data = json.loads(_get(url))
    items = data.get("data") or []
    posts = [_normalize_reddit(item, sub) for item in items]
    cutoff = _week_ago().isoformat()
    recent = [p for p in posts if p["created"] >= cutoff]
    return recent or posts  # if clock skew / empty filter, keep what we got


def fetch_reddit_rss(sub: str, limit: int) -> list[dict]:
    """Public Reddit Atom feed — no key."""
    url = f"https://www.reddit.com/r/{sub}/.rss"
    raw = _get(url)
    root = ET.fromstring(raw)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    posts: list[dict] = []
    for entry in root.findall("a:entry", ns)[:limit]:
        title = (entry.findtext("a:title", default="", namespaces=ns) or "").strip()
        link_el = entry.find("a:link", ns)
        link = link_el.get("href") if link_el is not None else ""
        content = entry.findtext("a:content", default="", namespaces=ns) or ""
        updated = entry.findtext("a:updated", default="", namespaces=ns) or ""
        entry_id = entry.findtext("a:id", default="", namespaces=ns) or link
        if not title or not link:
            continue
        try:
            created = datetime.datetime.fromisoformat(updated.replace("Z", "+00:00"))
        except ValueError:
            created = datetime.datetime.now(tz=datetime.timezone.utc)
        posts.append(
            {
                "id": entry_id.split("/")[-1] if "/" in entry_id else entry_id,
                "subreddit": sub,
                "source": "reddit",
                "title": title,
                "body": _strip_html(content)[:2000],
                "score": 0,
                "num_comments": 0,
                "url": link,
                "created": created.isoformat(),
            }
        )
    return posts


def fetch_reddit_json(sub: str, limit: int) -> list[dict]:
    url = (
        f"https://www.reddit.com/r/{sub}/top.json"
        f"?t={config.TIME_FILTER}&limit={limit}&raw_json=1"
    )
    data = json.loads(_get(url))
    children = data.get("data", {}).get("children", [])
    return [_normalize_reddit(c.get("data", {}), sub) for c in children if c.get("data")]


def fetch_pullpush(sub: str, limit: int) -> list[dict]:
    params = urllib.parse.urlencode(
        {
            "subreddit": sub,
            "size": min(limit, 100),
            "sort": "desc",
            "sort_type": "score",
            "after": int(_week_ago().timestamp()),
        }
    )
    url = f"https://api.pullpush.io/reddit/search/submission/?{params}"
    data = json.loads(_get(url))
    return [_normalize_reddit(item, sub) for item in (data.get("data") or [])]


def fetch_subreddit(sub: str, limit: int) -> list[dict]:
    strategies = (
        ("Arctic Shift", fetch_arctic_shift),
        ("Reddit RSS", fetch_reddit_rss),
        ("Reddit JSON", fetch_reddit_json),
        ("PullPush", fetch_pullpush),
    )
    for name, fn in strategies:
        try:
            posts = fn(sub, limit)
            if posts:
                print(f"  r/{sub}: {len(posts)} via {name}")
                return posts
            print(f"  r/{sub}: {name} empty")
        except Exception as e:
            print(f"  r/{sub}: {name} failed ({e})")
    return []


def fetch_google_news(limit: int) -> list[dict]:
    query = urllib.parse.quote_plus(config.NEWS_QUERY)
    url = (
        f"https://news.google.com/rss/search?q={query}"
        f"&hl=en-US&gl=US&ceid=US:en"
    )
    try:
        raw = _get(url)
    except Exception as e:
        print(f"  news: skipped ({e})")
        return []

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        print(f"  news: bad RSS ({e})")
        return []

    items: list[dict] = []
    for item in root.findall("./channel/item")[:limit]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        description = _strip_html(item.findtext("description") or "")
        pub = item.findtext("pubDate") or ""
        try:
            created = datetime.datetime.strptime(
                pub, "%a, %d %b %Y %H:%M:%S %Z"
            ).replace(tzinfo=datetime.timezone.utc)
        except ValueError:
            created = datetime.datetime.now(tz=datetime.timezone.utc)

        if not title or not link:
            continue
        items.append(
            {
                "id": f"news-{abs(hash(link))}",
                "subreddit": "google_news",
                "source": "news",
                "title": title,
                "body": description[:2000],
                "score": 0,
                "num_comments": 0,
                "url": link,
                "created": created.isoformat(),
            }
        )
    return items


def fetch_posts() -> list[dict]:
    posts: list[dict] = []

    for sub in config.SUBREDDITS:
        batch = fetch_subreddit(sub, config.POSTS_PER_SUB)
        posts.extend(batch)
        print(f"  running total: {len(posts)}")
        time.sleep(0.5)

    news = fetch_google_news(config.NEWS_LIMIT)
    posts.extend(news)
    print(f"  news: {len(news)} articles (running total {len(posts)})")

    posts.sort(key=lambda x: x["score"] + x["num_comments"], reverse=True)

    seen: set[str] = set()
    unique: list[dict] = []
    for p in posts:
        if p["url"] in seen:
            continue
        seen.add(p["url"])
        unique.append(p)
    return unique


def main() -> None:
    print("Fetching posts (Arctic Shift / Reddit RSS + Google News)...")
    posts = fetch_posts()
    with open(config.RAW_POSTS_FILE, "w") as f:
        json.dump(posts, f, indent=2)
    print(f"Wrote {len(posts)} posts to {config.RAW_POSTS_FILE}")


if __name__ == "__main__":
    main()

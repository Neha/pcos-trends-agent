"""Step 3 — Render digest.json into a static index.html page.

No LLM, no cost. Produces a self-contained HTML file you can host anywhere
(GitHub Pages, Netlify, S3) or open locally.

Also compares against the previous publish and maintains a right-hand publish
timeline with dated archive pages users can navigate.
"""

from __future__ import annotations

import datetime
import html
import json
import os
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request

import config

_TIMELINE_START = "<!-- TIMELINE_START -->"
_TIMELINE_END = "<!-- TIMELINE_END -->"
_REDDIT_SUB_RE = re.compile(r"reddit\.com/r/([^/?#]+)", re.IGNORECASE)

# Small inline brand marks — kept as SVG so the page stays self-contained.
_ICON_REDDIT = (
    '<svg class="source-icon" viewBox="0 0 20 20" aria-hidden="true">'
    '<circle cx="10" cy="10" r="10" fill="#FF4500"/>'
    '<circle cx="7.2" cy="10.2" r="1.35" fill="#fff"/>'
    '<circle cx="12.8" cy="10.2" r="1.35" fill="#fff"/>'
    '<path d="M7.4 12.3c.7.7 1.6 1.05 2.6 1.05s1.9-.35 2.6-1.05" '
    'fill="none" stroke="#fff" stroke-width="1.2" stroke-linecap="round"/>'
    "</svg>"
)
_ICON_NEWS = (
    '<svg class="source-icon" viewBox="0 0 20 20" aria-hidden="true">'
    '<rect width="20" height="20" rx="4" fill="#1a73e8"/>'
    '<path d="M4.5 5.5h11v1.4H4.5zm0 3.2h7.5v1.4H4.5zm0 3.2h11v1.4H4.5z" fill="#fff"/>'
    "</svg>"
)
_ICON_WEB = (
    '<svg class="source-icon" viewBox="0 0 20 20" aria-hidden="true">'
    '<circle cx="10" cy="10" r="10" fill="#6b7280"/>'
    '<path d="M10 3.2a6.8 6.8 0 100 13.6 6.8 6.8 0 000-13.6zm0 1.3c.9 1.1 1.5 2.7 1.7 4.5H8.3'
    'C8.5 7.2 9.1 5.6 10 4.5zm-3.5 5.8h7c-.2 1.8-.8 3.4-1.7 4.5-.9-1.1-1.5-2.7-1.8-4.5H6.5'
    'c.3 1.8.9 3.4 1.8 4.5C7.3 13.7 6.7 12.1 6.5 10.3z" fill="#fff"/>'
    "</svg>"
)


def esc(s: str) -> str:
    """Escape text so post titles/questions can't break the HTML."""
    return html.escape(str(s))


def source_label(url: str) -> tuple[str, str]:
    """Return (kind, display name) for a source URL — e.g. ('reddit', 'r/PCOS')."""
    parsed = urllib.parse.urlparse(url or "")
    host = (parsed.netloc or "").lower().removeprefix("www.")
    path = parsed.path or ""

    if "reddit.com" in host:
        match = _REDDIT_SUB_RE.search(f"{host}{path}")
        if match:
            return "reddit", f"r/{match.group(1)}"
        return "reddit", "Reddit"

    if "news.google." in host or host.endswith("google.com") and "/rss/" in path:
        return "news", "Google News"

    if host:
        # Fall back to a tidy site name (e.g. bbc.com → bbc.com).
        return "web", host

    return "web", "Link"


def source_chip_html(url: str) -> str:
    """Anchor chip with a small logo + origin name."""
    kind, label = source_label(url)
    icon = {"reddit": _ICON_REDDIT, "news": _ICON_NEWS}.get(kind, _ICON_WEB)
    return (
        f'<a class="source-chip" href="{esc(url)}" title="{esc(label)}">'
        f"{icon}<span>{esc(label)}</span></a>"
    )


def _http_get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": config.USER_AGENT, "Accept": "*/*"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def load_previous_digest() -> dict | None:
    """Load the last published digest from disk, else from GitHub Pages."""
    try:
        with open(config.PREVIOUS_DIGEST_FILE) as f:
            data = json.load(f)
        if isinstance(data, dict) and "trending_topics" in data:
            print(f"  previous digest: {config.PREVIOUS_DIGEST_FILE}")
            return data
    except (OSError, json.JSONDecodeError):
        pass

    try:
        data = json.loads(_http_get(config.PREVIOUS_DIGEST_URL))
        if isinstance(data, dict) and "trending_topics" in data:
            print(f"  previous digest: {config.PREVIOUS_DIGEST_URL}")
            return data
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, ValueError) as e:
        print(f"  previous digest: unavailable ({e})")

    return None


def compare_digests(current: dict, previous: dict | None) -> str:
    """Return a short plain-language summary of changes vs the last publish."""
    if not previous:
        return "First publish — nothing to compare yet."

    cur_topics = {
        str(t.get("topic", "")).casefold(): t for t in current.get("trending_topics", [])
    }
    prev_topics = {
        str(t.get("topic", "")).casefold(): t for t in previous.get("trending_topics", [])
    }
    cur_keys = set(cur_topics)
    prev_keys = set(prev_topics)

    new_n = len(cur_keys - prev_keys)
    continued_n = len(cur_keys & prev_keys)
    dropped_n = len(prev_keys - cur_keys)

    cur_posts = sum(int(t.get("post_count") or 0) for t in current.get("trending_topics", []))
    prev_posts = sum(int(t.get("post_count") or 0) for t in previous.get("trending_topics", []))
    post_delta = cur_posts - prev_posts
    post_delta_txt = f"{post_delta:+d}" if post_delta != 0 else "no change"

    cur_q = len(current.get("top_questions") or [])
    prev_q = len(previous.get("top_questions") or [])
    q_delta = cur_q - prev_q
    q_delta_txt = f"{q_delta:+d}" if q_delta != 0 else "same count"

    return (
        f"{new_n} new topic{'s' if new_n != 1 else ''}, "
        f"{continued_n} continued, "
        f"{dropped_n} no longer listed"
        f" · posts covered {prev_posts} → {cur_posts} ({post_delta_txt})"
        f" · questions {prev_q} → {cur_q} ({q_delta_txt})"
    )


def load_timeline() -> list[str]:
    """Load publish dates (YYYY-MM-DD), newest first — local file or Pages."""
    dates: list[str] = []
    try:
        with open(config.TIMELINE_FILE) as f:
            data = json.load(f)
        if isinstance(data, list):
            dates = [str(d) for d in data]
            print(f"  timeline: {config.TIMELINE_FILE} ({len(dates)} entries)")
    except (OSError, json.JSONDecodeError):
        try:
            data = json.loads(_http_get(config.TIMELINE_URL))
            if isinstance(data, list):
                dates = [str(d) for d in data]
                print(f"  timeline: {config.TIMELINE_URL} ({len(dates)} entries)")
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            TimeoutError,
            json.JSONDecodeError,
            ValueError,
        ) as e:
            print(f"  timeline: unavailable ({e})")

    # Keep ISO-looking dates only, unique, newest first.
    cleaned = sorted({d for d in dates if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d)}, reverse=True)
    return cleaned


def sync_archives_from_pages(dates: list[str]) -> None:
    """Download any missing archive HTML from the live Pages site."""
    os.makedirs(config.ARCHIVE_DIR, exist_ok=True)
    for date in dates:
        path = os.path.join(config.ARCHIVE_DIR, f"{date}.html")
        if os.path.exists(path):
            continue
        url = f"{config.PAGES_BASE_URL}/archives/{date}.html"
        try:
            html_bytes = _http_get(url)
            with open(path, "wb") as f:
                f.write(html_bytes)
            print(f"  archive synced: {date}")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
            print(f"  archive missing: {date} ({e})")


def _format_label(date_iso: str) -> str:
    try:
        d = datetime.date.fromisoformat(date_iso)
    except ValueError:
        return date_iso
    return d.strftime("%b %d, %Y")


def timeline_nav_html(
    dates: list[str],
    *,
    current_date: str,
    location: str,
) -> str:
    """Build the vertical publish timeline. location is 'root' or 'archive'."""
    latest = dates[0] if dates else current_date
    items: list[str] = []
    for date in dates:
        is_current = date == current_date
        is_latest = date == latest
        if location == "root":
            href = "index.html" if is_latest else f"archives/{date}.html"
        else:
            href = "../index.html" if is_latest else f"{date}.html"

        label = _format_label(date)
        badge = "Latest" if is_latest else ""
        cls = "active" if is_current else ""
        badge_html = f'<span class="badge">{esc(badge)}</span>' if badge else ""
        items.append(
            f'<li class="{cls}">'
            f'<a href="{esc(href)}">'
            f'<span class="dot" aria-hidden="true"></span>'
            f'<span class="label">{esc(label)}</span>'
            f"{badge_html}"
            f"</a></li>"
        )

    return (
        f"{_TIMELINE_START}\n"
        f'<aside class="timeline" aria-label="Publish timeline">\n'
        f"  <h2>Timeline</h2>\n"
        f"  <ol>\n    {''.join(items)}\n  </ol>\n"
        f"</aside>\n"
        f"{_TIMELINE_END}"
    )


def _replace_timeline_block(page_html: str, nav: str) -> str:
    pattern = re.compile(
        re.escape(_TIMELINE_START) + r".*?" + re.escape(_TIMELINE_END),
        re.DOTALL,
    )
    if pattern.search(page_html):
        return pattern.sub(nav, page_html)
    return page_html


def refresh_archive_timelines(dates: list[str], current_date: str) -> None:
    """Update the timeline nav in older archive pages so links stay current."""
    for date in dates:
        if date == current_date:
            continue
        path = os.path.join(config.ARCHIVE_DIR, f"{date}.html")
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
        except OSError:
            continue
        nav = timeline_nav_html(dates, current_date=date, location="archive")
        updated = _replace_timeline_block(old, nav)
        if updated != old:
            with open(path, "w", encoding="utf-8") as f:
                f.write(updated)
            print(f"  timeline refreshed: archives/{date}.html")


def render(
    digest: dict,
    previous: dict | None = None,
    *,
    publish_date: str,
    timeline_dates: list[str],
    location: str,
) -> str:
    changes_text = compare_digests(digest, previous)
    nav = timeline_nav_html(
        timeline_dates, current_date=publish_date, location=location
    )

    topics_html = (
        '<div class="topics">'
        + "".join(
            f"""<div class="card">
          <h3>{esc(t['topic'])}</h3>
          <p>{esc(t['summary'])}</p>
          <div class="meta">
            <span class="post-count">{esc(t['post_count'])} posts</span>
            {"".join(source_chip_html(u) for u in t.get("example_urls") or [])}
          </div>
        </div>"""
            for t in digest["trending_topics"]
        )
        + "</div>"
    )

    questions_html = "".join(
        f'<li><a href="{esc(q["source_url"])}">{esc(q["question"])}</a></li>'
        for q in digest["top_questions"]
    )

    generated = _format_label(publish_date)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PCOS / PCOD / PMOS — Trending This Week</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,700&family=Figtree:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23a61b4a'/%3E%3Ctext x='16' y='22' text-anchor='middle' font-size='16' font-family='Georgia,serif' font-weight='700' fill='white'%3EP%3C/text%3E%3C/svg%3E">
<style>
  :root {{
    --ink: #2a1f24;
    --muted: #6d5a63;
    --accent: #a61b4a;
    --accent-soft: #f3d5e0;
    --sage: #d7e6df;
    --panel: rgba(255, 248, 250, 0.78);
    --line: rgba(42, 31, 36, 0.12);
    --font-display: "Fraunces", Georgia, serif;
    --font-body: "Figtree", "Segoe UI", sans-serif;
  }}

  * {{ box-sizing: border-box; }}

  body {{
    margin: 0;
    min-height: 100vh;
    color: var(--ink);
    font-family: var(--font-body);
    font-weight: 400;
    line-height: 1.6;
    background:
      radial-gradient(900px 480px at 8% -10%, #f7c9d8 0%, transparent 55%),
      radial-gradient(700px 420px at 100% 0%, #cfe5dc 0%, transparent 50%),
      radial-gradient(600px 380px at 70% 100%, #f8e2c8 0%, transparent 45%),
      linear-gradient(165deg, #fff7f9 0%, #f4f8f6 48%, #fff5f2 100%);
    background-attachment: fixed;
  }}

  body::before {{
    content: "";
    position: fixed;
    inset: 0;
    pointer-events: none;
    opacity: .35;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='120' height='120' filter='url(%23n)' opacity='.35'/%3E%3C/svg%3E");
    mix-blend-mode: soft-light;
  }}

  .page {{
    position: relative;
    max-width: 1040px;
    margin: 0 auto;
    padding: 2.25rem 1.15rem 3.5rem;
  }}

  .intro {{ max-width: 760px; animation: rise .7s ease both; }}
  .brand {{
    margin: 0 0 .35rem;
    font-family: var(--font-display);
    font-size: clamp(2.1rem, 4.5vw, 3.1rem);
    font-weight: 700;
    line-height: 1.05;
    letter-spacing: -0.02em;
    color: var(--accent);
  }}
  .headline {{
    margin: 0 0 .65rem;
    font-family: var(--font-display);
    font-size: clamp(1.35rem, 2.4vw, 1.75rem);
    font-weight: 500;
    color: var(--ink);
  }}
  .generated {{
    color: var(--muted);
    font-size: .92rem;
    margin-bottom: 1.15rem;
  }}

  .changes {{
    border: 1px solid var(--line);
    border-radius: 18px;
    padding: 1rem 1.2rem;
    background: linear-gradient(135deg, var(--panel), rgba(215, 230, 223, 0.55));
    backdrop-filter: blur(8px);
    animation: rise .75s ease .08s both;
  }}
  .changes strong {{
    display: block;
    margin-bottom: .3rem;
    font-family: var(--font-display);
    font-size: 1.05rem;
    color: var(--accent);
  }}
  .changes p {{ margin: 0; color: var(--muted); font-size: .95rem; }}

  .layout {{
    display: grid;
    grid-template-columns: minmax(0, 780px) 210px;
    gap: 2.5rem;
    align-items: start;
    margin-top: 2.75rem;
  }}
  .content {{ min-width: 0; animation: rise .8s ease .12s both; }}

  h2 {{
    margin: 2.6rem 0 .9rem;
    font-family: var(--font-display);
    font-size: 1.65rem;
    font-weight: 700;
    letter-spacing: -0.01em;
  }}
  .content > h2:first-child {{ margin-top: 0; }}

  .topics {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: 1.1rem;
    row-gap: 5.25rem;
    margin: .85rem 0 0;
  }}

  .card {{
    margin: 0;
    display: flex;
    flex-direction: column;
    min-height: 100%;
    padding: 1.15rem 1.2rem 1.2rem;
    border-radius: 18px;
    border: 1px solid var(--line);
    background: var(--panel);
    backdrop-filter: blur(10px);
    transition: transform .22s ease, border-color .22s ease, background .22s ease;
  }}
  .card:hover {{
    transform: translateY(-3px);
    border-color: rgba(166, 27, 74, 0.28);
    background: rgba(255, 252, 253, 0.92);
  }}
  .card h3 {{
    margin: 0 0 .45rem;
    font-family: var(--font-display);
    font-size: 1.18rem;
    font-weight: 700;
    line-height: 1.25;
  }}
  .card p {{
    margin: 0 0 .85rem;
    flex: 1;
    color: var(--muted);
    font-size: .95rem;
  }}

  .meta {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: .45rem .55rem;
    font-size: .82rem;
    color: var(--muted);
    margin-top: auto;
  }}
  .post-count {{
    margin-right: .1rem;
    font-weight: 600;
    color: var(--ink);
  }}
  .source-chip {{
    display: inline-flex;
    align-items: center;
    gap: .35rem;
    padding: .22rem .55rem .22rem .28rem;
    border-radius: 8px;
    border: 1px solid var(--line);
    background: rgba(255,255,255,0.7);
    color: var(--ink);
    text-decoration: none;
    font-size: .78rem;
    font-weight: 600;
    transition: border-color .18s ease, color .18s ease, background .18s ease;
  }}
  .source-chip:hover {{
    border-color: rgba(166, 27, 74, 0.35);
    color: var(--accent);
    background: #fff;
  }}
  .source-icon {{ width: 1rem; height: 1rem; flex: 0 0 auto; display: block; }}

  .questions {{ list-style: none; padding: 0; margin: .4rem 0 0; }}
  .questions li {{
    margin: 0 0 .65rem;
    padding: .85rem 1rem;
    border-radius: 14px;
    border: 1px solid transparent;
    background: linear-gradient(90deg, rgba(255,255,255,0.55), rgba(215,230,223,0.35));
    transition: border-color .18s ease, transform .18s ease;
  }}
  .questions li:hover {{
    border-color: rgba(166, 27, 74, 0.22);
    transform: translateX(3px);
  }}
  .questions a {{
    color: var(--ink);
    text-decoration: none;
    font-weight: 500;
  }}
  .questions a:hover {{ color: var(--accent); }}

  a {{ color: var(--accent); }}
  footer {{
    margin-top: 3rem;
    padding-top: 1.1rem;
    border-top: 1px solid var(--line);
    color: var(--muted);
    font-size: .85rem;
  }}

  .timeline {{ position: sticky; top: 1.5rem; animation: rise .8s ease .18s both; }}
  .timeline h2 {{
    margin: 0 0 .9rem;
    font-family: var(--font-display);
    font-size: 1.65rem;
    font-weight: 700;
  }}
  .timeline ol {{
    list-style: none;
    margin: 0;
    padding: 0 0 0 0.9rem;
    border-left: 2px solid rgba(166, 27, 74, 0.28);
  }}
  .timeline li {{ margin: 0 0 1.15rem; position: relative; }}
  .timeline a {{
    display: grid;
    grid-template-columns: auto 1fr;
    column-gap: .55rem;
    row-gap: .1rem;
    align-items: center;
    text-decoration: none;
    color: var(--ink);
    font-size: .92rem;
  }}
  .timeline .dot {{
    width: .7rem;
    height: .7rem;
    border-radius: 50%;
    background: #fff;
    border: 2px solid var(--accent);
    margin-left: calc(-0.9rem - 0.42rem);
    grid-row: 1 / span 2;
    transition: background .18s ease, transform .18s ease;
  }}
  .timeline .label {{ font-weight: 600; }}
  .timeline .badge {{
    grid-column: 2;
    font-size: .7rem;
    color: var(--accent);
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: .04em;
  }}
  .timeline li.active .dot {{
    background: var(--accent);
    transform: scale(1.15);
  }}
  .timeline li.active .label {{ color: var(--accent); }}
  .timeline a:hover .label {{ color: var(--accent); }}
  .timeline a:hover .dot {{ transform: scale(1.1); }}

  @keyframes rise {{
    from {{ opacity: 0; transform: translateY(12px); }}
    to {{ opacity: 1; transform: translateY(0); }}
  }}

  @media (max-width: 860px) {{
    .layout {{ grid-template-columns: 1fr; }}
    .topics {{ grid-template-columns: 1fr; row-gap: 1.5rem; }}
    .timeline {{ position: static; order: -1; margin-bottom: .25rem; }}
    .timeline h2 {{ font-size: 1.35rem; }}
    .timeline ol {{
      display: flex;
      gap: 1rem;
      border-left: none;
      border-bottom: 2px solid rgba(166, 27, 74, 0.28);
      padding: 0 0 .9rem;
      overflow-x: auto;
    }}
    .timeline li {{ margin: 0; flex: 0 0 auto; }}
    .timeline a {{
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      min-width: 5.5rem;
    }}
    .timeline .dot {{ margin-left: 0; margin-bottom: .35rem; }}
  }}

  @media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{
      animation: none !important;
      transition: none !important;
    }}
  }}
</style>
</head>
<body>
  <div class="page">
    <header class="intro">
      <p class="brand">PCOS / PCOD / PMOS</p>
      <h1 class="headline">Trending this week</h1>
      <div class="generated">Updated {esc(generated)}</div>

      <section class="changes" aria-label="Changes since last publish">
        <strong>Since last publish</strong>
        <p>{esc(changes_text)}</p>
      </section>
    </header>

    <div class="layout">
      <main class="content">
        <h2>Trending topics</h2>
        {topics_html}

        <h2>Top questions</h2>
        <ul class="questions">{questions_html}</ul>

        <footer>
          Sourced from public Reddit PCOS/PCOD/PMOS communities and Google News, summarized
          by AI. <strong>This is not medical advice.</strong> Community discussion is
          not a substitute for a qualified healthcare professional.
        </footer>
      </main>

      {nav}
    </div>
  </div>
</body>
</html>"""


def main() -> None:
    with open(config.DIGEST_FILE) as f:
        digest = json.load(f)

    publish_date = datetime.datetime.now(tz=datetime.timezone.utc).date().isoformat()
    previous = load_previous_digest()

    timeline_dates = load_timeline()
    sync_archives_from_pages(timeline_dates)
    if publish_date not in timeline_dates:
        timeline_dates = [publish_date, *timeline_dates]
    else:
        timeline_dates = [publish_date, *[d for d in timeline_dates if d != publish_date]]

    with open(config.TIMELINE_FILE, "w", encoding="utf-8") as f:
        json.dump(timeline_dates, f, indent=2)
    print(f"Wrote {config.TIMELINE_FILE} ({len(timeline_dates)} dates)")

    root_html = render(
        digest,
        previous,
        publish_date=publish_date,
        timeline_dates=timeline_dates,
        location="root",
    )
    with open(config.OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(root_html)
    print(f"Wrote {config.OUTPUT_HTML}")

    os.makedirs(config.ARCHIVE_DIR, exist_ok=True)
    archive_path = os.path.join(config.ARCHIVE_DIR, f"{publish_date}.html")
    archive_html = render(
        digest,
        previous,
        publish_date=publish_date,
        timeline_dates=timeline_dates,
        location="archive",
    )
    with open(archive_path, "w", encoding="utf-8") as f:
        f.write(archive_html)
    print(f"Wrote {archive_path}")

    refresh_archive_timelines(timeline_dates, publish_date)

    if previous:
        print(f"  changes: {compare_digests(digest, previous)}")
    else:
        print("  changes: first publish (no previous digest)")

    shutil.copyfile(config.DIGEST_FILE, config.PREVIOUS_DIGEST_FILE)
    print(f"Wrote {config.PREVIOUS_DIGEST_FILE} for the next comparison")


if __name__ == "__main__":
    main()

"""Step 3 — Render digest.json into a static index.html page.

No LLM, no cost. Produces a self-contained HTML file you can host anywhere
(GitHub Pages, Netlify, S3) or open locally.
"""

import datetime
import html
import json

import config


def esc(s: str) -> str:
    """Escape text so post titles/questions can't break the HTML."""
    return html.escape(str(s))


def render(digest: dict) -> str:
    topics_html = "".join(
        f"""<div class="card">
          <h3>{esc(t['topic'])}</h3>
          <p>{esc(t['summary'])}</p>
          <div class="meta">{esc(t['post_count'])} posts
            {"· " + " ".join(f'<a href="{esc(u)}">source</a>' for u in t['example_urls']) if t['example_urls'] else ""}
          </div>
        </div>"""
        for t in digest["trending_topics"]
    )

    questions_html = "".join(
        f'<li><a href="{esc(q["source_url"])}">{esc(q["question"])}</a></li>'
        for q in digest["top_questions"]
    )

    generated = datetime.datetime.now(tz=datetime.timezone.utc).strftime(
        "%B %d, %Y"
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PCOS / PCOD / PMOS — Trending This Week</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23c2185b'/%3E%3Ctext x='16' y='22' text-anchor='middle' font-size='16' font-family='system-ui,sans-serif' font-weight='700' fill='white'%3EP%3C/text%3E%3C/svg%3E">
<style>
  :root {{ color-scheme: light dark; }}
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 760px;
         margin: 2rem auto; padding: 0 1rem; line-height: 1.55; }}
  h1 {{ margin-bottom: .25rem; }}
  .generated {{ color: #888; font-size: .9rem; margin-bottom: 2rem; }}
  h2 {{ margin-top: 2.5rem; }}
  .card {{ border: 1px solid #8883; border-radius: 12px; padding: 1rem 1.25rem;
          margin: .85rem 0; }}
  .card h3 {{ margin: 0 0 .4rem; }}
  .card p {{ margin: 0 0 .6rem; }}
  .meta {{ font-size: .85rem; color: #888; }}
  ul {{ padding-left: 1.2rem; }}
  li {{ margin: .5rem 0; }}
  a {{ color: #c2185b; }}
  footer {{ margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #8883;
           color: #888; font-size: .85rem; }}
</style>
</head>
<body>
  <h1>PCOS / PCOD / PMOS — Trending This Week</h1>
  <div class="generated">Updated {generated}</div>

  <h2>Trending topics</h2>
  {topics_html}

  <h2>Top questions</h2>
  <ul>{questions_html}</ul>

  <footer>
    Sourced from public Reddit PCOS/PCOD/PMOS communities and Google News, summarized
    by AI. <strong>This is not medical advice.</strong> Community discussion is
    not a substitute for a qualified healthcare professional.
  </footer>
</body>
</html>"""


def main() -> None:
    with open(config.DIGEST_FILE) as f:
        digest = json.load(f)

    output = render(digest)
    with open(config.OUTPUT_HTML, "w") as f:
        f.write(output)
    print(f"Wrote {config.OUTPUT_HTML}")


if __name__ == "__main__":
    main()

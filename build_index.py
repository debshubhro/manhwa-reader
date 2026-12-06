from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re

CHAPTERS_DIR = Path("chapters")
CONFIG_FILE = Path("series.json")
OUTPUT_FILE = Path("index.html")
PAGE_TITLE = "Asura Scans Chapter Index"


class TitleExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_tag = None
        self.title_text = []
        self.h1_text = []

    def handle_starttag(self, tag, attrs):
        if tag in ("title", "h1"):
            self.in_tag = tag

    def handle_endtag(self, tag):
        if tag == self.in_tag:
            self.in_tag = None

    def handle_data(self, data):
        if self.in_tag == "h1":
            self.h1_text.append(data)
        elif self.in_tag == "title":
            self.title_text.append(data)

    def get_best_title(self, fallback: str) -> str:
        h1 = "".join(self.h1_text).strip()
        if h1:
            return re.sub(r"\s+", " ", h1)
        title = "".join(self.title_text).strip()
        if title:
            return re.sub(r"\s+", " ", title)
        return fallback


def natural_sort_key(path: Path):
    return [
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", str(path))
    ]


def extract_chapter_title(file_path: Path) -> str:
    parser = TitleExtractor()
    try:
        parser.feed(file_path.read_text(encoding="utf-8", errors="ignore"))
    except OSError:
        pass
    fallback = file_path.stem.replace("-", " ").replace("_", " ").title()
    return parser.get_best_title(fallback)


def generate_index():
    series_meta = {}
    if CONFIG_FILE.exists():
        for entry in json.loads(CONFIG_FILE.read_text(encoding="utf-8")):
            series_meta[entry["slug"]] = entry

    sections = []
    total_chapters = 0

    slugs = list(series_meta.keys())
    if CHAPTERS_DIR.exists():
        for d in sorted(CHAPTERS_DIR.iterdir()):
            if d.is_dir() and d.name not in series_meta:
                slugs.append(d.name)

    for slug in slugs:
        series_dir = CHAPTERS_DIR / slug
        meta = series_meta.get(slug, {})
        series_title = meta.get("title", slug.replace("-", " ").title())
        caught_up = meta.get("last_chapter", 0)

        html_files = (
            sorted(series_dir.glob("*.html"), key=natural_sort_key, reverse=True)
            if series_dir.exists()
            else []
        )
        total_chapters += len(html_files)

        if html_files:
            items = []
            for fp in html_files:
                href = html.escape(fp.as_posix())
                ch_title = html.escape(extract_chapter_title(fp))
                items.append(
                    f'        <li><a href="{href}"><span>{ch_title}</span><span class="file">{html.escape(fp.name)}</span></a></li>'
                )
            list_html = "\n".join(items)
        else:
            list_html = f'        <li class="empty">Caught up to Ch. {caught_up} &mdash; waiting for new releases.</li>'

        sections.append(f"""    <details open>
      <summary>
        <span class="series-title">{html.escape(series_title)}</span>
        <span class="badge">Latest: Ch. {caught_up} &middot; {len(html_files)} saved</span>
      </summary>
      <ul>
{list_html}
      </ul>
    </details>""")

    updated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(PAGE_TITLE)}</title>
  <style>
    :root {{
      --bg: #0f1115;
      --card: #181b22;
      --text: #f3f4f6;
      --muted: #9ca3af;
      --border: #2a2f3a;
      --accent: #a855f7;
    }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      max-width: 780px;
      margin: 2.5rem auto;
      padding: 0 1.25rem;
      line-height: 1.5;
    }}
    header {{
      margin-bottom: 1.75rem;
      border-bottom: 1px solid var(--border);
      padding-bottom: 1rem;
    }}
    h1 {{ margin: 0 0 0.25rem 0; font-size: 1.65rem; }}
    .meta {{ color: var(--muted); font-size: 0.875rem; }}
    details {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      margin-bottom: 1rem;
      padding: 0.85rem 1rem;
    }}
    summary {{
      cursor: pointer;
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-weight: 600;
      list-style: none;
    }}
    summary::-webkit-details-marker {{ display: none; }}
    .series-title {{ font-size: 1.05rem; color: #ffffff; }}
    .badge {{ font-size: 0.8rem; color: var(--muted); font-weight: 500; }}
    ul {{
      list-style: none;
      padding: 0;
      margin: 0.85rem 0 0 0;
      display: flex;
      flex-direction: column;
      gap: 0.45rem;
    }}
    li a {{
      display: flex;
      justify-content: space-between;
      padding: 0.6rem 0.75rem;
      background: #12141a;
      border: 1px solid var(--border);
      border-radius: 6px;
      text-decoration: none;
      color: var(--accent);
      font-weight: 500;
    }}
    li a:hover {{ border-color: var(--accent); }}
    .file {{ font-family: monospace; font-size: 0.8rem; color: var(--muted); }}
    .empty {{ color: var(--muted); font-size: 0.875rem; padding: 0.35rem 0; }}
  </style>
</head>
<body>
  <header>
    <h1>{html.escape(PAGE_TITLE)}</h1>
    <div class="meta">{len(slugs)} series &middot; {total_chapters} saved chapters &middot; Updated {updated_at}</div>
  </header>
  <main>
{chr(10).join(sections)}
  </main>
</body>
</html>
"""
    OUTPUT_FILE.write_text(page_html, encoding="utf-8")
    print(f"Generated {OUTPUT_FILE} ({total_chapters} saved chapters across {len(slugs)} series).")


if __name__ == "__main__":
    generate_index()

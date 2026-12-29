import html
import json
from pathlib import Path
import re

CONFIG_FILE = Path("series.json")
CHAPTERS_DIR = Path("chapters")
INDEX_FILE = Path("index.html")


def parse_chapter_filename_num(path: Path) -> float:
    m = re.search(r"chapter-(\d+(?:\.\d+)?)\.html$", path.name, re.IGNORECASE)
    return float(m.group(1)) if m else -1.0


def format_ch_num(num: float):
    return int(num) if num.is_integer() else num


def generate_index() -> None:
    series_list = []
    if CONFIG_FILE.exists():
        series_list = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

    cards_html = []
    for item in series_list:
        slug = item.get("slug", "").strip()
        title = item.get("title", slug).strip()
        cover_url = (item.get("cover_url") or "").strip()
        last_ch = item.get("last_chapter", "")

        series_dir = CHAPTERS_DIR / slug
        chapter_files = []
        if series_dir.exists():
            chapter_files = sorted(
                series_dir.glob("chapter-*.html"),
                key=parse_chapter_filename_num,
                reverse=True,
            )

        links_html = []
        for ch_file in chapter_files:
            ch_num = parse_chapter_filename_num(ch_file)
            ch_label = format_ch_num(ch_num) if ch_num >= 0 else ch_file.stem
            rel_href = f"chapters/{slug}/{ch_file.name}"
            read_key = f"{slug}:{ch_label}"
            links_html.append(
                f'<a class="ch-link" data-read-key="{html.escape(str(read_key))}" '
                f'href="{html.escape(rel_href)}">'
                f'<span class="read-dot" aria-hidden="true"></span>'
                f'Ch. {html.escape(str(ch_label))}</a>'
            )

        if not links_html:
            links_block = '<span class="empty-note">No saved chapters yet</span>'
        else:
            links_block = f'<div class="ch-list">{"".join(links_html)}</div>'

        cover_img = (
            f'<img class="card-cover" src="{html.escape(cover_url)}" alt="{html.escape(title)} cover">'
            if cover_url
            else '<div class="card-cover card-cover-placeholder">No Cover</div>'
        )

        badge_text = f"Latest: Ch. {last_ch}" if last_ch != "" else "Tracked"

        cards_html.append(
            f"""<article class="series-card" data-slug="{html.escape(slug)}">
      {cover_img}
      <div class="card-body">
        <div class="card-header">
          <h2 class="card-title">{html.escape(title)}</h2>
          <div class="card-actions">
            <span class="ch-badge">{html.escape(str(badge_text))}</span>
            <button type="button" class="mini-btn" data-mark-series="{html.escape(slug)}">Mark read</button>
          </div>
        </div>
        {links_block}
      </div>
    </article>"""
        )

    cards_joined = "\n    ".join(cards_html) if cards_html else '<p class="empty-note">No series configured.</p>'

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="referrer" content="no-referrer">
  <title>Asura Scans Reader Index</title>
  <style>
    body {{
      margin: 0;
      padding: 1.5rem 1rem 3rem;
      background: #111111;
      color: #eeeeee;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}
    .container {{
      max-width: 960px;
      margin: 0 auto;
    }}
    .page-header {{
      margin-bottom: 1.5rem;
      border-bottom: 1px solid #26262a;
      padding-bottom: 0.75rem;
    }}
    .page-header h1 {{
      margin: 0 0 0.25rem;
      font-size: 1.5rem;
      color: #ffffff;
    }}
    .page-header p {{
      margin: 0;
      color: #a1a1aa;
      font-size: 0.92rem;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(420px, 1fr));
      gap: 1rem;
    }}
    .series-card {{
      display: flex;
      gap: 0.95rem;
      background: #19191b;
      border: 1px solid #2c2c30;
      border-radius: 10px;
      padding: 0.85rem;
      box-sizing: border-box;
    }}
    .card-cover {{
      width: 78px;
      height: 112px;
      object-fit: cover;
      border-radius: 6px;
      flex-shrink: 0;
      border: 1px solid #333338;
    }}
    .card-cover-placeholder {{
      display: flex;
      align-items: center;
      justify-content: center;
      background: #222226;
      color: #8e8e98;
      font-size: 0.75rem;
      text-align: center;
    }}
    .card-body {{
      flex: 1;
      min-width: 0;
    }}
    .card-header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 0.5rem;
      margin-bottom: 0.6rem;
    }}
    .card-actions {{
      display: flex;
      align-items: center;
      gap: 0.4rem;
      flex-shrink: 0;
    }}
    .card-title {{
      margin: 0;
      font-size: 1.05rem;
      font-weight: 700;
      color: #ffffff;
    }}
    .ch-badge {{
      background: #232732;
      color: #93c5fd;
      border: 1px solid #334155;
      border-radius: 999px;
      padding: 0.2rem 0.55rem;
      font-size: 0.75rem;
      font-weight: 600;
      white-space: nowrap;
    }}
    .mini-btn {{
      background: #202025;
      color: #cbd5e1;
      border: 1px solid #3a3a44;
      border-radius: 6px;
      padding: 0.2rem 0.5rem;
      font-size: 0.74rem;
      cursor: pointer;
    }}
    .mini-btn:hover {{
      border-color: #60a5fa;
      color: #ffffff;
    }}
    .ch-list {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem;
    }}
    .ch-link {{
      display: inline-flex;
      align-items: center;
      gap: 0.35rem;
      padding: 0.3rem 0.55rem;
      background: #242429;
      color: #e4e4e7;
      border: 1px solid #35353c;
      border-radius: 6px;
      text-decoration: none;
      font-size: 0.82rem;
    }}
    .ch-link:hover {{
      border-color: #60a5fa;
      color: #93c5fd;
    }}
    .read-dot {{
      width: 7px;
      height: 7px;
      border-radius: 999px;
      background: #38bdf8;
      flex-shrink: 0;
    }}
    .ch-link.is-read {{
      opacity: 0.58;
      background: #1b1c20;
      border-color: #2b2d34;
    }}
    .ch-link.is-read .read-dot {{
      background: #22c55e;
    }}
    .empty-note {{
      color: #8e8e98;
      font-size: 0.85rem;
    }}
    @media (max-width: 520px) {{
      .grid {{
        grid-template-columns: 1fr;
      }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <header class="page-header">
      <h1>Tracked Manhwa</h1>
      <p>Cover art, latest tracked chapter, and saved reader links (blue = unread, green = read)</p>
    </header>
    <main class="grid">
      {cards_joined}
    </main>
  </div>
  <script>
    const READ_KEY = "asura_read_chapters_v1";
    function getReadSet() {{
      try {{ return new Set(JSON.parse(localStorage.getItem(READ_KEY) || "[]")); }}
      catch {{ return new Set(); }}
    }}
    function saveReadSet(set) {{
      localStorage.setItem(READ_KEY, JSON.stringify([...set]));
    }}
    function refreshReadUI() {{
      const readSet = getReadSet();
      document.querySelectorAll(".ch-link[data-read-key]").forEach((a) => {{
        a.classList.toggle("is-read", readSet.has(a.dataset.readKey));
      }});
      document.querySelectorAll(".series-card").forEach((card) => {{
        const btn = card.querySelector("[data-mark-series]");
        const links = [...card.querySelectorAll(".ch-link[data-read-key]")];
        if (!btn) return;
        const allRead = links.length > 0 && links.every((a) => readSet.has(a.dataset.readKey));
        btn.textContent = allRead ? "Unread all" : "Mark read";
      }});
    }}
    document.querySelectorAll("[data-mark-series]").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        const card = btn.closest(".series-card");
        if (!card) return;
        const links = [...card.querySelectorAll(".ch-link[data-read-key]")];
        const readSet = getReadSet();
        const allRead = links.length > 0 && links.every((a) => readSet.has(a.dataset.readKey));
        links.forEach((a) => {{
          if (allRead) readSet.delete(a.dataset.readKey);
          else readSet.add(a.dataset.readKey);
        }});
        saveReadSet(readSet);
        refreshReadUI();
      }});
    }});
    refreshReadUI();
  </script>
</body>
</html>
"""

    INDEX_FILE.write_text(page_html, encoding="utf-8")


if __name__ == "__main__":
    generate_index()

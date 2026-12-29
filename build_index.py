import html
import json
import os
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


def get_actions_url() -> str:
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if "/" in repo:
        return f"https://github.com/{repo}/actions/workflows/scrape.yaml"
    return "https://github.com"


def generate_index() -> None:
    series_list = []
    if CONFIG_FILE.exists():
        series_list = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

    actions_url = get_actions_url()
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
            <button type="button" class="mini-btn danger-btn" data-stage-remove="{html.escape(slug)}">Remove</button>
          </div>
        </div>
        {links_block}
      </div>
    </article>"""
        )

    cards_joined = "\n    ".join(cards_html) if cards_html else '<p class="empty-note">No series configured.</p>'
    base_json = json.dumps(series_list)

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
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 1.25rem;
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
    .header-btns {{
      display: flex;
      gap: 0.5rem;
      align-items: center;
    }}
    .btn {{
      background: #2563eb;
      color: #ffffff;
      border: 1px solid #3b82f6;
      border-radius: 7px;
      padding: 0.45rem 0.8rem;
      font-size: 0.85rem;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
    }}
    .btn.secondary {{
      background: #202025;
      color: #e4e4e7;
      border-color: #3a3a44;
    }}
    .manage-panel {{
      display: none;
      background: #16161a;
      border: 1px solid #303038;
      border-radius: 10px;
      padding: 1rem;
      margin-bottom: 1.25rem;
    }}
    .manage-panel.open {{
      display: block;
    }}
    .form-row {{
      display: grid;
      grid-template-columns: 2fr 1fr auto;
      gap: 0.5rem;
      margin-bottom: 0.75rem;
    }}
    .form-row input {{
      background: #1f1f25;
      color: #f4f4f5;
      border: 1px solid #3b3b45;
      border-radius: 6px;
      padding: 0.5rem 0.65rem;
      font-size: 0.88rem;
    }}
    .staged-list {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem;
      margin: 0.5rem 0 0.75rem;
    }}
    .staged-chip {{
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      background: #232732;
      border: 1px solid #3b4963;
      border-radius: 999px;
      padding: 0.22rem 0.65rem;
      font-size: 0.78rem;
    }}
    .staged-chip.remove {{
      background: #2d1b1e;
      border-color: #7f1d1d;
      color: #fecaca;
    }}
    .staged-chip button {{
      background: none;
      border: none;
      color: inherit;
      cursor: pointer;
      font-weight: 700;
      padding: 0;
    }}
    .json-preview {{
      width: 100%;
      min-height: 150px;
      background: #0d0d10;
      color: #d4d4d8;
      border: 1px solid #2d2d35;
      border-radius: 6px;
      padding: 0.65rem;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.78rem;
      box-sizing: border-box;
    }}
    .panel-actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem;
      margin-top: 0.6rem;
      align-items: center;
    }}
    .status-msg {{
      font-size: 0.82rem;
      color: #93c5fd;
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
    .series-card.staged-removal {{
      border-color: #991b1b;
      opacity: 0.6;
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
      flex-wrap: wrap;
      align-items: center;
      gap: 0.35rem;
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
    .danger-btn:hover {{
      border-color: #ef4444;
      color: #fca5a5;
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
    @media (max-width: 640px) {{
      .grid {{ grid-template-columns: 1fr; }}
      .form-row {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <header class="page-header">
      <div>
        <h1>Tracked Manhwa</h1>
        <p>Cover art, latest tracked chapter, and saved reader links (blue = unread, green = read)</p>
      </div>
      <div class="header-btns">
        <button id="toggleManageBtn" class="btn secondary" type="button">Manage Series</button>
        <a class="btn" href="{html.escape(actions_url)}" target="_blank" rel="noopener">Run Scraper</a>
      </div>
    </header>

    <section id="managePanel" class="manage-panel" aria-label="Manage series">
      <div class="form-row">
        <input id="seriesUrlInput" type="url" placeholder="Paste Asura Scans comic or benchmark chapter URL">
        <input id="seriesTitleInput" type="text" placeholder="Optional title override">
        <button id="stageAddBtn" class="btn" type="button">Stage Add / Update</button>
      </div>
      <div id="stagedChips" class="staged-list"></div>
      <textarea id="jsonPreview" class="json-preview" spellcheck="false"></textarea>
      <div class="panel-actions">
        <button id="copyJsonBtn" class="btn secondary" type="button">Copy series.json</button>
        <button id="downloadJsonBtn" class="btn secondary" type="button">Download series.json</button>
        <button id="clearStagedBtn" class="btn secondary" type="button">Clear Staged</button>
        <span id="manageStatus" class="status-msg"></span>
      </div>
    </section>

    <main class="grid">
      {cards_joined}
    </main>
  </div>
  <script>
    const READ_KEY = "asura_read_chapters_v1";
    const PENDING_KEY = "asura_pending_changes_v1";
    const BASE_SERIES = {base_json};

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

    function loadPending() {{
      try {{
        const parsed = JSON.parse(localStorage.getItem(PENDING_KEY) || "{{}}");
        return {{ adds: parsed.adds || [], removes: parsed.removes || [] }};
      }} catch {{
        return {{ adds: [], removes: [] }};
      }}
    }}
    function savePending(pending) {{
      localStorage.setItem(PENDING_KEY, JSON.stringify(pending));
    }}
    function parseAsuraUrl(rawUrl, customTitle) {{
      const u = new URL(rawUrl.trim());
      const parts = u.pathname.split("/").filter(Boolean);
      const idx = parts.indexOf("comics");
      if (idx === -1 || !parts[idx + 1]) throw new Error("Expected an Asura Scans /comics/ URL.");
      const comicSeg = parts[idx + 1];
      const chMatch = u.pathname.match(/\\/chapter\\/(\\d+(?:\\.\\d+)?)/i);
      const benchCh = chMatch ? Number(chMatch[1]) : 0;
      const hashMatch = comicSeg.match(/^(.+?)-([a-z0-9]{{4,16}})$/i);
      const slug = (hashMatch ? hashMatch[1] : comicSeg).toLowerCase();
      const hash = hashMatch ? hashMatch[2].toLowerCase() : "";
      const title = (customTitle || "").trim() || slug.split("-").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
      return {{ slug, title, hash, last_chapter: Number.isInteger(benchCh) ? benchCh : benchCh }};
    }}
    function buildMergedSeries(pending) {{
      const removeSet = new Set(pending.removes);
      const map = new Map();
      for (const item of BASE_SERIES) {{
        if (!removeSet.has(item.slug)) map.set(item.slug, {{ ...item }});
      }}
      for (const add of pending.adds) {{
        const existing = map.get(add.slug) || {{}};
        map.set(add.slug, {{
          ...existing,
          slug: add.slug,
          title: add.title || existing.title || add.slug,
          hash: add.hash || existing.hash || "",
          last_chapter: add.last_chapter ?? existing.last_chapter ?? 0,
          cover_url: existing.cover_url || ""
        }});
      }}
      return [...map.values()];
    }}
    function setStatus(msg) {{
      const el = document.getElementById("manageStatus");
      if (el) el.textContent = msg;
    }}
    function renderManageUI() {{
      const pending = loadPending();
      const chips = document.getElementById("stagedChips");
      const preview = document.getElementById("jsonPreview");
      const removeSet = new Set(pending.removes);

      document.querySelectorAll(".series-card[data-slug]").forEach((card) => {{
        card.classList.toggle("staged-removal", removeSet.has(card.dataset.slug));
      }});

      if (chips) {{
        chips.innerHTML = "";
        for (const item of pending.adds) {{
          const chip = document.createElement("span");
          chip.className = "staged-chip";
          chip.textContent = `+ ${{item.slug}} (ch ${{item.last_chapter}}) `;
          const x = document.createElement("button");
          x.textContent = "×";
          x.addEventListener("click", () => {{
            const p = loadPending();
            p.adds = p.adds.filter((a) => a.slug !== item.slug);
            savePending(p);
            renderManageUI();
          }});
          chip.appendChild(x);
          chips.appendChild(chip);
        }}
        for (const slug of pending.removes) {{
          const chip = document.createElement("span");
          chip.className = "staged-chip remove";
          chip.textContent = `- ${{slug}} `;
          const x = document.createElement("button");
          x.textContent = "×";
          x.addEventListener("click", () => {{
            const p = loadPending();
            p.removes = p.removes.filter((r) => r !== slug);
            savePending(p);
            renderManageUI();
          }});
          chip.appendChild(x);
          chips.appendChild(chip);
        }}
      }}
      if (preview) {{
        preview.value = JSON.stringify(buildMergedSeries(pending), null, 2);
      }}
    }}

    document.getElementById("toggleManageBtn")?.addEventListener("click", () => {{
      document.getElementById("managePanel")?.classList.toggle("open");
      renderManageUI();
    }});
    document.getElementById("stageAddBtn")?.addEventListener("click", () => {{
      const urlEl = document.getElementById("seriesUrlInput");
      const titleEl = document.getElementById("seriesTitleInput");
      try {{
        const entry = parseAsuraUrl(urlEl.value, titleEl.value);
        const pending = loadPending();
        pending.removes = pending.removes.filter((s) => s !== entry.slug);
        pending.adds = pending.adds.filter((a) => a.slug !== entry.slug);
        pending.adds.push(entry);
        savePending(pending);
        urlEl.value = "";
        titleEl.value = "";
        setStatus(`Staged ${{entry.slug}} (benchmark ch. ${{entry.last_chapter}}). Commit series.json, then click Run Scraper.`);
        renderManageUI();
      }} catch (err) {{
        setStatus(err.message || "Invalid URL.");
      }}
    }});
    document.querySelectorAll("[data-stage-remove]").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        const slug = btn.dataset.stageRemove;
        const typed = prompt(`Type "${{slug}}" to confirm removing this series from series.json:`);
        if (typed !== slug) {{
          setStatus(`Removal cancelled for ${{slug}}.`);
          return;
        }}
        const pending = loadPending();
        pending.adds = pending.adds.filter((a) => a.slug !== slug);
        if (!pending.removes.includes(slug)) pending.removes.push(slug);
        savePending(pending);
        document.getElementById("managePanel")?.classList.add("open");
        setStatus(`Staged removal for ${{slug}}. Copy or download series.json to apply.`);
        renderManageUI();
      }});
    }});
    document.getElementById("copyJsonBtn")?.addEventListener("click", async () => {{
      const text = document.getElementById("jsonPreview")?.value || "";
      await navigator.clipboard.writeText(text);
      setStatus("Copied merged series.json to clipboard.");
    }});
    document.getElementById("downloadJsonBtn")?.addEventListener("click", () => {{
      const text = document.getElementById("jsonPreview")?.value || "";
      const blob = new Blob([text], {{ type: "application/json" }});
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "series.json";
      a.click();
      URL.revokeObjectURL(a.href);
      setStatus("Downloaded series.json — upload it to your repo root.");
    }});
    document.getElementById("clearStagedBtn")?.addEventListener("click", () => {{
      savePending({{ adds: [], removes: [] }});
      setStatus("Cleared staged changes.");
      renderManageUI();
    }});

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
    renderManageUI();
  </script>
</body>
</html>
"""

    INDEX_FILE.write_text(page_html, encoding="utf-8")


if __name__ == "__main__":
    generate_index()

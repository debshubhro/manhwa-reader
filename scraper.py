from email.message import EmailMessage
import html
import json
import os
from pathlib import Path
import re
import smtplib
from urllib.parse import urljoin, urlparse

from build_index import generate_index
from camoufox.sync_api import Camoufox

CONFIG_FILE = Path("series.json")
CHAPTERS_DIR = Path("chapters")
SEND_NEWEST_ON_BASELINE = True
MAX_INITIAL_CHAPTERS = 1


def extract_chapter_num_from_url(href: str, text: str) -> float | None:
    m = re.search(r"/chapter/(\d+(?:\.\d+)?)(?:/|$|\?)", href, re.IGNORECASE)
    if m:
        return float(m.group(1))
    m = re.search(r"(?:chapter|ch\.?)[-/\s_]*(\d+(?:\.\d+)?)", f"{text} {href}", re.IGNORECASE)
    if m:
        return float(m.group(1))
    m = re.search(r"/(\d+(?:\.\d+)?)/?$", urlparse(href).path)
    return float(m.group(1)) if m else None


def comic_slug_from_url(series_url: str) -> str:
    parts = [p for p in urlparse(series_url).path.split("/") if p]
    return parts[-1].lower() if parts else ""


def build_reader_html(series_title: str, ch_label, image_urls: list[str], index_rel_path: str) -> str:
    imgs = "\n    ".join(
        f'<img src="{html.escape(src)}" loading="lazy" alt="Page {i + 1}">'
        for i, src in enumerate(image_urls)
    )
    page_title = f"{series_title} - Chapter {ch_label}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="referrer" content="no-referrer">
  <title>{html.escape(page_title)}</title>
  <style>
    body {{
      margin: 0;
      background: #111111;
      color: #eeeeee;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}
    .top-bar {{
      position: sticky;
      top: 0;
      background: rgba(17, 17, 17, 0.92);
      backdrop-filter: blur(6px);
      padding: 0.75rem 1rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid #2a2a2a;
      z-index: 10;
    }}
    .top-bar a {{
      color: #60a5fa;
      text-decoration: none;
      font-size: 0.9rem;
      font-weight: 600;
    }}
    h1 {{ font-size: 1rem; margin: 0; font-weight: 600; }}
    .reader {{
      max-width: 820px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      align-items: center;
    }}
    .reader img {{ width: 100%; height: auto; display: block; }}
  </style>
</head>
<body>
  <header class="top-bar">
    <a href="{index_rel_path}">&larr; All Chapters</a>
    <h1>{html.escape(page_title)}</h1>
    <span>{len(image_urls)} pages</span>
  </header>
  <main class="reader">
    {imgs}
  </main>
</body>
</html>
"""


def get_site_base_url() -> str:
    explicit = os.environ.get("SITE_BASE_URL", "").strip().rstrip("/")
    if explicit:
        return f"{explicit}/"

    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner}.github.io/{name}/"

    return ""


def send_link_digest_email(new_releases: list[dict]) -> None:
    smtp_user = os.environ.get("GMAIL_ADDRESS", "").strip()
    smtp_pass = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    recipient = os.environ.get("NOTIFY_EMAIL", smtp_user).strip()

    if not smtp_user or not smtp_pass or not recipient:
        print("Skipping email: GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set.")
        return

    base_url = get_site_base_url()
    index_url = f"{base_url}index.html" if base_url else "index.html"

    series_names = list(dict.fromkeys(r["series_title"] for r in new_releases))
    if len(series_names) == 1:
        subject = f"New Manga Update: {series_names[0]} ({len(new_releases)} ch.)"
    else:
        subject = f"New Manga Updates ({len(new_releases)} chapters across {len(series_names)} series)"

    lines = [f"Found {len(new_releases)} new chapter(s) on Asura Scans:\n"]
    for r in new_releases:
        rel_path = r["file_path"].as_posix()
        full_link = f"{base_url}{rel_path}" if base_url else rel_path
        lines.append(f"- {r['series_title']} — Chapter {r['chapter']} ({r['pages']} pages): {full_link}")

    lines.append(f"\nFull index: {index_url}")

    msg = EmailMessage()
    msg["From"] = smtp_user
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content("\n".join(lines))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(smtp_user, smtp_pass)
        smtp.send_message(msg)

    print(f"Sent link digest email to {recipient} with {len(new_releases)} chapter link(s).")


def main():
    series_list = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    updated = False
    new_releases: list[dict] = []

    with Camoufox(headless=True) as browser:
        page = browser.new_page()

        for item in series_list:
            slug = item["slug"]
            series_url = item["url"].rstrip("/")
            comic_slug = comic_slug_from_url(series_url)
            last_ch = float(item.get("last_chapter", 0))
            out_dir = CHAPTERS_DIR / slug
            out_dir.mkdir(parents=True, exist_ok=True)

            print(f"Checking {item['title']} (caught up to Ch. {last_ch})...")
            page.goto(series_url, wait_until="networkidle", timeout=45000)

            links = page.eval_on_selector_all(
                "a[href]",
                """els => els.map(e => ({
                    href: e.getAttribute('href') || '',
                    text: (e.innerText || '').trim(),
                    inSidebar: Boolean(e.closest('aside, nav, footer, [class*="popular"], [class*="recommend"], [class*="trending"], [class*="sidebar"]'))
                }))""",
            )

            chapters = []
            seen_urls = set()
            for link in links:
                if link.get("inSidebar"):
                    continue
                href = link["href"].strip()
                if not href or href.startswith("#") or href.startswith("javascript:"):
                    continue
                full_url = urljoin(series_url + "/", href).rstrip("/")
                full_lower = full_url.lower()

                if comic_slug and comic_slug not in full_lower:
                    continue
                if full_lower == series_url.lower():
                    continue
                if "/chapter/" not in full_lower and not re.search(r"/\d+(?:\.\d+)?$", urlparse(full_url).path):
                    continue

                ch_num = extract_chapter_num_from_url(full_url, link["text"])
                if ch_num is not None and full_url not in seen_urls:
                    seen_urls.add(full_url)
                    chapters.append((ch_num, full_url))

            if not chapters:
                print(f"  ! No chapter links found for {comic_slug} on {series_url}.")
                continue

            chapters.sort(key=lambda x: x[0])

            if last_ch == 0:
                latest_num = chapters[-1][0]
                latest_label = int(latest_num) if latest_num.is_integer() else latest_num
                item["last_chapter"] = latest_label
                updated = True
                if SEND_NEWEST_ON_BASELINE:
                    target_chapters = chapters[-MAX_INITIAL_CHAPTERS:] if MAX_INITIAL_CHAPTERS > 0 else [chapters[-1]]
                    print(f"  -> Baselined at Ch. {latest_label}; fetching {len(target_chapters)} newest chapter(s).")
                else:
                    print(f"  -> Baselined at Chapter {latest_label}.")
                    continue
            else:
                target_chapters = [(num, url) for num, url in chapters if num > last_ch]
                if not target_chapters:
                    print("  -> Already up to date.")
                    continue

            for ch_num, ch_url in target_chapters:
                ch_label = int(ch_num) if ch_num.is_integer() else ch_num
                print(f"  -> Fetching Chapter {ch_label}: {ch_url}")
                page.goto(ch_url, wait_until="networkidle", timeout=45000)

                page.evaluate(
                    """async () => {
                        for (let i = 0; i < 8; i++) {
                            window.scrollBy(0, document.body.scrollHeight / 8);
                            await new Promise(r => setTimeout(r, 250));
                        }
                        window.scrollTo(0, 0);
                    }"""
                )

                image_urls = page.evaluate(
                    """() => {
                        const candidates = Array.from(document.querySelectorAll('img')).filter(img => {
                            if (img.closest('header, nav, footer, aside, [class*="ad"], [class*="promo"], [class*="banner"], [class*="recommend"], [class*="discord"]')) return false;
                            const src = img.currentSrc || img.getAttribute('src') || img.getAttribute('data-src') || '';
                            if (!src.startsWith('http')) return false;
                            if (/\\.gif(?:\\?|$)/i.test(src) || /logo|avatar|icon|banner|promo|discord|vip|ad[-_]?/i.test(src)) return false;
                            const w = img.naturalWidth || img.width || 0;
                            const h = img.naturalHeight || img.height || 0;
                            return w >= 500 && h >= 250;
                        });
                        if (!candidates.length) return [];

                        const parentScores = new Map();
                        const parentImgs = new Map();
                        for (const img of candidates) {
                            const parent = img.closest('main, article, section, [class*="reader"], [class*="chapter"], [class*="content"]') || img.parentElement;
                            const w = img.naturalWidth || img.width || 600;
                            const h = img.naturalHeight || img.height || 800;
                            parentScores.set(parent, (parentScores.get(parent) || 0) + (w * h));
                            if (!parentImgs.has(parent)) parentImgs.set(parent, []);
                            parentImgs.get(parent).push(img);
                        }

                        let bestParent = null;
                        let bestScore = -1;
                        for (const [parent, score] of parentScores.entries()) {
                            if (score > bestScore) {
                                bestScore = score;
                                bestParent = parent;
                            }
                        }

                        const chosen = bestParent ? parentImgs.get(bestParent) : candidates;
                        return [...new Set(chosen.map(img => img.currentSrc || img.getAttribute('src') || img.getAttribute('data-src')))];
                    }"""
                )

                if not image_urls:
                    print(f"  ! Warning: 0 chapter panels detected for Chapter {ch_label}, skipping.")
                    continue

                reader_html = build_reader_html(
                    series_title=item["title"],
                    ch_label=ch_label,
                    image_urls=image_urls,
                    index_rel_path="../../index.html",
                )
                out_file = out_dir / f"chapter-{ch_label}.html"
                out_file.write_text(reader_html, encoding="utf-8")

                if ch_num > float(item.get("last_chapter", 0)):
                    item["last_chapter"] = ch_label
                updated = True
                new_releases.append(
                    {
                        "slug": slug,
                        "series_title": item["title"],
                        "chapter": ch_label,
                        "pages": len(image_urls),
                        "file_path": out_file,
                    }
                )

    if updated:
        CONFIG_FILE.write_text(json.dumps(series_list, indent=2), encoding="utf-8")

    generate_index()

    if new_releases:
        send_link_digest_email(new_releases)
    else:
        print("No new chapters found across any series; no email sent.")


if __name__ == "__main__":
    main()

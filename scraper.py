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
MIN_PANELS_PER_CHAPTER = 3


def format_ch_num(num: float):
    return int(num) if num.is_integer() else num


def extract_chapter_num(text: str) -> float | None:
    m = re.search(r"/chapter/(\d+(?:\.\d+)?)(?:/|$|\?)", text, re.IGNORECASE)
    if m:
        return float(m.group(1))
    m = re.search(r"(?:chapter|ch\.?)[-/\s_#]*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    if m:
        return float(m.group(1))
    return None


def build_series_url(item: dict) -> str:
    slug = item["slug"].strip().strip("/")
    series_hash = (item.get("hash") or "").strip().lstrip("-")
    if series_hash:
        return f"https://asurascans.com/comics/{slug}-{series_hash}"
    if item.get("url"):
        return item["url"].rstrip("/")
    return f"https://asurascans.com/comics/{slug}"


def extract_hash_from_url(url_str: str, slug: str) -> str:
    path_parts = [p for p in urlparse(url_str).path.split("/") if p]
    comic_seg = ""
    for i, part in enumerate(path_parts):
        if part.lower() == "comics" and i + 1 < len(path_parts):
            comic_seg = path_parts[i + 1].lower()
            break
    if not comic_seg and path_parts:
        comic_seg = path_parts[-1].lower()

    prefix = f"{slug.lower()}-"
    if comic_seg.startswith(prefix) and len(comic_seg) > len(prefix):
        return comic_seg[len(prefix):]

    m = re.search(r"-([a-z0-9]{4,16})$", comic_seg, re.IGNORECASE)
    return m.group(1).lower() if m else ""


def discover_series_cover(page, slug: str = "", title: str = "") -> str:
    slug_clean = (slug or "").strip().lower()
    slug_tokens = [w for w in re.split(r"[-_]+", slug_clean) if len(w) > 2 and w not in {"the", "and", "with", "from"}]
    title_tokens = [w for w in re.findall(r"[a-z0-9]+", (title or "").lower()) if len(w) > 2]

    cover = page.evaluate(
        """({ slugClean, slugTokens, titleTokens }) => {
            const candidates = [];

            for (const img of document.querySelectorAll('img')) {
                const src = (img.currentSrc || img.getAttribute('src') || img.getAttribute('data-src') || '').trim();
                if (!src.startsWith('http')) continue;

                const srcLower = src.toLowerCase();
                const altLower = (img.getAttribute('alt') || '').toLowerCase();
                const clsLower = (img.className || '').toString().toLowerCase();

                if (!srcLower.includes('/asura-images/covers/')) continue;
                if (srcLower.includes('/chapters/') || srcLower.includes('/profiles/')) continue;

                let score = 0;
                if (slugClean && srcLower.includes(slugClean)) score += 6;
                if (slugTokens.length > 0 && slugTokens.every(t => srcLower.includes(t))) score += 4;
                if (titleTokens.length > 0 && titleTokens.every(t => altLower.includes(t))) score += 5;
                if (!clsLower.includes('blur-')) score += 2;

                if (score >= 4) {
                    candidates.push({ src, score });
                }
            }

            candidates.sort((a, b) => b.score - a.score);
            return candidates.length > 0 ? candidates[0].src : '';
        }""",
        {"slugClean": slug_clean, "slugTokens": slug_tokens, "titleTokens": title_tokens},
    )
    return (cover or "").strip()


def update_existing_reader_covers(out_dir: Path, series_title: str, cover_url: str) -> None:
    if not cover_url or not out_dir.exists():
        return
    escaped_cover = html.escape(cover_url)
    escaped_alt = html.escape(f"{series_title} cover")
    new_tag = f'<img class="series-cover" src="{escaped_cover}" alt="{escaped_alt}">'

    for html_file in out_dir.glob("chapter-*.html"):
        text = html_file.read_text(encoding="utf-8")
        if '<img class="series-cover"' in text:
            updated_text = re.sub(
                r'<img class="series-cover"[^>]*>',
                new_tag,
                text,
                count=1,
            )
        else:
            updated_text = text.replace(
                '<section class="series-banner">\n',
                f'<section class="series-banner">\n    {new_tag}\n',
                1,
            )
        if updated_text != text:
            html_file.write_text(updated_text, encoding="utf-8")


def build_reader_html(
    series_title: str,
    ch_label,
    image_urls: list[str],
    index_rel_path: str,
    cover_url: str = "",
) -> str:
    imgs = "\n    ".join(
        f'<img src="{html.escape(src)}" loading="lazy" alt="Page {i + 1}">'
        for i, src in enumerate(image_urls)
    )
    page_title = f"{series_title} - Chapter {ch_label}"
    cover_html = (
        f'<img class="series-cover" src="{html.escape(cover_url)}" alt="{html.escape(series_title)} cover">'
        if cover_url
        else ""
    )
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
      background: rgba(17, 17, 17, 0.94);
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
    .top-title {{ font-size: 0.95rem; margin: 0; font-weight: 600; text-align: center; }}
    .series-banner {{
      max-width: 820px;
      margin: 1rem auto 0.75rem;
      padding: 0.85rem 1rem;
      background: #19191b;
      border: 1px solid #2c2c30;
      border-radius: 10px;
      display: flex;
      align-items: center;
      gap: 1rem;
      box-sizing: border-box;
    }}
    .series-cover {{
      width: 68px;
      height: 96px;
      object-fit: cover;
      border-radius: 6px;
      flex-shrink: 0;
      border: 1px solid #333338;
    }}
    .series-meta {{
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }}
    .series-name {{
      margin: 0;
      font-size: 1.15rem;
      font-weight: 700;
      color: #ffffff;
    }}
    .chapter-sub {{
      margin: 0;
      font-size: 0.9rem;
      color: #a1a1aa;
    }}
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
    <span class="top-title">{html.escape(series_title)}</span>
    <span>{len(image_urls)} pages</span>
  </header>
  <section class="series-banner">
    {cover_html}
    <div class="series-meta">
      <h1 class="series-name">{html.escape(series_title)}</h1>
      <p class="chapter-sub">Chapter {html.escape(str(ch_label))} &middot; {len(image_urls)} panels</p>
    </div>
  </section>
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


def extract_chapter_panels(page) -> list[str]:
    page.evaluate(
        """async () => {
            const steps = 16;
            for (let i = 0; i <= steps; i++) {
                window.scrollTo(0, (document.body.scrollHeight * i) / steps);
                await new Promise(r => setTimeout(r, 300));
            }
            window.scrollTo(0, 0);
        }"""
    )
    page.wait_for_timeout(1500)

    return page.evaluate(
        """() => {
            const entries = [];
            const seen = new Set();

            for (const img of document.querySelectorAll('img')) {
                const src = (img.currentSrc || img.getAttribute('src') || img.getAttribute('data-src') || '').trim();
                if (!src.startsWith('http') || seen.has(src)) continue;

                try {
                    const u = new URL(src);
                    const path = u.pathname.toLowerCase();
                    if (!u.hostname.includes('cdn.asurascans.com') || !path.includes('/asura-images/chapters/')) {
                        continue;
                    }
                    if (path.includes('/covers/') || path.includes('/profiles/')) {
                        continue;
                    }
                } catch {
                    continue;
                }

                const rect = img.getBoundingClientRect();
                const absTop = rect.top + window.scrollY;
                seen.add(src);
                entries.push({ src, absTop });
            }

            entries.sort((a, b) => a.absTop - b.absTop);
            return entries.map(e => e.src);
        }"""
    )


def discover_chapters(page, series_url: str) -> list[tuple[float, str]]:
    links = page.eval_on_selector_all(
        "a[href]",
        """els => els.map(e => ({
            href: e.getAttribute('href') || '',
            text: (e.innerText || '').trim(),
            inSidebar: Boolean(e.closest('aside, nav, footer, [class*="popular"], [class*="recommend"], [class*="trending"], [class*="sidebar"]'))
        }))""",
    )

    by_num: dict[float, str] = {}
    for link in links:
        if link.get("inSidebar"):
            continue
        href = (link["href"] or "").strip()
        if not href or href.startswith("#") or href.startswith("javascript:"):
            continue

        full_url = urljoin(series_url.rstrip("/") + "/", href).rstrip("/")
        if "/chapter/" not in full_url.lower():
            continue

        ch_num = extract_chapter_num(full_url) or extract_chapter_num(link["text"])
        if ch_num is not None and ch_num not in by_num:
            by_num[ch_num] = full_url

    return sorted(by_num.items(), key=lambda x: x[0])


def discover_series_hash(page, item: dict) -> str | None:
    slug = (item.get("slug") or "").strip().lower()
    slug_tokens = [w for w in re.split(r"[-_]+", slug) if len(w) > 2 and w not in {"the", "and", "with", "from"}]
    title_tokens = [w for w in re.findall(r"[a-z0-9]+", (item.get("title") or "").lower()) if len(w) > 2]

    for index_url in ("https://asurascans.com/comics", "https://asurascans.com"):
        try:
            page.goto(index_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2000)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)

            candidates = page.eval_on_selector_all(
                "a[href*='/comics/']",
                """els => els.map(e => ({
                    href: e.getAttribute('href') || '',
                    text: (e.innerText || '').trim().toLowerCase()
                }))""",
            )
            for c in candidates:
                href = (c.get("href") or "").strip()
                if not href or "/chapter/" in href.lower():
                    continue
                full = urljoin(index_url, href).rstrip("/")
                full_lower = full.lower()
                text = c.get("text") or ""

                slug_match = bool(slug_tokens) and all(t in full_lower for t in slug_tokens)
                title_match = bool(title_tokens) and all(t in text for t in title_tokens)

                if slug_match or title_match:
                    found_hash = extract_hash_from_url(full, slug)
                    if found_hash:
                        return found_hash
        except Exception:
            continue

    return None


def process_series(page, item: dict, new_releases: list[dict]) -> bool:
    slug = item["slug"]
    last_ch = float(item.get("last_chapter", 0))
    out_dir = CHAPTERS_DIR / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    updated = False

    if not (item.get("hash") or "").strip():
        discovered_hash = discover_series_hash(page, item)
        if discovered_hash:
            item["hash"] = discovered_hash
            updated = True
            print(f"  -> Discovered hash '{discovered_hash}' for {item['title']}")

    series_url = build_series_url(item)
    print(f"Checking {item['title']} (caught up to Ch. {last_ch})...")
    page.goto(series_url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1000)

    cover_url = discover_series_cover(page, slug=slug, title=item.get("title", ""))
    if cover_url and cover_url != (item.get("cover_url") or "").strip():
        item["cover_url"] = cover_url
        updated = True
    effective_cover = (item.get("cover_url") or "").strip()
    if effective_cover:
        update_existing_reader_covers(out_dir, item["title"], effective_cover)

    chapters = discover_chapters(page, series_url)
    if not chapters:
        refreshed_hash = discover_series_hash(page, item)
        if refreshed_hash and refreshed_hash != (item.get("hash") or "").strip():
            print(f"  -> Updated hash from '{item.get('hash', '')}' to '{refreshed_hash}'")
            item["hash"] = refreshed_hash
            updated = True
            series_url = build_series_url(item)
            page.goto(series_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
            refreshed_cover = discover_series_cover(page, slug=slug, title=item.get("title", ""))
            if refreshed_cover and refreshed_cover != (item.get("cover_url") or "").strip():
                item["cover_url"] = refreshed_cover
                updated = True
            effective_cover = (item.get("cover_url") or "").strip()
            if effective_cover:
                update_existing_reader_covers(out_dir, item["title"], effective_cover)
            chapters = discover_chapters(page, series_url)

    if not chapters:
        print(f"  ! No chapter links found on {series_url}.")
        return updated

    if last_ch == 0:
        latest_num, _ = chapters[-1]
        latest_label = format_ch_num(latest_num)
        if SEND_NEWEST_ON_BASELINE:
            target_chapters = chapters[-MAX_INITIAL_CHAPTERS:] if MAX_INITIAL_CHAPTERS > 0 else [chapters[-1]]
            print(f"  -> Initial run (latest Ch. {latest_label}); fetching {len(target_chapters)} newest chapter(s).")
        else:
            item["last_chapter"] = latest_label
            print(f"  -> Baselined at Chapter {latest_label}.")
            return True
    else:
        target_chapters = [(num, url) for num, url in chapters if num > last_ch]
        if not target_chapters:
            print("  -> Already up to date.")
            return updated

    for ch_num, ch_url in target_chapters:
        discovered_ch_hash = extract_hash_from_url(ch_url, slug)
        if discovered_ch_hash and discovered_ch_hash != (item.get("hash") or "").strip():
            print(f"  -> Syncing hash from chapter URL: '{item.get('hash', '')}' -> '{discovered_ch_hash}'")
            item["hash"] = discovered_ch_hash
            updated = True

        ch_label = format_ch_num(ch_num)
        print(f"  -> Fetching Chapter {ch_label}: {ch_url}")
        page.goto(ch_url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2000)

        image_urls = extract_chapter_panels(page)
        if len(image_urls) < MIN_PANELS_PER_CHAPTER:
            print(
                f"  ! Warning: only {len(image_urls)} panel(s) detected for Chapter {ch_label} "
                f"(possibly locked/early-access), skipping."
            )
            continue

        reader_html = build_reader_html(
            series_title=item["title"],
            ch_label=ch_label,
            image_urls=image_urls,
            index_rel_path="../../index.html",
            cover_url=effective_cover,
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

    return updated


def main():
    series_list = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    any_updated = False
    new_releases: list[dict] = []

    with Camoufox(headless=True) as browser:
        page = browser.new_page()

        for item in series_list:
            try:
                if process_series(page, item, new_releases):
                    any_updated = True
            except Exception as exc:
                print(f"  ! Error processing {item.get('title', item.get('slug'))}: {exc}")

    if any_updated:
        CONFIG_FILE.write_text(json.dumps(series_list, indent=2), encoding="utf-8")

    generate_index()

    if new_releases:
        send_link_digest_email(new_releases)
    else:
        print("No new chapters found across any series; no email sent.")


if __name__ == "__main__":
    main()

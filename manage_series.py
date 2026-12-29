import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from build_index import generate_index
from camoufox.sync_api import Camoufox
from scraper import discover_chapters, discover_series_cover, extract_chapter_num

CONFIG_FILE = Path("series.json")
CHAPTERS_DIR = Path("chapters")


def parse_input_url(url: str) -> tuple[str, str, float | None]:
    parsed = urlparse(url.strip())
    parts = [p for p in parsed.path.split("/") if p]
    if "comics" not in parts:
        raise ValueError(f"Expected an Asura Scans /comics/ URL, got: {url}")

    idx = parts.index("comics")
    comic_seg = parts[idx + 1]
    ch_num = extract_chapter_num(parsed.path)

    m = re.match(r"^(.+?)-([a-z0-9]{4,16})\$", comic_seg, re.IGNORECASE)
    if m:
        slug, series_hash = m.group(1).lower(), m.group(2).lower()
    else:
        slug, series_hash = comic_seg.lower(), ""

    return slug, series_hash, ch_num


def slug_to_title(slug: str) -> str:
    return " ".join(w.capitalize() for w in slug.split("-"))


def add_from_link(url: str, title: str | None = None) -> dict:
    slug, series_hash, benchmark_ch = parse_input_url(url)
    series_list = json.loads(CONFIG_FILE.read_text(encoding="utf-8")) if CONFIG_FILE.exists() else []

    series_url = (
        f"https://asurascans.com/comics/{slug}-{series_hash}"
        if series_hash
        else f"https://asurascans.com/comics/{slug}"
    )
    resolved_title = title or slug_to_title(slug)
    discovered_cover = ""
    found_chapters: list[tuple[float, str]] = []

    with Camoufox(headless=True) as browser:
        page = browser.new_page()
        page.goto(series_url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2500)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1000)

        discovered_cover = discover_series_cover(page, slug=slug, title=resolved_title)
        found_chapters = discover_chapters(page, series_url)

    last_ch = float(benchmark_ch) if benchmark_ch is not None else 0.0
    stored_ch = int(last_ch) if last_ch.is_integer() else last_ch

    entry = next((x for x in series_list if x["slug"] == slug), None)
    if entry:
        entry["hash"] = series_hash or entry.get("hash", "")
        entry["last_chapter"] = stored_ch
        if discovered_cover:
            entry["cover_url"] = discovered_cover
        if title:
            entry["title"] = title
    else:
        entry = {
            "slug": slug,
            "title": resolved_title,
            "hash": series_hash,
            "last_chapter": stored_ch,
            "cover_url": discovered_cover,
        }
        series_list.append(entry)

    CONFIG_FILE.write_text(json.dumps(series_list, indent=2), encoding="utf-8")
    generate_index()

    next_chapters = [(num, href) for num, href in found_chapters if num > last_ch]
    return {"entry": entry, "next_chapters": next_chapters}


def remove_series(slug: str, delete_files: bool = False) -> bool:
    if not CONFIG_FILE.exists():
        print("series.json not found.")
        return False

    series_list = json

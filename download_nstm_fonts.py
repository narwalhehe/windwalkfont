#!/usr/bin/env python3
"""Crawl iht.nstm.gov.tw (m1=3&m2=85) and download all Chinese font (字體) images."""

import asyncio
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

import aiohttp

BASE_URL = "https://iht.nstm.gov.tw"
LIST_URL = BASE_URL + "/industry/index.asp?m=&m1=3&m2=85&cls=1&page={page}"
DETAIL_URL = BASE_URL + "/industry/index-1.asp?m=&m1=3&m2=85&cls=1&id={item_id}"

OUT_DIR = Path("/home/joseph/Documents/Chinese Font")
IDS_FILE = Path("/tmp/nstm_ids.json")
IMAGES_FILE = Path("/tmp/nstm_images.json")
LOG_FILE = Path("/tmp/nstm_crawl.log")

MAX_PAGES = 630
CONCURRENCY = 24
TIMEOUT = aiohttp.ClientTimeout(total=30)


def log(msg: str) -> None:
    print(msg, flush=True)


async def fetch_bytes(session: aiohttp.ClientSession, sem: asyncio.Semaphore, url: str, retries: int = 4) -> bytes | None:
    for attempt in range(retries):
        try:
            async with sem:
                async with session.get(url, timeout=TIMEOUT) as resp:
                    if resp.status == 200:
                        return await resp.read()
                    if resp.status == 404:
                        return None
        except Exception as e:
            if attempt == retries - 1:
                log(f"ERROR fetching {url}: {e}")
        await asyncio.sleep(0.5 * (2 ** attempt))
    return None


async def collect_ids(session: aiohttp.ClientSession, sem: asyncio.Semaphore) -> list[str]:
    if IDS_FILE.exists():
        ids = json.loads(IDS_FILE.read_text())
        if len(ids) > 3000:
            log(f"Loaded {len(ids)} cached item IDs from {IDS_FILE}")
            return ids

    log(f"Phase 1: Fetching {MAX_PAGES} listing pages...")
    seen = set()
    ordered_ids = []
    pattern = re.compile(rb"index-1\.asp\?[^\"']*?id=(\d+)")

    done_pages = 0

    async def fetch_page(p: int):
        nonlocal done_pages
        data = await fetch_bytes(session, sem, LIST_URL.format(page=p))
        done_pages += 1
        if done_pages % 100 == 0:
            log(f"  Listing pages fetched: {done_pages}/{MAX_PAGES}")
        if not data:
            return p, []
        return p, [m.decode("ascii") for m in pattern.findall(data)]

    tasks = [fetch_page(p) for p in range(1, MAX_PAGES + 1)]
    results = await asyncio.gather(*tasks)
    results.sort(key=lambda x: x[0])

    empty_pages = []
    for p, page_ids in results:
        if not page_ids:
            empty_pages.append(p)
        for item_id in page_ids:
            if item_id not in seen:
                seen.add(item_id)
                ordered_ids.append(item_id)

    log(f"Phase 1 done: {len(ordered_ids)} unique item IDs found. Empty pages: {len(empty_pages)}")
    IDS_FILE.write_text(json.dumps(ordered_ids))
    return ordered_ids


async def collect_image_urls(session: aiohttp.ClientSession, sem: asyncio.Semaphore, item_ids: list[str]) -> list[dict]:
    if IMAGES_FILE.exists():
        imgs = json.loads(IMAGES_FILE.read_text())
        if len(imgs) >= len(item_ids) * 0.9:
            log(f"Loaded {len(imgs)} cached image entries from {IMAGES_FILE}")
            return imgs

    log(f"Phase 2: Fetching {len(item_ids)} detail pages...")
    # Match thumbnail links with mp=N and img src="../files/..."
    thumb_re = re.compile(
        r'href="[^"]*?\bmp=(\d+)[^"]*"[^>]*>\s*<img[^>]*?\bsrc="\.\./(files/[^"]+)"([^>]*)>',
        re.IGNORECASE | re.DOTALL,
    )
    alt_re = re.compile(r'alt="([^"]*)"', re.IGNORECASE)

    results = []
    anomalies = []
    done_count = 0

    async def process_item(item_id: str):
        nonlocal done_count
        data = await fetch_bytes(session, sem, DETAIL_URL.format(item_id=item_id))
        done_count += 1
        if done_count % 500 == 0:
            log(f"  Detail pages fetched: {done_count}/{len(item_ids)}")
        if not data:
            anomalies.append((item_id, "fetch_failed"))
            return []

        text = data.decode("cp950", errors="replace")
        matches = thumb_re.findall(text)
        item_imgs = []
        font_imgs = []
        for mp, rel_path, rest in matches:
            alt_m = alt_re.search(rest)
            alt = alt_m.group(1) if alt_m else ""
            item_imgs.append((mp, rel_path, alt))
            if "字體" in alt or (mp == "1" and "圖" not in alt):
                font_imgs.append({"id": item_id, "mp": mp, "path": rel_path, "alt": alt})

        if not font_imgs:
            # Fallback: if there is an mp=1 image at all, or any non-FH image
            for mp, rel_path, alt in item_imgs:
                if mp == "1" or not os.path.basename(rel_path).upper().startswith("FH"):
                    font_imgs.append({"id": item_id, "mp": mp, "path": rel_path, "alt": alt})
        if not font_imgs:
            anomalies.append((item_id, f"no_font_img (found {len(item_imgs)} imgs: {item_imgs})"))
        return font_imgs

    tasks = [process_item(iid) for iid in item_ids]
    nested = await asyncio.gather(*tasks)
    for sub in nested:
        results.extend(sub)

    log(f"Phase 2 done: {len(results)} font image entries found. Anomalies: {len(anomalies)}")
    for a in anomalies[:20]:
        log(f"  Anomaly: {a}")
    IMAGES_FILE.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    return results


async def download_images(session: aiohttp.ClientSession, sem: asyncio.Semaphore, entries: list[dict]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Deduplicate by path
    unique_paths = {}
    for e in entries:
        unique_paths[e["path"]] = e

    log(f"Phase 3: Downloading {len(unique_paths)} unique font images to {OUT_DIR}...")
    downloaded = 0
    skipped = 0
    failed = []

    async def dl_one(rel_path: str):
        nonlocal downloaded, skipped
        filename = os.path.basename(rel_path)
        dest = OUT_DIR / filename
        if dest.exists() and dest.stat().st_size > 0:
            skipped += 1
            return

        # Percent-encode path segments as UTF-8
        encoded_path = "/".join(urllib.parse.quote(part, safe="") for part in rel_path.split("/"))
        url = f"{BASE_URL}/{encoded_path}"
        data = await fetch_bytes(session, sem, url)
        if data and len(data) > 0:
            dest.write_bytes(data)
            downloaded += 1
            if downloaded % 500 == 0:
                log(f"  Downloaded: {downloaded} (skipped: {skipped})")
        else:
            failed.append((rel_path, url))

    tasks = [dl_one(p) for p in unique_paths]
    await asyncio.gather(*tasks)

    log(f"Phase 3 done: downloaded={downloaded}, skipped={skipped}, failed={len(failed)}")
    if failed:
        log("Failed URLs (first 20):")
        for f in failed[:20]:
            log(f"  {f}")


async def main() -> None:
    connector = aiohttp.TCPConnector(limit=CONCURRENCY, ssl=False)
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}
    sem = asyncio.Semaphore(CONCURRENCY)

    async with aiohttp.ClientSession(
        connector=connector,
        headers=headers,
        cookie_jar=aiohttp.DummyCookieJar(),
    ) as session:
        item_ids = await collect_ids(session, sem)
        entries = await collect_image_urls(session, sem, item_ids)
        if "--dry-run" in sys.argv:
            log("Dry run complete.")
            return
        await download_images(session, sem, entries)


if __name__ == "__main__":
    asyncio.run(main())

#!/usr/bin/env python3
"""
Social Card Publisher & Distribution Automator for aviperera.com RSS feed.
"""

import html
import json
import os
import pathlib
import re
import textwrap
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from PIL import Image, ImageDraw, ImageFont

from http_utils import enable_ipv4_preferred, fetch_bytes

enable_ipv4_preferred()

API_URL = "https://aviperera.com/wp-json/wp/v2/posts?per_page=10&_fields=title,link,date,excerpt"
RSS_FALLBACK_URL = "https://aviperera.com/feed/"
ARCHIVE_MIRROR_URL = "https://raw.githubusercontent.com/a-vip/avi-research-archive/main/docs/posts_index.json"
STATE_PATH = pathlib.Path("state/published_posts.json")
OUT_DIR = pathlib.Path("out/cards")
UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json,application/rss+xml,text/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def _parse_rss(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items: list[dict] = []
    for entry in root.findall(".//item"):
        title = html.unescape(re.sub(r"\s+", " ", (entry.findtext("title") or "")).strip())
        link = (entry.findtext("link") or "").strip()
        pub_date = (entry.findtext("pubDate") or "").strip()
        raw_desc = entry.findtext("description") or ""
        desc = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw_desc)).strip())
        if title and link:
            items.append({"title": title, "link": link, "pubDate": pub_date, "summary": desc[:260]})
    return items


def fetch_feed(_url: str = API_URL) -> list[dict]:
    try:
        raw = fetch_bytes(API_URL, headers=UA, timeout=20, retries=3)
        posts_raw = json.loads(raw.decode("utf-8"))
        items = []
        for p in posts_raw:
            title = html.unescape(re.sub(r"<[^>]+>", " ", (p.get("title") or {}).get("rendered", "")).strip())
            link = (p.get("link") or "").strip()
            pub_date = (p.get("date") or "").strip()
            raw_desc = (p.get("excerpt") or {}).get("rendered", "")
            desc = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw_desc)).strip())
            if title and link:
                items.append({"title": title, "link": link, "pubDate": pub_date, "summary": desc[:260]})
        if items:
            return items
    except Exception as e:
        print(f"[warn] WP REST API fetch failed ({e}); trying RSS fallback {RSS_FALLBACK_URL}")

    try:
        rss_bytes = fetch_bytes(RSS_FALLBACK_URL, headers=UA, timeout=20, retries=2)
        items = _parse_rss(rss_bytes)
        if items:
            return items
    except Exception as e:
        print(f"[warn] RSS fallback failed ({e}); trying GitHub mirror {ARCHIVE_MIRROR_URL}")

    try:
        raw_mirror = fetch_bytes(ARCHIVE_MIRROR_URL, headers=UA, timeout=20, retries=2)
        mirror = json.loads(raw_mirror.decode("utf-8"))
        items = []
        for p in (mirror.get("posts") or [])[:10]:
            title = html.unescape(re.sub(r"<[^>]+>", " ", p.get("title", "")).strip())
            link = (p.get("link") or "").strip()
            pub_date = (p.get("date") or "").strip()
            desc = html.unescape(re.sub(r"\s+", " ", p.get("excerpt", "")).strip())
            if title and link:
                items.append({"title": title, "link": link, "pubDate": pub_date, "summary": desc[:260]})
        if items:
            print(f"[OK] Tier 3 (GitHub Mirror): loaded {len(items)} posts from avi-research-archive")
            return items
    except Exception as e:
        print(f"[warn] GitHub mirror fallback failed ({e})")

    return []


def load_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def render_social_card(post: dict, idx: int) -> pathlib.Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    W, H = 1200, 1350
    img = Image.new("RGB", (W, H), "#050a16")
    draw = ImageDraw.Draw(img)

    # Architectural grid lines & top cyan glow bar
    for x in range(60, W, 60):
        draw.line([(x, 0), (x, H)], fill=(30, 41, 59), width=1)
    for y in range(60, H, 60):
        draw.line([(0, y), (W, y)], fill=(30, 41, 59), width=1)
    draw.rectangle([(80, 90), (W - 80, H - 90)], fill=(11, 18, 36), outline=(56, 189, 248), width=2)
    draw.rectangle([(80, 90), (W - 80, 102)], fill=(56, 189, 248))

    f_tag = load_font(26, bold=True)
    f_title = load_font(56, bold=True)
    f_body = load_font(32, bold=False)
    f_foot = load_font(26, bold=True)

    draw.text((135, 160), "NEW ANALYSIS · AVIPERERA.COM", fill="#38bdf8", font=f_tag)

    y = 240
    for line in textwrap.wrap(post["title"], width=28)[:6]:
        draw.text((135, y), line, fill="#f8fafc", font=f_title)
        y += 74

    y = max(y + 30, 680)
    draw.line([(135, y - 16), (420, y - 16)], fill="#818cf8", width=3)
    for line in textwrap.wrap(post["summary"], width=48)[:7]:
        draw.text((135, y), line, fill="#cbd5e1", font=f_body)
        y += 48

    draw.text((135, H - 185), "Avi Perera — AI Governance · International Law · SovDash", fill="#94a3b8", font=f_foot)
    draw.text((135, H - 145), post["link"], fill="#38bdf8", font=f_foot)

    slug = re.sub(r"[^a-z0-9]+", "-", post["title"].lower()).strip("-")[:45] or f"post-{idx}"
    out_file = OUT_DIR / f"{slug}.png"
    img.save(out_file, "PNG")
    return out_file


def post_to_bluesky(post: dict) -> str:
    handle = os.environ.get("BSKY_HANDLE", "").strip()
    pw = os.environ.get("BSKY_APP_PASSWORD", "").strip()
    if not handle or not pw:
        return "Skipped (BSKY secrets not set)"
    try:
        sess_req = urllib.request.Request(
            "https://bsky.social/xrpc/com.atproto.server.createSession",
            data=json.dumps({"identifier": handle, "password": pw}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(sess_req, timeout=15) as r:
            sess = json.loads(r.read().decode("utf-8"))
        jwt = sess["accessJwt"]
        did = sess["did"]
        text = f"New briefing: {post['title']}\n\n{post['link']}\n#AIGovernance #InternationalLaw #AISafety"
        payload = {
            "repo": did,
            "collection": "app.bsky.feed.post",
            "record": {
                "$type": "app.bsky.feed.post",
                "text": text[:300],
                "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            },
        }
        post_req = urllib.request.Request(
            "https://bsky.social/xrpc/com.atproto.repo.createRecord",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {jwt}"},
            method="POST",
        )
        with urllib.request.urlopen(post_req, timeout=15) as r:
            return f"Posted HTTP {r.getcode()}"
    except Exception as e:
        return f"Bluesky error: {e}"


def ping_indexnow(url: str) -> str:
    key = os.environ.get("INDEXNOW_KEY", "").strip()
    if not key:
        return "Skipped (INDEXNOW_KEY not set)"
    try:
        req = urllib.request.Request(
            "https://api.indexnow.org/indexnow",
            data=json.dumps({"host": "aviperera.com", "key": key, "urlList": [url]}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as r:
            return f"HTTP {r.getcode()}"
    except Exception as e:
        return f"IndexNow error: {e}"


def main() -> int:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {"published_urls": []}
    seen = set(state.get("published_urls", []))

    posts = fetch_feed(API_URL)
    if not posts:
        print("::warning::All 3 upstream tiers (WP REST, RSS, GitHub mirror) temporarily unreachable; skipping social card run.")
        return 0
    new_posts = [p for p in posts if p["link"] not in seen]

    # Always render a preview card for the latest post on manual run even if already seen
    targets = new_posts[:3] if new_posts else posts[:1]
    drafts = []
    for i, p in enumerate(targets, 1):
        card = render_social_card(p, i)
        bsky_res = post_to_bluesky(p) if p in new_posts else "Already syndicated"
        idx_res = ping_indexnow(p["link"]) if p in new_posts else "Already pinged"
        drafts.append(
            f"### {p['title']}\n- URL: {p['link']}\n- Card Artifact: `{card}`\n- Bluesky: {bsky_res}\n- IndexNow: {idx_res}\n\n"
            f"**LinkedIn / Substack Notes Ready Draft:**\n> {p['title']}\n>\n> {p['summary']}...\n>\n> Read full analysis: {p['link']}\n"
        )
        if p["link"] not in seen:
            state.setdefault("published_urls", []).append(p["link"])

    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    out_md = pathlib.Path("out/distribution_draft.md")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(drafts) if drafts else "No posts found.\n", encoding="utf-8")
    print(f"Processed {len(targets)} post(s); new={len(new_posts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

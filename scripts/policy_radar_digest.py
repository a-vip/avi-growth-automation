#!/usr/bin/env python3
"""
Weekly Global AI & LAWS Policy Delta Scanner.
Monitors UNODA/UNIDIR/EU/UK/NIST feeds and produces a structured Markdown delta
ready to review and add to global-ai-policy-tracker and ai-policy-timeline.
"""

import html
import json
import os
import pathlib
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from http_utils import enable_ipv4_preferred, fetch_bytes

enable_ipv4_preferred()

STATE_PATH = pathlib.Path("state/seen_policy_items.json")
OUT_PATH = pathlib.Path("out/policy_radar_digest.md")
UA = {"User-Agent": "AviPolicyRadar/1.0 (+https://aviperera.com)"}

FEEDS = [
    ("UK Gov AI & Digital", "https://www.gov.uk/search/news-and-communications.atom?topics%5B%5D=science-and-technology"),
    ("EU Digital Strategy", "https://digital-strategy.ec.europa.eu/en/rss.xml"),
    ("NIST News", "https://www.nist.gov/news-events/news/rss.xml"),
    ("UN News Peace & Security", "https://news.un.org/feed/subscribe/en/news/topic/peace-and-security/feed/rss.xml"),
]

POLICY_TERMS = ("artificial intelligence", "ai ", "autonomous", "weapon", "algorithm", "regulation", "treaty", "disarmament", "safety", "eu ai act")


def parse_feed(source_name: str, url: str) -> list[dict]:
    items = []
    try:
        data = fetch_bytes(url, headers=UA, timeout=20, retries=3)
        root = ET.fromstring(data)
        # Support both RSS2 <item> and Atom <entry>
        for entry in root.findall(".//item") + root.findall(".//{http://www.w3.org/2005/Atom}entry"):
            title = entry.findtext("title") or entry.findtext("{http://www.w3.org/2005/Atom}title") or ""
            link_el = entry.find("link")
            if link_el is None:
                link_el = entry.find("{http://www.w3.org/2005/Atom}link")
            link = ""
            if link_el is not None:
                link = (link_el.text or link_el.attrib.get("href") or "").strip()
            t_clean = html.unescape(re.sub(r"\s+", " ", title).strip())
            if t_clean and link and any(k in t_clean.lower() for k in POLICY_TERMS):
                items.append({"source": source_name, "title": t_clean, "url": link})
    except Exception as e:
        print(f"[warn] {source_name}: {e}")
    return items


def main() -> int:
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {"seen_urls": []}
    seen = set(state.get("seen_urls", []))

    hits = []
    for name, url in FEEDS:
        hits.extend(parse_feed(name, url))

    new_hits = [h for h in hits if h["url"] not in seen][:25]
    lines = [
        f"# Weekly Global AI & LAWS Policy Delta ({datetime.now(timezone.utc).strftime('%Y-%m-%d')})",
        "",
        f"Monitored **{len(FEEDS)}** multilateral/national feeds; found **{len(hits)}** AI/disarmament items (**{len(new_hits)}** new).",
        "",
    ]
    for h in (new_hits or hits[:12]):
        lines.append(f"- **{h['source']}:** [{h['title']}]({h['url']})")
        if h["url"] not in seen:
            state.setdefault("seen_urls", []).append(h["url"])

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    gh_sum = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_sum:
        with open(gh_sum, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    print(f"Policy hits={len(hits)} New={len(new_hits)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

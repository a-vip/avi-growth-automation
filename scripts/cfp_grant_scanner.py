#!/usr/bin/env python3
"""
Bi-weekly Grant, Fellowship & Call-for-Papers Opportunity Scanner.
Monitors public opportunity pages across UNIDIR, FLI, SFF, UKRI, Alan Turing Institute,
and GovAI/AI-safety hubs, scores matches, and prepares a prioritized GitHub issue digest.
"""

import html
import json
import os
import pathlib
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from http_utils import enable_ipv4_preferred, fetch_bytes

enable_ipv4_preferred()

STATE_PATH = pathlib.Path("state/seen_opportunities.json")
OUT_PATH = pathlib.Path("out/cfp_digest.md")
UA = {"User-Agent": "AviOpportunityScanner/1.0 (+https://aviperera.com)"}

SOURCES = [
    ("UNIDIR Opportunities", "https://unidir.org/careers-and-fellowships/"),
    ("Future of Life Institute Grants", "https://futureoflife.org/grantmaking/"),
    ("Survival & Flourishing Fund", "https://survivalandflourishing.fund/"),
    ("Alan Turing Institute Calls", "https://www.turing.ac.uk/work-turing/funding-and-collaboration"),
    ("UKRI Opportunity Finder", "https://www.ukri.org/opportunity/"),
]

KEYWORDS = {
    "autonomous weapon": 5,
    "disarmament": 4,
    "humanitarian law": 5,
    "ai governance": 5,
    "ai policy": 4,
    "ai safety": 4,
    "frontier": 3,
    "fellowship": 3,
    "grant": 3,
    "call for papers": 4,
    "symposium": 3,
    "regulation": 3,
    "compliance": 3,
    "researcher": 2,
}


def scan_source(name: str, url: str) -> list[dict]:
    found = []
    try:
        body = fetch_bytes(url, headers=UA, timeout=20, retries=3).decode("utf-8", errors="ignore")
        links = re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', body, re.S | re.I)
        for href, raw_txt in links:
            txt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw_txt)).strip())
            if len(txt) < 18 or len(txt) > 180:
                continue
            low = txt.lower()
            score = sum(w for kw, w in KEYWORDS.items() if kw in low)
            if score >= 3:
                abs_url = urllib.parse.urljoin(url, href)
                if abs_url.startswith("http"):
                    found.append({"source": name, "title": txt, "url": abs_url, "score": score})
    except Exception as e:
        print(f"[warn] {name} ({url}): {e}")
    return found


def main() -> int:
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {"seen_urls": []}
    seen = set(state.get("seen_urls", []))

    all_hits = []
    for name, url in SOURCES:
        all_hits.extend(scan_source(name, url))

    # Deduplicate by URL, sort highest score first
    dedup = {}
    for h in all_hits:
        u = h["url"]
        if u not in dedup or h["score"] > dedup[u]["score"]:
            dedup[u] = h
    ranked = sorted(dedup.values(), key=lambda x: x["score"], reverse=True)
    new_hits = [h for h in ranked if h["url"] not in seen][:20]

    lines = [
        f"# Grant, Fellowship & CFP Radar ({datetime.now(timezone.utc).strftime('%Y-%m-%d')})",
        "",
        f"Scanned **{len(SOURCES)}** institutions; found **{len(ranked)}** matching items (**{len(new_hits)}** newly discovered).",
        "",
    ]
    for h in (new_hits or ranked[:10]):
        lines.append(f"- **[{h['score']} pts · {h['source']}]** [{h['title']}]({h['url']})")
        if h["url"] not in seen:
            state.setdefault("seen_urls", []).append(h["url"])

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    gh_sum = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_sum:
        with open(gh_sum, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    print(f"Matched={len(ranked)} New={len(new_hits)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

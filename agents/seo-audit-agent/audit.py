#!/usr/bin/env python3
"""Daily SEO competitor audit.

Fetches each URL in competitors.txt, extracts on-page SEO signals, diffs against
yesterday's snapshot, and writes a Markdown report to reports/. If GEMINI_API_KEY
is set, Gemini adds a short "what changed and what to do about it" summary.
Runs free on GitHub Actions (see .github/workflows/daily-seo-competitor-audit.yml).
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import sys
from html.parser import HTMLParser

import requests

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
SNAP_DIR = HERE / "snapshots"
REPORT_DIR = ROOT / "reports"
UA = "Mozilla/5.0 (compatible; AgencyAuditBot/1.0)"
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


class SeoParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self.meta_description = ""
        self.canonical = ""
        self.robots = ""
        self.h1, self.h2 = [], []
        self.jsonld = 0
        self.images = 0
        self.images_no_alt = 0
        self.internal_links = 0
        self._stack = []
        self._buf = []
        self._skip = 0
        self.text_chars = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript"):
            self._skip += 1
            if tag == "script" and a.get("type") == "application/ld+json":
                self.jsonld += 1
        if tag == "meta":
            name = (a.get("name") or "").lower()
            if name == "description":
                self.meta_description = (a.get("content") or "").strip()
            elif name == "robots":
                self.robots = (a.get("content") or "").strip()
        elif tag == "link" and (a.get("rel") or "").lower() == "canonical":
            self.canonical = a.get("href") or ""
        elif tag == "img":
            self.images += 1
            if not (a.get("alt") or "").strip():
                self.images_no_alt += 1
        elif tag == "a" and (a.get("href") or "").startswith(("/", "#")):
            self.internal_links += 1
        if tag in ("title", "h1", "h2"):
            self._stack.append(tag)
            self._buf = []

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1
        if self._stack and self._stack[-1] == tag:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            self._stack.pop()
            if tag == "title":
                self.title = text
            elif tag == "h1" and text:
                self.h1.append(text)
            elif tag == "h2" and text:
                self.h2.append(text)

    def handle_data(self, data):
        if self._stack:
            self._buf.append(data)
        if not self._skip:
            self.text_chars.append(data)


def analyze(url: str) -> dict:
    snap = {"url": url, "fetched": dt.date.today().isoformat()}
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30, allow_redirects=True)
        snap["status"] = r.status_code
        snap["final_url"] = r.url
        p = SeoParser()
        p.feed(r.text)
        words = len(re.findall(r"\w+", " ".join(p.text_chars)))
        snap.update({
            "title": p.title,
            "title_len": len(p.title),
            "meta_description": p.meta_description,
            "meta_len": len(p.meta_description),
            "canonical": p.canonical,
            "robots": p.robots,
            "h1": p.h1[:5],
            "h2_count": len(p.h2),
            "h2": p.h2[:15],
            "jsonld_blocks": p.jsonld,
            "images": p.images,
            "images_missing_alt": p.images_no_alt,
            "internal_links": p.internal_links,
            "word_count": words,
            "content_hash": hashlib.sha256(" ".join(p.text_chars).encode()).hexdigest()[:12],
        })
    except requests.RequestException as e:
        snap["status"] = 0
        snap["error"] = str(e)[:200]
    return snap


WATCH = ["status", "title", "meta_description", "canonical", "robots", "h1", "h2",
         "jsonld_blocks", "word_count"]


def diff(old: dict, new: dict) -> list:
    changes = []
    for k in WATCH:
        if old.get(k) != new.get(k):
            if k == "word_count" and old.get(k) and abs(new.get(k, 0) - old[k]) / max(old[k], 1) < 0.1:
                continue  # ignore <10% word-count noise
            changes.append({"field": k, "before": old.get(k), "after": new.get(k)})
    return changes


def slug(url: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", url.lower()).strip("-")[:80]


def gemini_summary(all_changes: dict):
    key = os.getenv("GEMINI_API_KEY")
    if not key or not all_changes:
        return None
    prompt = (
        "These are day-over-day on-page SEO changes detected on competitor pages. "
        "In under 150 words, say what each competitor appears to be doing and give 2 to 3 concrete "
        "actions for our agency's clients. Stick to the data; do not speculate beyond it.\n\n"
        + json.dumps(all_changes, ensure_ascii=False)[:20000]
    )
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"contents": [{"role": "user", "parts": [{"text": prompt}]}]},
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:  # report must still be produced
        return f"(Gemini summary unavailable: {e})"


def main() -> int:
    urls = [
        l.strip() for l in (HERE / "competitors.txt").read_text().splitlines()
        if l.strip() and not l.startswith("#")
    ]
    SNAP_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)
    today = dt.date.today().isoformat()
    lines = [f"# SEO competitor audit: {today}\n"]
    all_changes = {}

    for url in urls:
        new = analyze(url)
        path = SNAP_DIR / f"{slug(url)}.json"
        old = json.loads(path.read_text()) if path.exists() else None
        lines.append(f"## {url}\n")
        if new.get("error") or new.get("status", 0) >= 400:
            lines.append(f"- Fetch problem: status {new.get('status')} {new.get('error', '')}\n")
        else:
            lines.append(
                f"- Title ({new['title_len']} chars): {new['title'] or '(none)'}\n"
                f"- Meta description: {new['meta_len']} chars\n"
                f"- H1: {', '.join(new['h1']) or '(none)'}\n"
                f"- Words: {new['word_count']} | H2s: {new['h2_count']} | JSON-LD blocks: {new['jsonld_blocks']}\n"
                f"- Images missing alt: {new['images_missing_alt']}/{new['images']}\n"
            )
        if old is None:
            lines.append("- First snapshot saved. Changes will show from tomorrow.\n")
        else:
            changes = diff(old, new)
            if changes:
                all_changes[url] = changes
                lines.append("**Changes since last run:**\n")
                for c in changes:
                    lines.append(f"- `{c['field']}`: {c['before']!r} -> {c['after']!r}")
                lines.append("")
            else:
                lines.append("- No meaningful changes.\n")
        path.write_text(json.dumps(new, indent=2, ensure_ascii=False))

    summary = gemini_summary(all_changes)
    if summary:
        lines.insert(1, f"## Summary\n\n{summary}\n")
    (REPORT_DIR / f"{today}.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Report written: reports/{today}.md ({len(urls)} URLs, {len(all_changes)} with changes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

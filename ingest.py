"""Serenity — ingest layer (Phase 1).

Pulls fresh news for every watchlist name and appends new items to an
append-only report log (reports/reports.jsonl), each with a monotonic integer
id (so the UI can cite "Report 327"). Free, no API key required.

Sources, easiest -> richest (add the latter two in Phase 2):
  * Google News RSS  — implemented here (free, no key)
  * FMP earnings-call transcripts — stub below, lights up if FMP_API_KEY is set
  * SEC EDGAR filings — TODO (free; needs ticker->CIK map)

Run:  python ingest.py
"""
import hashlib
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import feedparser

import config

UA = "Mozilla/5.0 (SerenityResearch/0.1; +local)"


def _strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _hash(ticker: str, title: str) -> str:
    return hashlib.sha1(f"{ticker}|{title}".encode("utf-8")).hexdigest()[:16]


def _load_seen() -> set:
    if config.SEEN_FILE.exists():
        try:
            return set(json.loads(config.SEEN_FILE.read_text(encoding="utf-8")))
        except Exception:
            return set()
    return set()


def _next_id() -> int:
    if not config.REPORTS_FILE.exists():
        return 1
    with open(config.REPORTS_FILE, encoding="utf-8") as f:
        return sum(1 for _ in f) + 1


def google_news(query: str, limit: int):
    """Fetch a few recent news items for a query via Google News RSS."""
    q = urllib.parse.quote_plus(query)
    url = (f"https://news.google.com/rss/search?q={q}"
           "&hl=en-US&gl=US&ceid=US:en")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            feed = feedparser.parse(r.read())
    except Exception as e:
        print(f"  ! news fetch failed for '{query}': {e}")
        return []
    items = []
    for e in feed.entries[:limit]:
        src = ""
        if isinstance(e.get("source"), dict):
            src = e["source"].get("title", "")
        items.append({
            "title": _strip_html(e.get("title", "")),
            "summary": _strip_html(e.get("summary", "")),
            "link": e.get("link", ""),
            "published": e.get("published", ""),
            "source": src or "news",
        })
    return items


def fmp_transcripts(ticker: str, limit: int = 1):
    """Stub: most recent earnings-call transcript via FMP, if FMP_API_KEY is set.
    Earnings-call Q&A is the highest-signal exec-breadcrumb source. Phase 2 will
    chunk these; for now we ingest a short excerpt as one report."""
    if not config.FMP_API_KEY:
        return []
    # US tickers only for the simple endpoint; international needs mapping.
    base = ticker.split(".")[0]
    url = (f"https://financialmodelingprep.com/api/v3/earning_call_transcript/"
           f"{base}?limit={limit}&apikey={config.FMP_API_KEY}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read())
    except Exception:
        return []
    out = []
    for t in (data or [])[:limit]:
        content = (t.get("content") or "")[:4000]
        if not content:
            continue
        out.append({
            "title": f"{base} earnings call Q{t.get('quarter','')} {t.get('year','')}",
            "summary": content,
            "link": "",
            "published": t.get("date", ""),
            "source": "earnings-call",
        })
    return out


def main():
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    watch = config.load_watchlist()
    if not watch:
        print("No watchlist found (is ../portfolio-viewer/data.js present?).")
        sys.exit(1)

    seen = _load_seen()
    next_id = _next_id()
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    added = 0

    print(f"Ingesting news for {len(watch)} names "
          f"({config.NEWS_PER_TICKER}/name)...")
    with open(config.REPORTS_FILE, "a", encoding="utf-8") as out:
        for w in watch:
            sources = google_news(w["name"], config.NEWS_PER_TICKER)
            sources += fmp_transcripts(w["ticker"])
            for item in sources:
                if not item["title"]:
                    continue
                h = _hash(w["ticker"], item["title"])
                if h in seen:
                    continue
                seen.add(h)
                rec = {
                    "id": next_id,
                    "ticker": w["ticker"],
                    "name": w["name"],
                    "date": item.get("published") or now,
                    "ingested_at": now,
                    "source": item["source"],
                    "title": item["title"],
                    "summary": item["summary"][:600],
                    "link": item["link"],
                }
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                next_id += 1
                added += 1

    config.SEEN_FILE.write_text(json.dumps(sorted(seen)), encoding="utf-8")
    total = next_id - 1
    print(f"Added {added} new reports. Corpus now {total} reports "
          f"-> {config.REPORTS_FILE}")


if __name__ == "__main__":
    main()

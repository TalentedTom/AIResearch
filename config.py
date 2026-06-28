"""AI Research — shared config + watchlist loader.

Reads keys from AIResearch/.env (or the real environment). The watchlist is
pulled straight from the portfolio dashboard's data.js so AI Research always
tracks the same book.
"""
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORTS_DIR = ROOT / "reports"
REPORTS_FILE = REPORTS_DIR / "reports.jsonl"   # append-only log, one JSON per line
SEEN_FILE = REPORTS_DIR / "seen.json"          # dedup hashes
CARDS_FILE = ROOT / "cards.json"               # synthesis output (served to the UI)

# Watchlist source: the portfolio dashboard's data.js (sibling repo).
DATA_JS = ROOT.parent / "portfolio-viewer" / "data.js"


def _load_dotenv():
    """Minimal .env loader so keys can live in AIResearch/.env without exporting."""
    envf = ROOT / ".env"
    if not envf.exists():
        return
    for line in envf.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

MODEL = os.environ.get("AIRESEARCH_MODEL", "claude-opus-4-8")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
FMP_API_KEY = os.environ.get("FMP_API_KEY")          # optional: earnings-call transcripts
NEWS_PER_TICKER = int(os.environ.get("AIRESEARCH_NEWS_PER_TICKER", "4"))
SYNTH_REPORT_LIMIT = int(os.environ.get("AIRESEARCH_REPORT_LIMIT", "180"))


def load_watchlist():
    """Return [{'ticker':..., 'name':...}, ...] from the portfolio data.js."""
    if not DATA_JS.exists():
        return []
    raw = DATA_JS.read_text(encoding="utf-8")
    m = re.match(r"^\s*window\.PORTFOLIO_DATA\s*=\s*", raw)
    body = raw[m.end():].rstrip() if m else raw
    if body.endswith(";"):
        body = body[:-1].rstrip()
    data = json.loads(body)
    out, seen = [], set()
    for row in data.get("en", []):
        t = str(row.get("Ticker") or "").strip()
        n = str(row.get("Name") or "").strip()
        if not t or t in seen:
            continue
        seen.add(t)
        out.append({"ticker": t, "name": n or t})
    return out

# AI Research (Phase 1 prototype)

A personal research terminal: it ingests news (and, optionally, earnings-call
transcripts) for your portfolio watchlist, then uses Claude to synthesise the
corpus into **materiality-ranked theme cards** with per-company implications and
"why the market missed it" notes — the same shape as the reference dashboard
that inspired this.

```
ingest.py     news/transcripts  ->  reports/reports.jsonl   (append-only, numbered)
synthesize.py reports + Claude   ->  cards.json              (themed cards)
index.html    cards.json         ->  scrollable card UI
```

The watchlist is read automatically from `../portfolio-viewer/data.js`, so
AI Research always tracks the same book as the dashboard.

## Setup

```bash
cd AIResearch
pip install -r requirements.txt
cp .env.example .env          # then put your ANTHROPIC_API_KEY in .env
```

`ANTHROPIC_API_KEY` is required for `synthesize.py`. Ingest works with no keys
(Google News RSS). Set `FMP_API_KEY` to also pull earnings-call transcripts —
the highest-signal source for executive breadcrumbs.

## Run

```bash
python ingest.py        # fetch fresh reports for every watchlist name
python synthesize.py    # cluster -> materiality -> per-company reads (Claude)
python -m http.server 8000   # then open http://localhost:8000
```

The UI shows bundled `sample_cards.json` until you've generated a real
`cards.json`, so you can see the layout before wiring the API key.

## What's Phase 1 vs later

- **Phase 1 (this):** Google News RSS + optional FMP transcripts -> Claude
  synthesis -> card UI. Reproduces ~80% of the reference terminal.
- **Phase 2:** SEC EDGAR filings; chunked earnings-call Q&A; **exec media
  interviews** (YouTube auto-captions via `yt-dlp`, podcast transcripts via
  Whisper) — the breadcrumb sources that need more plumbing.
- **Automation:** schedule `ingest && synthesize` on a cron / GitHub Action so
  it self-refreshes like the "generated 2 hours ago" original.

## Notes

- Synthesis uses `claude-opus-4-8` with adaptive thinking and structured-output
  JSON (`output_config.format`), so cards always parse. Change the model via
  `AIRESEARCH_MODEL`.
- Cost: one synthesis call per run over the recent corpus. Prompt caching on the
  system prompt keeps repeated runs cheaper.
- Everything is grounded: the model is instructed to cite `[Report N]` and not
  invent facts beyond the corpus.

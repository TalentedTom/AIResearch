"""AI Research — synthesis layer (Phase 1).

Reads the recent report corpus, asks Claude (Opus 4.8) to cluster it into
materiality-ranked themes with per-company implications and "why the market
missed it" notes, and writes cards.json for the UI.

Run:  python synthesize.py   (needs ANTHROPIC_API_KEY in AIResearch/.env)
"""
import json
import sys
from datetime import datetime, timezone

import config

SYSTEM = """You are AI Research, a private equity-research synthesis engine for an \
investor focused on the AI-infrastructure and semiconductor supply chain. You \
are given a corpus of dated research reports (news items, filings, and \
management/executive commentary), each tagged [Report N].

Your job:
1. Cluster the reports into a small number of THEMES (typically 3-8) that cut \
across multiple reports and matter to this portfolio.
2. For each theme assess MATERIALITY (high / medium / low) from portfolio \
relevance, novelty (is this non-consensus?), and actionability.
3. Write a tight SYNTHESIS paragraph, citing the reports you used inline as \
[Report N]. Prioritise management/executive breadcrumbs — things a CEO, CFO or \
CTO let slip in an interview or on a call — and second-order implications the \
market may be overlooking.
4. List the COMPANIES affected: ticker (if known), name, a stance \
(bullish / bearish / neutral), a one-line implication, and a "why_missed" note \
explaining why the market may be overlooking it (leave why_missed as an empty \
string when the read is obvious).

Rules: ground every claim in the provided reports; never invent facts or numbers \
not in the corpus. Every theme must cite at least one report id. Prefer \
specific, falsifiable reads over generic commentary."""

CARDS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "themes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "title": {"type": "string"},
                    "materiality": {"type": "string",
                                    "enum": ["high", "medium", "low"]},
                    "report_ids": {"type": "array", "items": {"type": "integer"}},
                    "synthesis": {"type": "string"},
                    "companies": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "ticker": {"type": "string"},
                                "name": {"type": "string"},
                                "stance": {"type": "string",
                                           "enum": ["bullish", "bearish", "neutral"]},
                                "implication": {"type": "string"},
                                "why_missed": {"type": "string"},
                            },
                            "required": ["name", "stance", "implication", "why_missed"],
                        },
                    },
                },
                "required": ["title", "materiality", "report_ids",
                             "synthesis", "companies"],
            },
        },
    },
    "required": ["themes"],
}


def load_recent_reports(limit):
    if not config.REPORTS_FILE.exists():
        return []
    rows = []
    with open(config.REPORTS_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows[-limit:]


def main():
    if not config.ANTHROPIC_API_KEY:
        print("ERROR: ANTHROPIC_API_KEY not set. Add it to AIResearch/.env "
              "(see .env.example), then re-run.")
        sys.exit(1)

    reports = load_recent_reports(config.SYNTH_REPORT_LIMIT)
    if not reports:
        print("No reports yet — run `python ingest.py` first.")
        sys.exit(1)

    corpus = "\n".join(
        f"[Report {r['id']}] ({r.get('date','')}, {r.get('ticker','')} "
        f"{r.get('name','')}, {r.get('source','')}) "
        f"{r.get('title','')} — {r.get('summary','')}".strip()
        for r in reports
    )

    import anthropic
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env

    user = (f"Here is the current research corpus ({len(reports)} reports). "
            "Synthesise it into themed cards per your instructions.\n\n" + corpus)

    print(f"Synthesising {len(reports)} reports with {config.MODEL} ...")
    resp = client.messages.create(
        model=config.MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        output_config={"effort": "high",
                       "format": {"type": "json_schema", "schema": CARDS_SCHEMA}},
        system=[{"type": "text", "text": SYSTEM,
                 "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
    )

    if resp.stop_reason == "refusal":
        print("Model declined the request (stop_reason=refusal).")
        sys.exit(2)

    text = next((b.text for b in resp.content if b.type == "text"), "")
    data = json.loads(text)
    out = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "model": resp.model,
        "report_count": len(reports),
        "themes": data.get("themes", []),
    }
    config.CARDS_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
    u = resp.usage
    print(f"Wrote {config.CARDS_FILE} — {len(out['themes'])} themes from "
          f"{len(reports)} reports.")
    print(f"Tokens: in={u.input_tokens} out={u.output_tokens} "
          f"cache_read={getattr(u, 'cache_read_input_tokens', 0)}")


if __name__ == "__main__":
    main()

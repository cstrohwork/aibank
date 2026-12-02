#!/usr/bin/env python3
"""
AIBank Capital Signal Intelligence — Autonomous Gemini Publications Pipeline.
Generates, validates, and records manifests for:
  - Mon–Fri 7:00 AM ET: Daily Market Brief (Premarket)
  - Mon–Fri 5:00 PM ET: Daily Market Brief (After-Market)
  - Saturday: Week in Review (5-section retrospective)
  - Sunday: The Week Ahead (5-section forward roadmap)

Enforces:
  - America/New_York DST-aware gating & U.S. market holiday checks
  - Idempotent publication IDs
  - Split IPO coverage: Upcoming IPOs (next 1–2 weeks) & Recent Filings vs. Recent IPO Performance (<= 30 days)
  - Strict structural validation and machine-readable Publication Manifest JSON
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    import requests
except ImportError:
    requests = None

ET = ZoneInfo("America/New_York")

US_MARKET_HOLIDAYS_2026 = {
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03",
    "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07",
    "2026-11-26", "2026-12-25",
}

DEFAULT_MODEL_CHAIN = [
    os.environ.get("GEMINI_MODEL", "").strip() or "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
]


def resolve_edition(now_et: dt.datetime, requested: str, force: bool) -> tuple[str | None, str]:
    weekday = now_et.weekday()  # 0=Mon .. 6=Sun
    date_str = now_et.strftime("%Y-%m-%d")

    if requested != "auto":
        return requested, f"{date_str}T{now_et.strftime('%H:%M:%S%z')}"

    if weekday < 5:
        if date_str in US_MARKET_HOLIDAYS_2026 and not force:
            return None, "U.S. market holiday"
        if now_et.hour == 7 or (force and now_et.hour < 15):
            return "premarket", f"{date_str}T07:00:00{now_et.strftime('%z')}"
        if now_et.hour == 17 or (force and now_et.hour >= 15):
            return "aftermarket", f"{date_str}T17:00:00{now_et.strftime('%z')}"
        return None, f"Outside ET target hour ({now_et.hour}:00 ET)"
    elif weekday == 5:
        if now_et.hour == 10 or force:
            return "week_in_review", f"{date_str}T10:00:00{now_et.strftime('%z')}"
        return None, f"Outside Saturday 10:00 ET target ({now_et.hour}:00 ET)"
    else:
        if now_et.hour == 10 or force:
            return "week_ahead", f"{date_str}T10:00:00{now_et.strftime('%z')}"
        return None, f"Outside Sunday 10:00 ET target ({now_et.hour}:00 ET)"


def build_prompt(edition: str, now_et: dt.datetime) -> str:
    date_label = now_et.strftime("%A, %B %-d, %Y")
    ipo_rule = (
        "Section on IPOs & Capital Markets Pipeline MUST prioritize upcoming IPOs over the next 1–2 weeks "
        "and recent SEC S-1/F-1 filings first, explicitly split into two subsections: "
        "(a) 'Upcoming IPOs (Next 1–2 Weeks) & Recent SEC Filings' (roadshows, pricing windows, S-1 updates), and "
        "(b) 'Recent IPO Performance (Past 30 Days)' (only IPOs debuted within the last week to 1 month max, "
        "with offer price vs. current trading performance), followed by Debt Capital Markets & Credit Conditions."
    )
    if edition in ("premarket", "aftermarket"):
        mode_note = (
            "Premarket Edition (7:00 AM ET): index futures, overnight catalysts, prior close."
            if edition == "premarket"
            else "After-Market Edition (5:00 PM ET): confirmed cash-index closes, realized session rotation, next-session implications."
        )
        return (
            f"Produce the institutional AIBank Capital Signal Daily Market Brief for {date_label} ({mode_note}).\n"
            "Return ONLY valid standalone HTML5 (no markdown fences) containing:\n"
            "1) Market Pulse grid (S&P 500, Dow, Nasdaq, Russell 2000, US 2Y/10Y/30Y, VIX, DXY, WTI, Brent, Gold, BTC, ETH) with timestamps.\n"
            "2) Exactly 6 numbered <h2> sections:\n"
            "   <h2>1. Opening Market Projections &amp; Stock Futures</h2> (or Session Performance for after-market)\n"
            "   <h2>2. Previous Market Close</h2>\n"
            "   <h2>3. Global Markets Snapshot</h2> (HTML table: Nikkei 225, KOSPI, CSI 300, Hang Seng, STOXX 600, DAX, FTSE 100)\n"
            "   <h2>4. Economic Calendar &amp; Macro Data Watch</h2>\n"
            "   <h2>5. Major Corporate Headlines</h2> (AI infrastructure, semiconductors, power/utilities, earnings, M&A)\n"
            "   <h2>6. IPOs &amp; Capital Markets Pipeline</h2>\n"
            f"{ipo_rule}\n"
            "Use verified, timestamped live data with inline <a href='...'> source links. Never fabricate figures."
        )
    elif edition == "week_in_review":
        return (
            f"Produce the institutional Saturday Week in Review for {date_label} | Week in Review.\n"
            "Return ONLY valid standalone HTML5 (no markdown fences) with Market Pulse and exactly 5 numbered <h2> sections: "
            "<h2>1. Weekly Market Close &amp; Asset Performance</h2>, <h2>2. Global Markets Snapshot — Weekly Performance</h2> (table), "
            "<h2>3. Weekly Macroeconomic Retrospective</h2>, <h2>4. Corporate Earnings &amp; Sector Recap</h2>, "
            "<h2>5. IPOs &amp; Capital Markets Pipeline</h2>.\n"
            f"{ipo_rule}"
        )
    else:
        return (
            f"Produce the institutional Sunday The Week Ahead for {date_label} | The Week Ahead.\n"
            "Return ONLY valid standalone HTML5 (no markdown fences) with Market Pulse and exactly 5 numbered <h2> sections: "
            "<h2>1. Weekly Market Close &amp; Asset Performance Baseline</h2>, <h2>2. Global Markets Snapshot — Positioning for the Week Ahead</h2> (table), "
            "<h2>3. Macroeconomic Calendar</h2> (Mon–Fri roadmap), <h2>4. Major Corporate Headlines &amp; Earnings to Watch</h2>, "
            "<h2>5. IPOs &amp; Capital Markets Pipeline</h2>.\n"
            f"{ipo_rule}"
        )


def strip_markdown_fences(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:html)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def call_gemini_with_search(api_key: str, prompt: str, max_retries: int = 2) -> tuple[str, list[dict], str]:
    if requests is None:
        raise RuntimeError("requests package is required for live Gemini API calls")

    seen = set()
    models = [m for m in DEFAULT_MODEL_CHAIN if not (m in seen or seen.add(m))]
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.2},
    }
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
    last_err = None

    for model in models:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(1, max_retries + 1):
            try:
                resp = requests.post(endpoint, headers=headers, json=payload, timeout=180)
                if resp.status_code in (404, 403):
                    last_err = f"{model} returned HTTP {resp.status_code}: {resp.text[:200]}"
                    print(f"Model fallback triggered: {last_err}")
                    break
                resp.raise_for_status()
                data = resp.json()
                text = strip_markdown_fences(data["candidates"][0]["content"]["parts"][0]["text"])
                grounding = data["candidates"][0].get("groundingMetadata", {})
                sources = [
                    {
                        "title": chunk.get("web", {}).get("title", "Source"),
                        "url": chunk.get("web", {}).get("uri", ""),
                    }
                    for chunk in grounding.get("groundingChunks", [])
                    if chunk.get("web", {}).get("uri")
                ]
                return text, sources, model
            except Exception as exc:
                last_err = f"{model} attempt {attempt}: {exc}"
                time.sleep(2 ** attempt)

    raise RuntimeError(f"Gemini API failed across models {models}: {last_err}")


def validate_html(html_text: str, edition: str) -> dict:
    expected_sections = 6 if edition in ("premarket", "aftermarket") else 5
    h2_sections = re.findall(r"<h2[^>]*>\s*\d+\.\s+[^<]+</h2>", html_text, flags=re.IGNORECASE)
    has_pulse = "Market Pulse" in html_text
    has_placeholders = any(tok in html_text for tok in ("[TBD]", "[Insert", "TODO:", "PLACEHOLDER"))
    has_upcoming_ipo = "Upcoming IPO" in html_text
    has_recent_ipo = "Recent IPO" in html_text
    passed = (
        len(h2_sections) == expected_sections
        and has_pulse
        and not has_placeholders
        and has_upcoming_ipo
        and has_recent_ipo
    )
    return {
        "passed": passed,
        "expected_sections": expected_sections,
        "found_sections": len(h2_sections),
        "has_market_pulse": has_pulse,
        "has_placeholders": has_placeholders,
        "has_upcoming_ipo_subsection": has_upcoming_ipo,
        "has_recent_ipo_subsection": has_recent_ipo,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Capital Signal Gemini Publications Generator")
    parser.add_argument("--edition", default="auto", choices=["auto", "premarket", "aftermarket", "week_in_review", "week_ahead"])
    parser.add_argument("--mode", default="shadow", choices=["shadow", "publish"])
    parser.add_argument("--force", default="false")
    parser.add_argument("--output-root", default="CapitalSignal")
    parser.add_argument("--validate-file", default="", help="Validate an existing HTML file without calling Gemini API")
    args = parser.parse_args()

    now_et = dt.datetime.now(ET)
    if args.validate_file:
        html_path = Path(args.validate_file)
        result = validate_html(html_path.read_text(encoding="utf-8"), args.edition if args.edition != "auto" else "premarket")
        print(json.dumps(result, indent=2))
        return 0 if result["passed"] else 1

    force = str(args.force).lower() == "true"
    edition, scheduled_ref = resolve_edition(now_et, args.edition, force)
    if edition is None:
        print(f"Skipping run: {scheduled_ref}")
        return 0

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: GEMINI_API_KEY secret is not configured.", file=sys.stderr)
        return 2

    date_str = now_et.strftime("%Y-%m-%d")
    pub_id = f"{'daily' if edition in ('premarket', 'aftermarket') else 'weekly'}-{date_str}-{edition}"
    prompt = build_prompt(edition, now_et)
    html_body, sources, active_model = call_gemini_with_search(api_key, prompt)
    validation = validate_html(html_body, edition)

    if edition == "premarket":
        out_dir = Path(args.output_root) / "daily" / date_str
    elif edition == "aftermarket":
        out_dir = Path(args.output_root) / "daily" / date_str / "close"
    else:
        out_dir = Path(args.output_root) / "weekly" / date_str

    if args.mode == "shadow":
        out_dir = Path("artifacts/publications/shadow") / out_dir

    out_dir.mkdir(parents=True, exist_ok=True)
    html_file = out_dir / "index.html"
    manifest_file = out_dir / "manifest.json"

    html_file.write_text(html_body, encoding="utf-8")
    manifest = {
        "publication_id": pub_id,
        "edition_type": edition,
        "publication_date": date_str,
        "scheduled_publication_time_et": scheduled_ref,
        "generation_timestamp_et": now_et.isoformat(),
        "model_and_config_id": active_model,
        "source_revision_sha": os.environ.get("GITHUB_SHA", "local"),
        "deployment_mode": args.mode,
        "validation": validation,
        "source_references": sources,
        "artifacts": {"html": str(html_file), "manifest": str(manifest_file)},
    }
    manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Generated {pub_id} with {active_model} -> {html_file} (validation={json.dumps(validation)})")
    return 0 if validation["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

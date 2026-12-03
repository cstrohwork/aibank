"""Refresh the public source-availability checkpoint for curated disclosures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import random
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DIRECTORY = Path(__file__).resolve().parents[1] / "CapitalSignal" / "sustainability"
MAX_BYTES = 4_000_000


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.ignored_tag = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.ignored_tag = tag

    def handle_endtag(self, tag):
        if tag == self.ignored_tag:
            self.ignored_tag = None

    def handle_data(self, data):
        if self.ignored_tag is None:
            self.parts.append(data)


def normalized(text):
    return " ".join(text.casefold().split())


def check_report(row):
    request = Request(row["url"], headers={"User-Agent": "CapitalSignal Sustainability Research/1.0"})
    for attempt in range(1, 4):
        retry_after = None
        try:
            with urlopen(request, timeout=15) as response:
                data = response.read(MAX_BYTES + 1)
                if response.headers.get_content_type() != "text/html" or len(data) > MAX_BYTES:
                    return "review", "Unexpected source response", attempt
                parser = VisibleText()
                parser.feed(data.decode(response.headers.get_content_charset() or "utf-8", errors="replace"))
                if normalized(row["report"]) in normalized(" ".join(parser.parts)):
                    return "confirmed", "Report title found on issuer site", attempt
                return "review", "Report title missing from issuer page", attempt
        except HTTPError as exc:
            reason = f"HTTP {exc.code}"
            if exc.code not in {408, 425, 429} and exc.code < 500:
                return "unavailable", reason, attempt
            retry_after = exc.headers.get("Retry-After")
        except (URLError, TimeoutError, OSError):
            reason = "Source request failed"
        if retry_after:
            # Defer to the next run when a provider asks for a longer wait.
            if not retry_after.isdigit() or int(retry_after) > 20:
                return "unavailable", reason, attempt
        if attempt < 3:
            time.sleep(max(int(retry_after or 0), 2 ** attempt + random.random()))
    return "unavailable", reason, attempt


def refresh(directory=DIRECTORY, run_url=None):
    data = json.loads((directory / "disclosures.json").read_text(encoding="utf-8"))
    if not data or len({row["ticker"] for row in data}) != len(data):
        raise ValueError("A nonempty, unique issuer roster is required")
    if any(not re.fullmatch(r"[A-Z.]+", row["ticker"]) or not row["metrics"] for row in data):
        raise ValueError("Invalid issuer or empty metrics")
    with ThreadPoolExecutor(max_workers=3) as pool:
        checks = list(pool.map(check_report, data))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        previous = json.loads((directory / "status.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        previous = {}
    old_reports = {row["ticker"]: row for row in previous.get("reports", [])}
    reports = []
    for row, (result, detail, attempts) in zip(data, checks):
        prior = old_reports.get(row["ticker"], {})
        same_report = all(prior.get(key) == row[key] for key in ("url", "report"))
        last_confirmed = now if result == "confirmed" else prior.get("last_confirmed_at") if same_report else None
        reports.append(dict(row, result=result, detail=detail, attempts=attempts, last_confirmed_at=last_confirmed))
    confirmed = sum(row["result"] == "confirmed" for row in reports)
    status = {
        "schema_version": 1,
        "checked_at": now,
        "run_url": run_url,
        "issuer_count": len(reports),
        "confirmed_count": confirmed,
        "metric_count": sum(len(row["metrics"]) for row in reports),
        "reports": reports,
    }
    temporary = directory / "status.json.tmp"
    temporary.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(directory / "status.json")
    print(f"Confirmed {confirmed}/{len(reports)} issuer report titles")
    return confirmed == len(reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-url")
    args = parser.parse_args()
    raise SystemExit(0 if refresh(run_url=args.run_url) else 1)

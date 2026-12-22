"""Collect SEC-rendered financial statements, retaining original table cells and source.
Bounded pilot only; no fabricated normalized values. Run in the existing ingestion job.
"""
import datetime as dt
import gzip
import hashlib
import math
import json
import os
import pathlib
import re
import time
import urllib.request
import urllib.error
from html.parser import HTMLParser
from sec_statement_index import discover
from ingest_sp1500_fundamentals import TAGS, INSTANT, SHARE_UNITS, PER_SHARE_UNITS

PILOTS = {"NVDA": "0001045810", "AAPL": "0000320193", "SPGI": "0000064040", "KDP": "0001418135"}
BASE = pathlib.Path("CapitalSignal/data/fundamentals/filed_statements")
KINDS = ("income_statement", "balance_sheet", "cash_flow")
MAX_BYTES = 8 * 1024 * 1024

class ReportParser(HTMLParser):
    """Extract text, row/cell spans, header and indentation; never publish source HTML."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.depth = 0
        self.rows = None
        self.row = None
        self.cell = None
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1
        if self.skip:
            return
        if tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.rows = []
        elif self.depth == 1 and tag == "tr":
            self.row = []
        elif self.depth == 1 and tag in ("td", "th") and self.row is not None:
            def span(k):
                v = a.get(k, "1")
                return min(30, max(1, int(v))) if v.isdigit() else 1
            self.cell = {"text": "", "header": tag == "th",
                         "colspan": span("colspan"), "rowspan": span("rowspan"),
                         "indent": 0}
            style = a.get("style", "")
            m = re.search(r"(?:padding-left|text-indent|margin-left)\s*:\s*(\d+)", style)
            if m:
                self.cell["indent"] = min(80, int(m.group(1)))
            self.row.append(self.cell)
        elif self.cell is not None and tag in ("br", "div", "p"):
            self.cell["text"] += " "

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if self.depth == 1 and tag in ("td", "th"):
            self.cell = None
        elif self.depth == 1 and tag == "tr":
            if self.row and any(c["text"].strip() for c in self.row):
                for c in self.row:
                    c["text"] = " ".join(c["text"].split())
                self.rows.append(self.row)
            self.row = None
            self.cell = None
        elif tag == "table" and self.depth:
            self.depth -= 1
            if self.depth == 0:
                if self.rows:
                    self.tables.append(self.rows)
                self.rows = None

    def handle_data(self, data):
        if not self.skip and self.cell is not None:
            self.cell["text"] += data

def parse_report(html):
    parser = ReportParser()
    parser.feed(html)
    parser.close()
    candidates = [t for t in parser.tables if len(t) >= 3 and
                  sum(len(r) >= 2 for r in t) >= 2]
    if not candidates:
        raise ValueError("No usable financial statement table")
    return max(candidates, key=lambda t: sum(len(r) for r in t))

def latest_filings(submission):
    recent = submission["filings"]["recent"]
    required = ("form", "accessionNumber", "reportDate", "filingDate")
    if len({len(recent[k]) for k in required}) != 1:
        raise ValueError("SEC submissions arrays misaligned")
    result = {}
    for form, accn, end, filed in zip(*(recent[k] for k in required)):
        if form not in ("10-K", "10-Q") or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accn):
            continue
        dt.date.fromisoformat(end)
        dt.date.fromisoformat(filed)
        if end > filed or filed > dt.date.today().isoformat():
            continue
        key = "annual" if form == "10-K" else "quarterly"
        candidate = dict(form=form, accession=accn, period_end=end, filed=filed)
        if key not in result or (end, filed) > (result[key]["period_end"], result[key]["filed"]):
            result[key] = candidate
    return result

class SecClient:
    def __init__(self):
        self.agent = os.environ.get("SEC_USER_AGENT")
        if not self.agent:
            raise RuntimeError("SEC_USER_AGENT required")
        self.last = 0

    def get(self, url):
        for attempt in range(2):
            time.sleep(max(0, 1.5 - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": self.agent,
                    "Accept-Encoding": "identity"})
                with urllib.request.urlopen(req, timeout=12) as response:
                    data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError("SEC response exceeds size limit")
                return data
            except urllib.error.HTTPError as exc:
                if exc.code in (403, 429):
                    raise PermissionError("SEC access throttled: HTTP " + str(exc.code)) from exc
                if exc.code < 500 or attempt:
                    raise
            except (TimeoutError, urllib.error.URLError):
                if attempt:
                    raise
            time.sleep(3)

def cached_quarters(cik):
    """Reuse local ingested SEC facts; don't issue redundant SEC requests."""
    path = BASE.parent / "companyfacts" / (cik + ".json.gz")
    raw = path.read_bytes()
    obj = json.loads(gzip.decompress(raw))
    if obj.get("cik") != cik:
        raise ValueError("Quarterly cache identity mismatch")
    history = {}
    # Share the acquisition catalog's instant/duration and unit contract.
    # Expanded balance-sheet concepts lack a start date; EPS and weighted
    # shares use non-USD units.
    for key, values in obj["fields"].items():
        if key not in TAGS:
            continue
        unit = ("shares" if key in SHARE_UNITS else
                "USD/shares" if key in PER_SHARE_UNITS else "USD")
        by_end = {}
        for fact in values:
            val = fact.get("val")
            if (fact.get("unit") != unit or not isinstance(val, (int, float)) or
                isinstance(val, bool) or not math.isfinite(val) or
                not re.fullmatch(r"(10-K|10-Q)(/A)?", fact.get("form", ""))):
                continue
            end, filed, start = fact.get("end"), fact.get("filed"), fact.get("start")
            try:
                ed, fd = dt.date.fromisoformat(end), dt.date.fromisoformat(filed)
                if ed > fd or fd > dt.date.today():
                    continue
                if key in INSTANT:
                    if start:
                        continue
                elif not start or not 75 <= (ed - dt.date.fromisoformat(start)).days <= 105:
                    continue
            except (ValueError, TypeError):
                continue
            tags = TAGS[key]
            if fact.get("tag") not in tags:
                continue
            rank = (filed, -tags.index(fact["tag"]))
            previous = by_end.get(end)
            if previous is None or rank > (previous["filed"], -tags.index(previous["tag"])):
                by_end[end] = fact
        history[key] = [by_end[end] for end in sorted(by_end)[-16:]]
    return {"source_url": obj["source_url"], "retrieved_at": obj["retrieved_at"],
            "source_sha256": hashlib.sha256(raw).hexdigest(), "history": history}

def collect(client, ticker, cik, prior=None):
    prior = prior or {}
    result = {"schema_version": 1, "ticker": ticker, "cik": cik,
              "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
              "periods": dict(prior.get("periods", {})), "errors": []}
    if prior.get("quarterly_history"):
        result["quarterly_history"] = prior["quarterly_history"]
    sub = json.loads(client.get("https://data.sec.gov/submissions/CIK" + cik + ".json"))
    if int(sub["cik"]) != int(cik):
        raise ValueError("SEC issuer identity mismatch")
    result["requested_periods"] = latest_filings(sub)
    for period, filing in result["requested_periods"].items():
        old = result["periods"].get(period, {})
        if old.get("accession") == filing["accession"] and all(k in old.get("statements", {}) for k in KINDS):
            continue
        base = "https://www.sec.gov/Archives/edgar/data/" + str(int(cik)) + "/" + filing["accession"].replace("-", "") + "/"
        try:
            reports = discover(client.get(base + "FilingSummary.xml"))
        except PermissionError:
            raise
        except (OSError, ValueError, SyntaxError) as exc:
            result["errors"].append({"period": period, "error": str(exc)})
            continue
        statements = dict(old.get("statements", {})) if old.get("accession") == filing["accession"] else {}
        for kind in KINDS:
            if kind not in reports:
                result["errors"].append({"period": period, "kind": kind, "error": "Report not discovered"})
                continue
            report = reports[kind]
            url = base + report["file"]
            try:
                body = client.get(url).decode("utf-8", errors="replace")
                statements[kind] = {"title": report["title"], "source_url": url,
                    "role": report["role"], "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "rows": parse_report(body)}
            except PermissionError:
                raise
            except (OSError, ValueError) as exc:
                result["errors"].append({"period": period, "kind": kind, "error": str(exc)})
        if statements:
            # A partial newer filing must not displace a complete retained
            # three-statement view. Keep the requested accession and errors
            # visible; the next bounded collection retries the missing filing.
            if (old.get("accession") != filing["accession"]
                    and all(k in old.get("statements", {}) for k in KINDS)
                    and not all(k in statements for k in KINDS)):
                result["errors"].append({"period": period,
                    "accession": filing["accession"],
                    "retained_accession": old["accession"],
                    "error": "Incomplete replacement; retained complete prior filing"})
                continue
            result["periods"][period] = dict(filing, statements=statements)
    return result

def main():
    BASE.mkdir(parents=True, exist_ok=True)
    client = SecClient()
    for ticker, cik in PILOTS.items():
        path = BASE / (cik + ".json")
        prior = json.loads(path.read_text()) if path.exists() else {}
        try:
            obj = collect(client, ticker, cik, prior)
        except PermissionError as exc:
            print(ticker, str(exc), "stopping SEC requests")
            return 2
        except (OSError, ValueError, KeyError) as exc:
            print(ticker, "collection failed:", str(exc))
            obj = dict(prior, schema_version=1, ticker=ticker, cik=cik,
                       retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat(),
                       periods=prior.get("periods", {}), errors=[{"error": str(exc)}])
        try:
            obj["quarterly_history"] = cached_quarters(cik)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            obj["errors"].append({"error": "Quarterly cache: " + str(exc)})
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        temp.replace(path)
        print(ticker, {p: list(v["statements"]) for p, v in obj["periods"].items()}, obj["errors"])
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

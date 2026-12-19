"""Discover N-PX candidates from SEC quarterly master indexes (not cycle-confirmed).
No network activity on import. Run with an identified SEC user agent.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import time
import random
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = "https://www.sec.gov/Archives/"
FORMS = {"N-PX", "N-PX/A"}

def parse_index(text):
    header = "CIK|Company Name|Form Type|Date Filed|Filename"
    lines = text.splitlines()
    if header not in lines:
        raise ValueError("SEC master index header missing")
    for line in lines[lines.index(header)+1:]:
        if not line.strip() or set(line.strip()) == {"-"}:
            continue
        fields = line.split("|")
        if len(fields) != 5:
            raise ValueError("Malformed SEC index row")
        cik, name, form, filed, path = fields
        if form not in FORMS:
            continue
        if not re.fullmatch(r"edgar/data/\d+/\d{10}-\d{2}-\d{6}\.txt", path):
            raise ValueError("Unexpected SEC filing path")
        dt.date.fromisoformat(filed)
        yield dict(cik=cik, name=name, form=form, filed=filed,
                   accession=Path(path).stem, source=BASE+path,
                   cycle_status="unverified")

def filing_quarters(today):
    return [q for q in (3, 1, 2, 4)
            if today.year >= 2026 and (today.year > 2026 or q <= (today.month-1)//3+1)]

def fetch_index(url, user_agent):
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers={"User-Agent": user_agent}), timeout=60) as response:
                return response.read(100_000_001)
        except (HTTPError, URLError, TimeoutError) as exc:
            if isinstance(exc, HTTPError) and exc.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 3:
                raise
            retry_after = exc.headers.get("Retry-After", "") if isinstance(exc, HTTPError) else ""
            delay = max(2**attempt + random.random(), int(retry_after) if retry_after.isdigit() else 0)
            if delay > 120:
                raise
            time.sleep(delay)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--user-agent", default=os.environ.get("SEC_USER_AGENT"))
    args = p.parse_args()
    if not args.user_agent or "@" not in args.user_agent:
        p.error("Provide an identified SEC user agent with contact email")
    today = dt.date.today()
    rows = {}
    indexes = []
    for quarter in filing_quarters(today):
        url = BASE+f"edgar/full-index/2026/QTR{quarter}/master.idx"
        payload = fetch_index(url, args.user_agent)
        if len(payload)>100_000_000:
            raise ValueError("Index exceeds size limit")
        for row in parse_index(payload.decode("latin-1")):
            filed = dt.date.fromisoformat(row["filed"])
            if filed.year != 2026 or filed > today:
                continue
            row["filing_quarter"] = (filed.month-1)//3+1
            previous = rows.get(row["accession"])
            if previous is not None and previous != row:
                raise ValueError("Conflicting accession metadata: "+row["accession"])
            rows[row["accession"]] = row
        indexes.append(url)
        time.sleep(1)
    counts = {f"Q{q}": sum(r["filing_quarter"] == q for r in rows.values())
              if q in filing_quarters(today) else None for q in range(1,5)}
    result = dict(filing_year=2026, filing_quarter_counts=counts, reporting_cycle="2026-06-30", candidate_count=len(rows),
                  confirmed_cycle_count=None, indexes=indexes,
                  candidates=sorted(rows.values(), key=lambda r:r["accession"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(args.output.suffix+".tmp")
    tmp.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    tmp.replace(args.output)

if __name__ == "__main__":
    main()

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
    for quarter in range(1, min(4, (today.month-1)//3+1)+1):
        if today.year < 2026:
            break
        url = BASE+f"edgar/full-index/2026/QTR{quarter}/master.idx"
        with urlopen(Request(url, headers={"User-Agent":args.user_agent}), timeout=60) as response:
            payload = response.read(100_000_001)
        if len(payload)>100_000_000:
            raise ValueError("Index exceeds size limit")
        for row in parse_index(payload.decode("latin-1")):
            rows[row["accession"]] = row
        indexes.append(url)
        time.sleep(1)
    result = dict(reporting_cycle="2026-06-30", candidate_count=len(rows),
                  confirmed_cycle_count=None, indexes=indexes,
                  candidates=sorted(rows.values(), key=lambda r:r["accession"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(args.output.suffix+".tmp")
    tmp.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    tmp.replace(args.output)

if __name__ == "__main__":
    main()

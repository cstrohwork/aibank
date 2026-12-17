"""Generate and verify bounded two-period ownership comparison pages."""
from collections import Counter
from decimal import Decimal
import hashlib
import json

from read_ownership_shadow import read_position_changes


def encode(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    return value.isoformat()


def payload_bytes(payload):
    return (json.dumps(payload, default=encode, sort_keys=True, ensure_ascii=False) + "\n").encode()


def change_files(db, ticker, cusip, lane, period, prior, page_size, audit):
    metadata = {
        "ticker": ticker, "cusip": cusip, "lane": lane, "report_date": period.isoformat(),
        "prior_report_date": prior.isoformat(), "candidate_sha256": audit["database_sha256"],
        "source_commit": audit["source_commit"], "page_size": page_size,
    }
    manifest = {}
    coverage = Counter()
    cursor = None
    number = 0
    while True:
        _, rows, after = read_position_changes(db, lane, period, prior, cusip=cusip,
                                             after_reporter=cursor, limit=page_size)
        if not rows:
            break
        if after is not None and cursor is not None and after <= cursor:
            raise ValueError("position comparison cursor did not advance")
        number += 1
        payload = payload_bytes({**metadata, "page": number, "next_reporter": after, "positions": rows})
        filename = f"{number:04}.json"
        manifest[filename] = {"sha256": hashlib.sha256(payload).hexdigest(), "rows": len(rows)}
        coverage.update(row["comparison_status"] for row in rows)
        yield filename, payload
        if after is None:
            break
        cursor = after
    yield "index.json", payload_bytes({
        **metadata, "pages": manifest, "coverage": dict(coverage),
        "note": ("Reported share positions, with one eligible effective line per reporter "
                 "required in each period for a change. Missing lines remain unavailable. "
                 "Shares are not adjusted for corporate actions."),
    })


def verify_change_pages(directory, files):
    expected = set()
    for name, contents in files:
        path = directory / name
        if not path.is_file() or path.read_bytes() != contents:
            raise ValueError(f"position comparison file differs from audited candidate: {name}")
        expected.add(name)
    if {path.name for path in directory.iterdir()} != expected:
        raise ValueError("unexpected files in position comparison pages")
    return len(expected) - 1

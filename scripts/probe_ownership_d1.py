"""Compare public D1 ownership reads with an independently pinned release audit."""

import argparse
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen


HOST = "capitalsignal-ownership-pilot.cstrohwork.workers.dev"
SECURITIES = {
    "AAPL": "cusip:037833100", "KDP": "cusip:49271V100",
    "NVDA": "cusip:67066G104", "SPGI": "cusip:78409V104",
}
FIELDS = ("reporter_id", "reporter_name", "shares", "value_usd", "accession",
          "source_row", "filing_date", "source_url")
ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
REPORTER_SEARCH_LIMIT = 25


def get_json(route, fields):
    url = f"https://{HOST}/ownership/v1/{route}?{urlencode(fields)}"
    request = Request(url, headers={"User-Agent": "CapitalSignal-Ownership-Verification/1.0"})
    with urlopen(request, timeout=15) as response:
        if response.url != url or response.headers["Cache-Control"] != "no-store":
            raise ValueError(f"{route} returned a redirect or cacheable response")
        return json.load(response)


def signature(security, fields):
    reporter, name, shares, value, accession, ordinal, filed, source = fields
    if not isinstance(shares, str) or not isinstance(value, str):
        raise ValueError("reported values must be exact decimal strings")
    if type(ordinal) is not int or ordinal < 1 or not source.startswith("https://www.sec.gov/Archives/edgar/data/"):
        raise ValueError("position is missing SEC provenance")
    shares, value = Decimal(shares), Decimal(value)
    if not shares.is_finite() or not value.is_finite():
        raise ValueError("invalid reported values")
    return (accession, ordinal, security, reporter, name, shares, value, filed, source)


def probe_selection(fetch, release, period, selector, value, lane, expected, *, page_size, issuer_only):
    fields = {selector: value, "lane": lane}
    if not issuer_only:
        fields.update(release_id=release, limit=page_size)
    ordered = sorted(expected)
    if len({row[:2] for row in ordered}) != len(ordered):
        raise ValueError(f"{lane} {value}: audit has duplicate source keys")
    step = max(1, len(ordered)) if issuer_only else page_size
    for start in range(0, max(1, len(ordered)), step):
        wanted = ordered[start:start + step]
        data = fetch("positions", fields)
        if (data["release_id"], data["period"], data["lane"], data[selector]) != (release, period, lane, value):
            raise ValueError(f"{lane} {value}: selection or release differs")
        rows = data["positions"]
        if not isinstance(rows, list) or len(rows) != len(wanted):
            raise ValueError(f"{lane} {value}: unexpected result size")
        actual = [
            signature(SECURITIES[value] if selector == "ticker" else row["security_id"],
                      [row[key] for key in FIELDS])
            for row in rows
        ]
        if actual != wanted:
            raise ValueError(f"{lane} {value}: source-linked positions differ")
        if not issuer_only:
            cursor = None
            if start + step < len(ordered):
                accession, ordinal = wanted[-1][:2]
                cursor = f"{release}/{lane}/{value}/{accession}:{ordinal}"
            if data["next_cursor"] != cursor:
                raise ValueError(f"{lane} {value}: invalid continuation")
            fields["cursor"] = cursor
    return len(ordered)


def probe_reporter_search(fetch, release, period, lane, names):
    """Check a name substring and a canonical ID against the audited lane."""
    reporter = min(names)
    # Use a filing-name prefix within the Worker request limit. ASCII casing
    # follows SQLite rather than Python's Unicode case folding.
    name = min(names[reporter]).strip()
    if len(name) > 2:
        name = name[:min(len(name) - 1, 24)].rstrip()
    queries = [reporter]
    if len(name) >= 2 and not re.search(r"[\x00-\x1f\x7f]", name):
        queries.append(name.translate(ASCII_LOWER))

    for query in queries:
        needle = query.translate(ASCII_LOWER)
        matches = []
        for reporter_id, aliases in names.items():
            matching_names = [alias for alias in aliases if needle in alias.translate(ASCII_LOWER)]
            if needle == reporter_id.translate(ASCII_LOWER):
                matching_names = aliases
            if matching_names:
                matches.append({"reporter_id": reporter_id, "reporter_name": min(matching_names)})
        matches.sort(key=lambda row: (row["reporter_name"].translate(ASCII_LOWER), row["reporter_id"]))
        expected = {"release_id": release, "period": period, "lane": lane,
                    "reporters": matches[:REPORTER_SEARCH_LIMIT],
                    "truncated": len(matches) > REPORTER_SEARCH_LIMIT}
        if fetch("reporters", {"release_id": release, "lane": lane, "q": query}) != expected:
            raise ValueError(f"{lane} reporter search differs from the audit for {query!r}")
    return len(queries)


def probe(fetch, audit, release, *, page_size=25, issuer_only=False, verify_counts=False):
    if not 1 <= page_size <= 250 or not audit["rows"]:
        raise ValueError("a nonempty audit and a page size between 1 and 250 are required")
    period = audit["period"]
    by_ticker, by_reporter = defaultdict(list), defaultdict(list)
    tickers = {security: ticker for ticker, security in SECURITIES.items()}
    for lane, security, reporter, name, report_period, *rest in audit["rows"]:
        if report_period != period or lane not in ("firm", "fund"):
            raise ValueError("audit position period or lane differs")
        expected = signature(security, [reporter, name, *rest])
        by_ticker[tickers[security], lane].append(expected)
        by_reporter[reporter, lane].append(expected)
    if verify_counts and issuer_only:
        raise ValueError("coverage counts require the paginated Worker")
    availability = {
        "release_id": release, "period": period,
        "issuers": [
            {"ticker": ticker, "security_id": sid, "firm": bool(by_ticker.get((ticker, "firm"))),
             "fund": bool(by_ticker.get((ticker, "fund")))}
            for ticker, sid in SECURITIES.items()
        ],
    }
    coverage_fields = {"release_id": release}
    if verify_counts:
        coverage_fields["include_counts"] = "1"
        for issuer in availability["issuers"]:
            counts = {}
            for lane in ("firm", "fund"):
                rows = by_ticker.get((issuer["ticker"], lane), ())
                # signature() starts with accession, source ordinal, security and reporter.
                counts[lane] = {"position_rows": len(rows),
                                "distinct_reporters": len({row[3] for row in rows}),
                                "distinct_filings": len({row[0] for row in rows})}
            issuer["counts"] = counts
    if not issuer_only and fetch("coverage", coverage_fields) != availability:
        raise ValueError("issuer and lane coverage differs from the audit")
    scopes = sorted(by_ticker) if issuer_only else (
        (ticker, lane) for ticker in SECURITIES for lane in ("firm", "fund")
    )
    issuer_counts = {
        f"{lane}:{ticker}": probe_selection(fetch, release, period, "ticker", ticker, lane,
                                             by_ticker.get((ticker, lane), ()), page_size=page_size,
                                             issuer_only=issuer_only)
        for ticker, lane in scopes
    }
    reporter_counts, reporter_search_checks = {}, {}
    if not issuer_only:
        reporter_counts = {
            f"{lane}:{reporter}": probe_selection(fetch, release, period, "reporter_id", reporter,
                                                  lane, rows, page_size=page_size, issuer_only=False)
            for (reporter, lane), rows in sorted(by_reporter.items())
        }
        for lane in ("firm", "fund"):
            names = {reporter: {row[4] for row in rows}
                     for (reporter, reporter_lane), rows in by_reporter.items() if reporter_lane == lane}
            if names:
                reporter_search_checks[lane] = probe_reporter_search(fetch, release, period, lane, names)
        if fetch("coverage", coverage_fields) != availability:
            raise ValueError("release coverage changed during the probe")
    return {"release_id": release, "period": period, "issuer_counts": issuer_counts,
            "reporter_counts": reporter_counts, "reporter_search_checks": reporter_search_checks,
            "coverage_verified": not issuer_only}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("release_id")
    parser.add_argument("--page-size", type=int, default=25)
    parser.add_argument("--issuer-only", action="store_true",
                        help="check the existing unpaginated issuer contract only")
    parser.add_argument("--coverage-counts", action="store_true", help="also reconcile issuer/lane counts")
    args = parser.parse_args()
    try:
        audit = args.audit.read_bytes()
        if hashlib.sha256(audit).hexdigest() != args.audit_sha256:
            raise ValueError("reviewed audit checksum differs")
        if not re.fullmatch(r"[a-z0-9-]{1,128}", args.release_id) or (
            args.release_id.startswith("canonical-") and args.release_id != "canonical-" + args.audit_sha256
        ):
            raise ValueError("release ID does not match the reviewed audit")
        result = probe(get_json, json.loads(audit), args.release_id,
                       page_size=args.page_size, issuer_only=args.issuer_only, verify_counts=args.coverage_counts)
    except (HTTPException, OSError, AttributeError, KeyError, TypeError, ValueError, InvalidOperation) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

"""Verify the generation and pagination contract on a co-located reader."""

import argparse
from datetime import date
from http.client import HTTPConnection, HTTPException
import json
import re
from urllib.parse import urlencode


PILOT_CUSIPS = ("037833100", "49271V100", "67066G104", "78409V104")


def get_json(connection, route, fields):
    path = "/ownership/v1/" + route
    connection.request("GET", path + ("?" + urlencode(fields) if fields else ""))
    with connection.getresponse() as response:
        if response.status != 200:
            raise ValueError(f"{route} returned HTTP {response.status}")
        if response.getheader("Cache-Control") != "no-store":
            raise ValueError(f"{route} must be non-cacheable")
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise ValueError(f"{route} returned an invalid JSON envelope")
    return payload


def probe_selection(connection, pin, period, lane, cusip, limit=25):
    fields = dict(database_sha256=pin, period=period.isoformat(), lane=lane, cusip=cusip, limit=limit)
    seen = set()
    for page in range(2):
        data = get_json(connection, "positions", fields)
        if (data.get("database_sha256"), data.get("report_date"), data.get("lane")) != (
            pin, fields["period"], lane
        ):
            raise ValueError("positions do not match the requested generation, period and lane")
        rows = data["positions"]
        if not isinstance(rows, list) or not 0 < len(rows) <= limit:
            raise ValueError("pilot selection returned an invalid position count")
        for row in rows:
            key = row["accession"], row["source_row"]
            if key in seen or row["security_id"] != "cusip:" + cusip:
                raise ValueError("position duplicates or issuer mismatch")
            if not row["source_url"].startswith("https://www.sec.gov/Archives/edgar/data/"):
                raise ValueError("position is missing its SEC source")
            seen.add(key)
        last = rows[-1]
        cursor = data.get("next")
        if cursor and cursor != f"{last['accession']}:{last['source_row']}":
            raise ValueError("page cursor does not match the last position")
        if not cursor:
            if page == 0:
                raise ValueError("pilot selection did not return a second page")
            break
        fields["cursor"] = cursor
    return len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database_sha256")
    parser.add_argument("--period", type=date.fromisoformat, required=True)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{64}", args.database_sha256):
        parser.error("an exact reviewed SHA-256 is required")
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    pin = args.database_sha256
    expected = {"status": "ready", "database_sha256": pin}
    connection = HTTPConnection("127.0.0.1", args.port, timeout=15)
    try:
        if get_json(connection, "ready", {}) != expected:
            raise ValueError("reader readiness does not match the reviewed generation")
        counts = {
            f"{cusip}:{lane}": probe_selection(connection, pin, args.period, lane, cusip)
            for cusip in PILOT_CUSIPS for lane in ("firm", "fund")
        }
        if get_json(connection, "ready", {}) != expected:
            raise ValueError("reader generation changed during the probe")
    except (HTTPException, OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    finally:
        connection.close()
    print(json.dumps({"database_sha256": pin, "positions_by_selection": counts}, sort_keys=True))


if __name__ == "__main__":
    main()

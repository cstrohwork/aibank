#!/usr/bin/env python3
"""Expose pinned ownership reads over loopback for product rehearsals."""
import argparse
import csv
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import StringIO
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs

try:
    from duckdb import Error as DuckDBError
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    DuckDBError = None
else:
    from ownership_store import candidate_digest, open_store
    from read_ownership_shadow import read_page


READINESS_PATH = "/ownership/v1/ready"
POSITION_PATH = "/ownership/v1/positions"
EXPORT_PATH = "/ownership/v1/positions.csv"
QUERY_FIELDS = {"lane", "period", "cusip", "reporter", "limit", "cursor", "database_sha256"}


def encode(value):
    return format(value, "f") if isinstance(value, Decimal) else value.isoformat()


def csv_cell(name, value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        if name not in ("quantity", "value_usd") or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
            return "'" + value
    return value


def make_server(active, approved_digests, port=0, *, memory_mb=None, threads=None, sqlite_domain=None,
                legacy_disclosure_digests=()):
    for name, value in (("memory_mb", memory_mb), ("threads", threads)):
        if value is not None and (type(value) is not int or value < 1):
            raise ValueError(f"{name} must be a positive integer")
    if not approved_digests or not all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in approved_digests):
        raise ValueError("at least one approved database SHA-256 is required")
    legacy_disclosure_digests = frozenset(legacy_disclosure_digests)
    if legacy_disclosure_digests and (sqlite_domain is None or not legacy_disclosure_digests.issubset(approved_digests)):
        raise ValueError("legacy disclosure digests must be separately named approved SQLite checkpoints")
    if sqlite_domain is None:
        if DuckDBError is None:
            raise ValueError("DuckDB is required for the legacy ownership reader")
        DatabaseError = DuckDBError
        sqlite_reader = None
    else:
        from read_ownership_sqlite import (
            POSITION_COLUMNS, CursorCheckpointChanged, SQLiteOwnership, decode_cursor, query_scope, read_sqlite_page,
        )

        if sqlite_domain not in ("firm", "fund") or memory_mb is not None or threads is not None:
            raise ValueError("SQLite requires a single ownership domain and no DuckDB settings")
        DatabaseError = sqlite3.Error
        sqlite_reader = SQLiteOwnership(active, sqlite_domain, frozenset(approved_digests))

    class OwnershipHandler(BaseHTTPRequestHandler):
        # Bound the time a gateway can leave an I/O operation idle.
        timeout = 5.0

        def send_json(self, status, payload):
            body = json.dumps(payload, default=encode, sort_keys=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def send_positions_csv(self, rows, digest, after):
            output = StringIO(newline="")
            writer = csv.DictWriter(output, POSITION_COLUMNS, lineterminator="\r\n")
            writer.writeheader()
            for row in rows:
                writer.writerow({name: csv_cell(name, value) for name, value in row.items()})
            body = output.getvalue().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Ownership-Database-SHA256", digest)
            if after:
                self.send_header("X-Ownership-Next-Cursor", after)
            self.end_headers()
            self.wfile.write(body)

        def serve_sqlite(self, path, fields):
            if path == READINESS_PATH:
                digest, (_, generation, snapshot_period), position_rows = sqlite_reader.readiness()
                self.send_json(200, {"status": "ready", "lane": sqlite_domain, "report_date": snapshot_period,
                                     "database_sha256": digest, "generation": generation,
                                     "position_rows": position_rows})
                return
            if fields["lane"] != sqlite_domain:
                raise ValueError("request must match the configured ownership domain")
            period = date.fromisoformat(fields["period"]).isoformat()
            limit = int(fields.get("limit", "50"))
            if not 1 <= limit <= 250:
                raise ValueError("page size must be 1 to 250")
            scope = query_scope(sqlite_domain, fields.get("cusip"), fields.get("reporter"))
            pin = fields.get("database_sha256")
            if pin is not None and not re.fullmatch(r"[0-9a-f]{64}", pin):
                raise ValueError("invalid database pin")
            cursor = fields.get("cursor")
            after = None
            if cursor is not None:
                if pin is None:
                    raise ValueError("a database pin is required to continue pagination")
                try:
                    after = decode_cursor(cursor, scope, period, sqlite_domain, pin)
                except CursorCheckpointChanged:
                    self.send_json(409, {"error": "ownership checkpoint changed; restart pagination"})
                    return
            with sqlite_reader.open() as (db, digest, (_, generation, snapshot_period)):
                if pin is not None and pin != digest:
                    status, payload = 409, {"error": "ownership checkpoint changed; restart pagination"}
                elif period != snapshot_period:
                    status, payload = 404, {"error": "ownership portfolio date unavailable"}
                else:
                    rows, next_cursor = read_sqlite_page(
                        db, sqlite_domain, scope, period, limit, digest, after,
                        legacy_disclosure_approved=digest in legacy_disclosure_digests,
                    )
                    status, payload = 200, {"lane": sqlite_domain, "report_date": period, "database_sha256": digest,
                                            "generation": generation, "positions": rows, "next": next_cursor}
            if path == EXPORT_PATH and status == 200:
                self.send_positions_csv(rows, digest, next_cursor)
            else:
                self.send_json(status, payload)

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_json(403, {"error": "loopback origin required"})
                return
            path, _, query = self.path.partition("?")
            ready = path == READINESS_PATH
            if not ready and path != POSITION_PATH and not (sqlite_reader is not None and path == EXPORT_PATH):
                self.send_json(404, {"error": "unknown ownership route"})
                return
            try:
                params = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=len(QUERY_FIELDS))
                if params.keys() - QUERY_FIELDS or any(len(values) != 1 for values in params.values()):
                    raise ValueError("unknown or repeated ownership query field")
                fields = {name: values[0] for name, values in params.items()}
                if ready and fields:
                    raise ValueError("readiness requests do not accept query fields")
                if sqlite_reader is not None:
                    self.serve_sqlite(path, fields)
                    return
                if not ready:
                    period = date.fromisoformat(fields["period"])
                    lane = fields["lane"]
                pin = fields.get("database_sha256")
                cursor = None
                if "cursor" in fields:
                    if not pin:
                        raise ValueError("a database pin is required to continue pagination")
                    accession, row = fields["cursor"].split(":", 1)
                    cursor = accession, int(row)
                with open_store(active.resolve(strict=True), read_only=True) as db:
                    if memory_mb is not None:
                        db.execute("SET memory_limit = ?", [f"{memory_mb}MB"])
                    if threads is not None:
                        db.execute("SET threads = ?", [threads])
                    try:
                        digest = candidate_digest(db)
                    except ValueError:
                        self.send_json(503, {"error": "ownership checkpoint unavailable"})
                        return
                    if digest not in approved_digests:
                        self.send_json(503, {"error": "unapproved ownership checkpoint"})
                        return
                    if pin is not None and pin != digest:
                        self.send_json(409, {"error": "ownership checkpoint changed; restart pagination"})
                        return
                    if ready:
                        for table in ("filings", "effective_firm_holdings", "effective_fund_holdings"):
                            db.execute(f"SELECT accession FROM {table} LIMIT 1").fetchone()
                        self.send_json(200, {"status": "ready", "database_sha256": digest})
                        return
                    _, rows, after = read_page(
                        db, lane, period, cusip=fields.get("cusip"), reporter=fields.get("reporter"),
                        limit=int(fields.get("limit", "50")), after=cursor,
                    )
                next_cursor = f"{after[0]}:{after[1]}" if after else None
                self.send_json(200, {"lane": lane, "report_date": period, "database_sha256": digest,
                                     "positions": rows, "next": next_cursor})
            except (KeyError, ValueError):
                self.send_json(400, {"error": "invalid ownership query"})
            except (OSError, DatabaseError):
                self.send_json(503, {"error": "ownership checkpoint unavailable"})

    return HTTPServer(("127.0.0.1", port), OwnershipHandler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("active", type=Path)
    parser.add_argument("--approved-sha256", action="append", required=True)
    parser.add_argument("--legacy-disclosure-sha256", action="append", default=[],
                        help="separately reviewed legacy disclosure checkpoint SHA-256")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--memory-mb", type=int, help="DuckDB memory limit in MB")
    parser.add_argument("--threads", type=int, help="DuckDB query thread limit")
    parser.add_argument("--sqlite-domain", choices=("firm", "fund"),
                        help="read a single finalized firm or fund SQLite checkpoint")
    args = parser.parse_args()
    try:
        with make_server(
            args.active, frozenset(args.approved_sha256), args.port,
            memory_mb=args.memory_mb, threads=args.threads, sqlite_domain=args.sqlite_domain,
            legacy_disclosure_digests=args.legacy_disclosure_sha256,
        ) as server:
            print(f"http://127.0.0.1:{server.server_port}/ownership/v1/positions", flush=True)
            server.serve_forever()
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

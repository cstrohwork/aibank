from base64 import urlsafe_b64encode
from contextlib import closing
import csv
from hashlib import sha256
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from read_ownership_sqlite import SQLiteOwnership
from serve_ownership_shadow import make_server
from switch_ownership_checkpoint import switch_checkpoint


class SQLiteOwnershipHTTPTests(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name)

    def checkpoint(self, name, domain, reporters, *, issuer="Reported Issuer"):
        path = self.directory / (name + ".sqlite")
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE generation(domain TEXT, tag TEXT, period TEXT, source_sha256 TEXT);
                CREATE TABLE positions(
                    security_id TEXT, issuer_name TEXT, reporter_id TEXT, reporter_name TEXT,
                    shares TEXT, value_usd TEXT, accession TEXT, source_row INTEGER,
                    filing_date TEXT, source_url TEXT, report_period TEXT
                );
                CREATE UNIQUE INDEX source_key ON positions(accession,source_row);
                CREATE INDEX by_security ON positions(security_id,reporter_id,accession,source_row);
                CREATE INDEX by_reporter ON positions(reporter_id,security_id,accession,source_row);
            """)
            db.execute("INSERT INTO generation VALUES(?,?,?,?)", (domain, name, "2026-09-30", "0" * 64))
            for index, reporter in enumerate(reporters, 1):
                accession = f"{index:010d}-26-000001"
                db.executemany("INSERT INTO positions VALUES(?,?,?,?,?,?,?,?,?,?,?)", [
                    ("cusip:037833100", issuer, reporter, "Reporter", "15", "-8",
                     accession, 1, "2026-11-01", "https://www.sec.gov/filing", "2026-09-30"),
                    ("cusip:49271V100", "Keurig Dr Pepper", reporter, "Reporter", "420", "580",
                     accession, 2, "2026-11-01", "https://www.sec.gov/filing", "2026-09-30"),
                ])
        return path, sha256(path.read_bytes()).hexdigest()

    def http(self, active, domain, *approved, legacy_disclosures=()):
        server = make_server(active, set(approved), sqlite_domain=domain,
                             legacy_disclosure_digests=legacy_disclosures)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def stop():
            server.shutdown()
            thread.join()
            server.server_close()

        self.addCleanup(stop)

        def get(route="/ownership/v1/positions", **params):
            path = route + ("?" + urlencode(params) if params else "")
            with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=3)) as client:
                client.request("GET", path)
                res = client.getresponse()
                raw = res.read()
                return res.status, (json.loads(raw) if res.getheader("Content-Type") == "application/json" else raw), dict(res.getheaders())
        return get

    def test_firm_index_pagination_export_and_atomic_rollback(self):
        reporters = ["cik:0000000123", "cik:0000000077"]
        prior, digest = self.checkpoint("old", "firm", reporters, issuer="=label")
        successor, next_digest = self.checkpoint("next", "firm", reporters)
        active = self.directory / "active-firm"
        active.symlink_to(prior.name)
        get = self.http(active, "firm", digest, next_digest)
        opts = dict(lane="firm", period="2026-09-30", cusip="037833100", limit=1)

        ready_status, ready, _ = get("/ownership/v1/ready")
        self.assertEqual(ready_status, 200)
        self.assertEqual(ready["generation"], "old")
        self.assertEqual(ready["position_rows"], 4)
        status, page, _ = get(**opts)
        self.assertEqual(status, 200)
        self.assertEqual(page["positions"][0]["reporter_id"], reporters[1])
        self.assertEqual(page["database_sha256"], digest)
        cont = dict(cursor=page["next"], database_sha256=digest)
        self.assertIsNotNone(page["next"])
        self.assertEqual(get(**opts, cursor=page["next"])[0], 400)
        legacy = urlsafe_b64encode(json.dumps([
            "security_id", "cusip:037833100", "2026-09-30", reporters[1],
            page["positions"][0]["accession"], page["positions"][0]["source_row"],
        ]).encode()).decode().rstrip("=")
        self.assertEqual(get(**opts, cursor=legacy, database_sha256=digest)[0], 409)
        self.assertEqual(get(**(opts | {"cusip": "49271V100"}), **cont)[0], 400)
        second = get(**opts, **cont)[1]
        self.assertEqual(second["positions"][0]["reporter_id"], reporters[0])
        self.assertIsNone(second["next"])

        status, raw, headers = get("/ownership/v1/positions.csv", **opts)
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Ownership-Next-Cursor"], page["next"])
        self.assertEqual(headers["X-Ownership-Database-SHA256"], digest)
        data = list(csv.DictReader(StringIO(raw.decode())))
        self.assertEqual(data[0]["reported_issuer"], "'=label")
        self.assertEqual(data[0]["value_usd"], "-8")
        for field in ("native_currency", "position_first_public_filed_on",
                      "position_latest_public_update_on", "sec_accepted_at"):
            self.assertIsNone(page["positions"][0][field])
            self.assertEqual(data[0][field], "")

        _, by_reporter, _ = get(lane="firm", period="2026-09-30", reporter=reporters[1], limit=1)
        self.assertEqual(by_reporter["positions"], page["positions"])
        _, reporter_next, _ = get(lane="firm", period="2026-09-30", reporter=reporters[1], limit=1,
                                   cursor=by_reporter["next"], database_sha256=digest)
        self.assertEqual(reporter_next["positions"][0]["security_id"], "cusip:49271V100")
        self.assertEqual(get(**(opts | {"period": "2026-06-30"}))[0], 404)
        self.assertEqual(get(**(opts | {"lane": "fund"}))[0], 400)

        switch_checkpoint(active, successor, digest, next_digest, sqlite_domain="firm")
        self.assertEqual(get(**opts, **cont)[0], 409)
        self.assertEqual(get(**opts)[1]["database_sha256"], next_digest)
        switch_checkpoint(active, prior, next_digest, digest, sqlite_domain="firm")
        self.assertEqual(get(**opts, **cont)[1], second)

    def test_fund_scope_and_wrong_or_modified_checkpoint_fail_closed(self):
        fund, digest = self.checkpoint("fund", "fund", ["series:S000000001"])
        other, other_digest = self.checkpoint("firm", "firm", ["cik:0000000123"])
        mislabeled, mixed = self.checkpoint("mislabeled", "fund", ["cik:0000000123"])
        active = self.directory / "active-fund"
        active.symlink_to(fund.name)
        get = self.http(active, "fund", digest, other_digest, mixed)
        opts = dict(lane="fund", period="2026-09-30", cusip="49271V100")
        self.assertEqual(get(**opts)[1]["positions"][0]["reporter_id"], "series:S000000001")
        self.assertEqual(get(lane="fund", period="2026-09-30", reporter="cik:0000000123")[0], 400)
        self.assertEqual(get(**(opts | {"limit": 251}))[0], 400)

        with closing(sqlite3.connect(fund)) as db, db:
            db.execute("UPDATE positions SET shares='421'")
        self.assertEqual(get(**opts)[0], 503)
        active.unlink()
        active.symlink_to(other.name)
        self.assertEqual(get(**opts)[0], 503)
        active.unlink()
        active.symlink_to(mislabeled.name)
        self.assertEqual(get(**opts)[0], 503)

    def test_fund_readiness_counts_physical_rows_and_rejects_empty_checkpoint(self):
        previous, previous_pin = self.checkpoint("fund-previous", "fund", ["series:S000000001"])
        expanded, expanded_pin = self.checkpoint(
            "fund-expanded", "fund", ["series:S000000001", "series:S000000002"],
        )
        empty, empty_pin = self.checkpoint("fund-empty", "fund", [])
        active = self.directory / "active-fund-readiness"
        active.symlink_to(previous.name)
        get = self.http(active, "fund", previous_pin, expanded_pin, empty_pin)

        def assert_ready(position_rows, pin):
            status, receipt, _ = get("/ownership/v1/ready")
            self.assertEqual(status, 200)
            self.assertEqual(receipt["lane"], "fund")
            self.assertEqual(receipt["database_sha256"], pin)
            self.assertEqual(receipt["position_rows"], position_rows)

        assert_ready(2, previous_pin)
        switch_checkpoint(active, expanded, previous_pin, expanded_pin, sqlite_domain="fund")
        assert_ready(4, expanded_pin)
        switch_checkpoint(active, previous, expanded_pin, previous_pin, sqlite_domain="fund")
        assert_ready(2, previous_pin)

        active.unlink()
        active.symlink_to(empty.name)
        self.assertEqual(get("/ownership/v1/ready")[0], 503)

    def test_readiness_count_reuses_the_verified_digest_across_connections(self):
        path, pin = self.checkpoint("fund-count-cache", "fund", ["series:S000000001"])
        active = self.directory / "active-count-cache"
        active.symlink_to(path.name)
        reader = SQLiteOwnership(active, "fund", {pin})
        statements = []
        connect = sqlite3.connect

        def trace_connect(*args, **kwargs):
            db = connect(*args, **kwargs)
            db.set_trace_callback(statements.append)
            return db

        with patch("read_ownership_sqlite.sqlite3.connect", side_effect=trace_connect):
            for _ in range(2):
                digest, _, count = reader.readiness()
                self.assertEqual(digest, pin)
                self.assertEqual(count, 2)
        counts = [statement for statement in statements if "count(*)" in statement]
        self.assertEqual(counts, ["SELECT count(*) FROM positions INDEXED BY source_key"])

    def test_cursor_cannot_be_rebound_to_a_replacement_pin_or_restored_pin(self):
        for lane, reporters in (
            ("firm", ["cik:0000000123", "cik:0000000077"]),
            ("fund", ["series:S000000123", "series:S000000077"]),
        ):
            with self.subTest(lane=lane):
                prior, old_pin = self.checkpoint(lane + "-before", lane, reporters)
                first_reporter = "cik:0000000001" if lane == "firm" else "series:S000000001"
                successor, new_pin = self.checkpoint(lane + "-after", lane, [*reporters, first_reporter])
                active = self.directory / ("active-" + lane)
                active.symlink_to(prior.name)
                get = self.http(active, lane, old_pin, new_pin)
                opts = dict(lane=lane, period="2026-09-30", cusip="49271V100", limit=1)
                _, old_page, _ = get(**opts)

                switch_checkpoint(active, successor, old_pin, new_pin, sqlite_domain=lane)
                _, new_page, _ = get(**opts)
                self.assertEqual(new_page["positions"][0]["reporter_id"], first_reporter)
                for route in ("/ownership/v1/positions", "/ownership/v1/positions.csv"):
                    self.assertEqual(get(route, **opts, cursor=old_page["next"], database_sha256=old_pin)[0], 409)
                    self.assertEqual(get(route, **opts, cursor=old_page["next"], database_sha256=new_pin)[0], 409)
                    self.assertEqual(get(route, **opts, cursor=new_page["next"], database_sha256=new_pin)[0], 200)

                switch_checkpoint(active, prior, new_pin, old_pin, sqlite_domain=lane)
                for route in ("/ownership/v1/positions", "/ownership/v1/positions.csv"):
                    self.assertEqual(get(route, **opts, cursor=new_page["next"], database_sha256=new_pin)[0], 409)
                    self.assertEqual(get(route, **opts, cursor=new_page["next"], database_sha256=old_pin)[0], 409)
                    self.assertEqual(get(route, **opts, cursor=old_page["next"], database_sha256=old_pin)[0], 200)

    def test_disclosure_uses_source_ordinal_in_both_query_directions(self):
        reporter = "cik:0000000123"
        path, _ = self.checkpoint("disclosure", "firm", [reporter])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE position_disclosure(
                accession TEXT, source_row INTEGER, first_public_filed_on TEXT,
                latest_public_update_on TEXT, sec_accepted_at TEXT,
                PRIMARY KEY(accession, source_row)
            ) WITHOUT ROWID""")
            db.execute("INSERT INTO position_disclosure VALUES(?,?,?,?,?)", (
                "0000000001-26-000001", 1, "2026-10-28", "2026-11-01",
                "2026-11-01T12:34:56-05:00",
            ))
        pin = sha256(path.read_bytes()).hexdigest()
        active = self.directory / "active-disclosure"
        active.symlink_to(path.name)
        args = dict(lane="firm", period="2026-09-30", limit=1)
        default_get = self.http(active, "firm", pin)
        status, default_page, _ = default_get(**args, reporter=reporter)
        self.assertEqual(status, 200)
        for field in ("position_first_public_filed_on", "position_latest_public_update_on", "sec_accepted_at"):
            self.assertIsNone(default_page["positions"][0][field])
        _, raw, _ = default_get("/ownership/v1/positions.csv", **args, cusip="037833100")
        denied, = list(csv.DictReader(StringIO(raw.decode())))
        self.assertEqual([denied[field] for field in (
            "position_first_public_filed_on", "position_latest_public_update_on", "sec_accepted_at",
        )], ["", "", ""])
        with self.assertRaisesRegex(ValueError, "separately named approved SQLite checkpoints"):
            make_server(active, {pin}, sqlite_domain="firm", legacy_disclosure_digests={"0" * 64})
        get = self.http(active, "firm", pin, legacy_disclosures={pin})
        status, page, _ = get(**args, reporter=reporter)
        self.assertEqual(status, 200)
        position, = page["positions"]
        self.assertEqual(position["report_date"], "2026-09-30")
        self.assertEqual(position["filing_date"], "2026-11-01")
        self.assertEqual(position["position_first_public_filed_on"], "2026-10-28")
        self.assertEqual(position["position_latest_public_update_on"], "2026-11-01")
        self.assertIsNone(position["sec_accepted_at"])
        self.assertEqual(get(**args, cusip="037833100")[1]["positions"], [position])
        _, raw, _ = get("/ownership/v1/positions.csv", **args, cusip="037833100")
        exported, = list(csv.DictReader(StringIO(raw.decode())))
        self.assertEqual(exported["position_first_public_filed_on"], "2026-10-28")
        self.assertEqual(exported["position_latest_public_update_on"], "2026-11-01")
        self.assertEqual(exported["sec_accepted_at"], "")
        _, next_page, _ = get(**args, reporter=reporter, cursor=page["next"], database_sha256=pin)
        sibling, = next_page["positions"]
        self.assertEqual(sibling["source_row"], 2)
        for field in ("position_first_public_filed_on", "position_latest_public_update_on", "sec_accepted_at"):
            self.assertIsNone(sibling[field])

    def test_checkpoint_with_nonunique_disclosure_cannot_duplicate_positions(self):
        path, _ = self.checkpoint("unkeyed", "fund", ["series:S000000001"])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE position_disclosure(
                accession TEXT, source_row INTEGER, first_public_filed_on TEXT,
                latest_public_update_on TEXT, sec_accepted_at TEXT
            )""")
            db.executemany("INSERT INTO position_disclosure VALUES(?,?,?,?,?)",
                           [("0000000001-26-000001", 1, "2026-11-01", None, None)] * 2)
        pin = sha256(path.read_bytes()).hexdigest()
        active = self.directory / "active-unkeyed"
        active.symlink_to(path.name)
        get = self.http(active, "fund", pin)
        for route in ("/ownership/v1/positions", "/ownership/v1/positions.csv"):
            self.assertEqual(get(route, lane="fund", period="2026-09-30", cusip="037833100")[0], 503)

    def test_native_currency_is_scoped_to_the_exact_fund_position(self):
        reporter = "series:S000000001"
        path, _ = self.checkpoint("currency", "fund", [reporter])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE position_disclosure(
                accession TEXT, source_row INTEGER, first_public_filed_on TEXT,
                latest_public_update_on TEXT, sec_accepted_at TEXT,
                native_currency TEXT, PRIMARY KEY(accession, source_row)
            ) WITHOUT ROWID""")
            db.execute("INSERT INTO position_disclosure (accession,source_row,native_currency) VALUES(?,?,?)",
                       ("0000000001-26-000001", 1, "CAD"))
        pin = sha256(path.read_bytes()).hexdigest()
        active = self.directory / "active-currency"
        active.symlink_to(path.name)
        get = self.http(active, "fund", pin)
        scope = dict(lane="fund", period="2026-09-30", database_sha256=pin)
        status, portfolio, _ = get(**scope, reporter=reporter)
        self.assertEqual(status, 200)
        first, second = portfolio["positions"]
        self.assertEqual((first["source_row"], first["native_currency"], first["value_usd"]), (1, "CAD", "-8"))
        self.assertEqual((second["source_row"], second["native_currency"], second["value_usd"]), (2, None, "580"))
        self.assertEqual(get(**scope, cusip="037833100")[1]["positions"], [first])
        status, raw, _ = get("/ownership/v1/positions.csv", **scope, reporter=reporter)
        self.assertEqual(status, 200)
        self.assertEqual([r["native_currency"] for r in csv.DictReader(StringIO(raw.decode()))], ["CAD", ""])

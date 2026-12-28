from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import hashlib
import json
import sqlite3
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from build_reported_ownership_view import ISSUERS
    from compare_ownership_d1_audits import compare_audits
    from materialize_ownership_d1 import D1_MAX_SQL_STATEMENT_BYTES, materialize, select_positions, stage_chunks, stage_files
    from ownership_store import export_snapshot, load_filing, open_store
    from query_ownership_position_history import position_history
    from verify_ownership_d1_export import verify_export
    from verify_ownership_d1_readback import verify_audit_coverage
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership snapshot") from error


STAGING_SCHEMA = """
    CREATE TABLE ownership_releases (
        release_id TEXT PRIMARY KEY, source_database_sha256 TEXT, audit_sha256 TEXT, report_period TEXT,
        published_at TEXT, status TEXT
    );
    CREATE TABLE ownership_positions (
        release_id TEXT, lane TEXT, security_id TEXT, reporter_id TEXT, reporter_name TEXT,
        report_period TEXT, shares TEXT, value_usd TEXT, accession TEXT, source_row INTEGER,
        filing_date TEXT, source_url TEXT,
        PRIMARY KEY (release_id, lane, accession, source_row)
    );
    INSERT INTO ownership_releases VALUES ('retained','prior','prior','2026-09-30','2026-12-19','active');
"""


class MaterializeOwnershipTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.snapshot = self.root / "snapshot"
        self.period = date(2026, 9, 30)
        self.release_date = date(2026, 12, 19)
        with open_store(":memory:") as db:
            base = {
                "manager_cik": "1", "manager_name": "O'Reilly", "report_date": str(self.period),
                "source": "https://www.sec.gov/Archives/edgar/data/1/sample.txt",
            }
            for n, form, amendment, amount in (
                (1, "13F-HR", None, "10.00"),
                (2, "13F-HR/A", "RESTATEMENT", "20.25"),
                (3, "13F-HR/A", "NEW HOLDINGS", "30.75"),
            ):
                holding = {"cusip": "49271V100", "class": "COM", "shares": 10,
                           "share_type": "SH", "value_usd": amount}
                holdings = [holding]
                if n == 3:
                    holdings.extend([{**holding, "put_call": "CALL"}, {**holding, "shares": None}])
                load_filing(db, {
                    **base, "accession": f"0000000001-26-{n:06}", "form": form,
                    "amendment_type": amendment, "filing_date": f"2026-11-{n:02}",
                    "accepted_at": {1: "2026-11-02T02:00:00Z", 2: "2026-11-03T14:00:00Z"}.get(n),
                    "holdings": holdings,
                }, str(n) * 64)
            load_filing(db, {
                "accession": "0000000002-26-000001", "form": "NPORT-P",
                "registrant_cik": "2", "registrant_name": "Registrant",
                "series_id": "S000000123", "fund_name": "Fund",
                "report_date": str(self.period), "filing_date": "2026-11-02",
                "accepted_at": "2026-11-02T02:00:00Z",
                "source": "https://www.sec.gov/Archives/edgar/data/2/sample.txt",
                "holdings": [{"cusip": "49271V100", "balance": "1.25", "balance_units": "NS",
                              "asset_category": "EC", "reported_value_usd": "8.123456789012345678"}],
            }, "4" * 64)
            for cik, n, form, amendment, name in (
                (3, 1, "13F-HR", None, "Ambiguous manager"),
                (3, 2, "13F-HR/A", None, "Ambiguous manager"),
                (4, 1, "13F-HR/A", "NEW HOLDINGS", "Missing baseline manager"),
                (5, 1, "13F-HR", None, None),
            ):
                load_filing(db, {
                    **base, "manager_cik": str(cik), "manager_name": name,
                    "accession": f"{cik:010}-26-{n:06}", "form": form,
                    "amendment_type": amendment, "filing_date": f"2026-11-{n:02}",
                    "holdings": [holding],
                }, str(cik) * 64)
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("""
                INSERT INTO issuer_observations VALUES
                    ('cusip:49271V100','cik:0001418135','2026-09-30','fixture','observed_mapping_only')
            """)
            export_snapshot(db, self.snapshot)
        self.pin = hashlib.sha256((self.snapshot / "manifest.json").read_bytes()).hexdigest()

    def build(self, name, *, max_rows=10, pin=None, tickers=("KDP",), max_chunk_bytes=None):
        return materialize(
            self.snapshot, pin or self.pin, self.root / name, period=self.period,
            release_date=self.release_date, tickers=tickers, max_rows=max_rows,
            max_chunk_bytes=max_chunk_bytes,
        )

    def test_same_source_fund_lots_are_held_in_history_and_audit_without_deduplication(self):
        first = "0000000002-26-000001"
        amendment = "0000000002-26-000002"
        other = "0000000003-26-000001"
        kdp, nvda = "cusip:49271V100", "cusip:67066G104"
        snapshot = self.root / "fund-lots"
        with open_store(":memory:") as db:
            common = {"report_date": str(self.period), "registrant_name": "Registrant", "fund_name": "Fund"}
            holding = {"cusip": "49271V100", "balance": "11", "balance_units": "NS", "asset_category": "EC",
                       "currency_code": "USD", "reported_value_usd": "20"}
            for accession, registrant, series, form, day, positions in (
                (first, "2", "S000000123", "NPORT-P", "2026-11-02", [holding]),
                (amendment, "2", "S000000123", "NPORT-P/A", "2026-11-03", [
                    holding, dict(holding, currency_code="CAD", balance="14", reported_value_usd="29"),
                    dict(holding, cusip="67066G104"),
                ]),
                (other, "3", "S000000124", "NPORT-P", "2026-11-03", [holding]),
            ):
                load_filing(db, {**common, "accession": accession, "registrant_cik": registrant,
                                "series_id": series, "form": form, "filing_date": day,
                                "accepted_at": day + "T16:00:00Z",
                                "source": f"https://www.sec.gov/Archives/edgar/data/{registrant}/{accession}.txt",
                                "holdings": positions}, hashlib.sha256(accession.encode()).hexdigest())
            for ticker in ("KDP", "NVDA"):
                _, cusip, cik = ISSUERS[ticker]
                db.execute("INSERT INTO entities VALUES (?)", ["cik:" + cik])
                db.execute("INSERT INTO issuer_observations VALUES (?, ?, ?, 'fixture', 'observed_mapping_only')",
                           ["cusip:" + cusip, "cik:" + cik, self.period])
            self.assertEqual(db.execute("""
                SELECT source_row,denomination_currency FROM fund_holdings WHERE accession=? ORDER BY source_row
            """, [amendment]).fetchall(), [(1, "USD"), (2, "CAD"), (3, "USD")])
            for filter_date in ({}, {"known_through": date(2026, 11, 3)}, {"filed_through": date(2026, 11, 3)}):
                admitted, counts = select_positions(db, "fund", self.period, [kdp, nvda], 10, **filter_date)
                self.assertIn((kdp, "multiple_same_source_instrument_lines", 2), counts)
                self.assertEqual({(r[0], r[6], r[7]) for r in admitted}, {(kdp, other, 1), (nvda, amendment, 3)})
            replay = position_history(db, "fund", "series:S000000123", kdp, self.period,
                                      known_through=date(2026, 11, 3))
            self.assertEqual(replay["history"][0]["positions"][0]["accession"], first)
            self.assertEqual(replay["latest"]["positions"], [])
            self.assertIsNone(replay["latest"]["last_position_update_filing_date"])
            self.assertEqual(replay["latest"]["lineage_limits"], ["multiple_same_source_instrument_lines"])
            export_snapshot(db, snapshot)

        cutoff = date(2026, 11, 3)
        pin = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
        output = self.root / "lots-audit"
        receipt = materialize(snapshot, pin, output, period=self.period, release_date=cutoff,
                              known_through=cutoff, tickers=("KDP", "NVDA"), max_rows=10)
        audit = json.loads((output / "audit.json").read_bytes())
        self.assertEqual(verify_audit_coverage(audit)["fund:KDP"], 1)
        self.assertEqual(audit["scope_reconciliation"]["fund:KDP"]["multiple_same_source_instrument_lines"], 2)
        self.assertEqual(verify_export(output, receipt["audit_sha256"])["rows"], 2)

    def test_repeated_firm_lines_hold_only_the_affected_filing_and_security(self):
        original, restated, other = ("0000000001-26-000001", "0000000001-26-000002", "0000000002-26-000001")
        kdp, nvda = "cusip:49271V100", "cusip:67066G104"
        earlier, later = date(2026, 11, 2), date(2026, 11, 3)
        common = {"cusip": "49271V100", "class": "COM", "share_type": "SH", "shares": "10", "value_usd": "500"}
        with open_store(":memory:") as db:
            for accession, cik, form, filed, positions in (
                (original, "1", "13F-HR", earlier, [common]),
                (restated, "1", "13F-HR/A", later, [
                    common, dict(common, shares="8", value_usd="400", investment_discretion="DFND"),
                    dict(common, cusip="67066G104"), dict(common, cusip="67066G104", put_call="CALL"),
                ]),
                (other, "2", "13F-HR", later, [common]),
            ):
                load_filing(db, {
                    "accession": accession, "manager_cik": cik, "manager_name": "Scope fixture " + cik,
                    "form": form, "amendment_type": "RESTATEMENT", "report_date": str(self.period),
                    "filing_date": str(filed), "accepted_at": f"{filed}T18:00:00Z",
                    "source": f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession}.txt",
                    "holdings": positions,
                }, hashlib.sha256(accession.encode()).hexdigest())
            early, _ = select_positions(db, "firm", self.period, [kdp], 10, known_through=earlier)
            self.assertEqual([r[6] for r in early], [original])
            for cutoff in ({}, {"known_through": later}, {"filed_through": later}):
                rows, counts = select_positions(db, "firm", self.period, [kdp, nvda], 10, **cutoff)
                self.assertEqual({(row[0], row[6], row[7]) for row in rows}, {(kdp, other, 1), (nvda, restated, 3)})
                self.assertIn((kdp, "multiple_same_source_instrument_lines", 2), counts)
                self.assertIn((nvda, "ineligible_instrument", 1), counts)
            self.assertEqual(db.execute("""
                SELECT source_row, quantity, value_usd FROM firm_holdings
                WHERE accession = ? AND security_id = ? ORDER BY source_row
            """, [restated, kdp]).fetchall(), [(1, Decimal(10), Decimal(500)), (2, Decimal(8), Decimal(400))])
            result = position_history(db, "firm", "cik:0000000001", kdp, self.period, known_through=later)
            self.assertEqual(result["history"][0]["initial_public_filing_accession"], original)
            self.assertEqual(result["latest"]["positions"], [])
            self.assertEqual(result["latest"]["lineage_limits"], ["multiple_same_source_instrument_lines"])
            self.assertIsNone(result["latest"]["initial_public_filing_date"])
            self.assertIsNone(result["latest"]["last_position_update_filing_date"])

    def test_backdated_export_requires_recomputing_amendments_at_a_cutoff(self):
        self.release_date = date(2026, 11, 2)
        with self.assertRaisesRegex(ValueError, "snapshot has filings after the release date"):
            self.build("backdated")
        self.assertFalse((self.root / "backdated").exists())

        historical = materialize(self.snapshot, self.pin, self.root / "historical", period=self.period,
                                 release_date=self.release_date, tickers=("KDP",), max_rows=10,
                                 filed_through=self.release_date)
        self.assertEqual(historical["coverage"], {"firm:KDP": 1, "fund:KDP": 1})
        audit = json.loads((self.root / "historical" / "audit.json").read_bytes())
        self.assertEqual(audit["filed_through"], "2026-11-02")
        self.assertEqual({row[7] for row in audit["rows"]}, {"0000000001-26-000002", "0000000002-26-000001"})

        self.release_date = date(2026, 11, 3)
        self.assertEqual(self.build("current")["rows"], 3)

    def test_knowledge_export_gates_revisions_and_proves_acceptance(self):
        def build(name, day):
            target = self.root / name
            result = materialize(self.snapshot, self.pin, target, period=self.period,
                                 release_date=self.release_date, tickers=("KDP",),
                                 max_rows=10, known_through=date(2026, 11, day))
            self.assertEqual(result, materialize(
                self.snapshot, self.pin, target, period=self.period,
                release_date=self.release_date, tickers=("KDP",), max_rows=10,
                known_through=date(2026, 11, day),
            ))
            self.assertEqual(verify_export(target, result["audit_sha256"])["rows"], result["rows"])
            return json.loads((target / "audit.json").read_bytes())

        first, restatement, fund = "0000000001-26-000001", "0000000001-26-000002", "0000000002-26-000001"
        nov1 = build("knowledge-first", 1)
        nov2 = build("knowledge-prior", 2)
        nov3 = build("knowledge-latest", 3)
        self.assertEqual(nov1["coverage"], {"firm:KDP": 1, "fund:KDP": 0})
        self.assertEqual({row[7] for row in nov2["rows"]}, {first, fund})
        self.assertEqual({row[7] for row in nov3["rows"]}, {restatement, fund})
        self.assertEqual(nov2["missing_acceptance_source_rows"], {"firm:KDP": 4, "fund:KDP": 0})
        self.assertEqual(nov3["missing_acceptance_source_rows"], {"firm:KDP": 7, "fund:KDP": 0})
        self.assertNotIn("filed_through", nov2)
        self.assertEqual(nov2["known_through"], "2026-11-02")
        instant = int(datetime(2026, 11, 2, 2, tzinfo=timezone.utc).timestamp() * 1_000_000)
        self.assertEqual(nov2["accepted_at_epoch_us"], {first: instant, fund: instant})
        self.assertEqual(next(row[9] for row in nov3["rows"] if row[7] == restatement), "2026-11-02")
        with self.assertRaisesRegex(ValueError, "accepted after"):
            verify_audit_coverage({**nov3, "known_through": "2026-11-02"})
        with self.assertRaisesRegex(ValueError, "evidence differs"):
            verify_audit_coverage({**nov2, "accepted_at_epoch_us": {first: instant}})
        with self.assertRaisesRegex(ValueError, "requires a knowledge cutoff"):
            verify_audit_coverage({k: v for k, v in nov2.items() if k != "known_through"})
        with self.assertRaisesRegex(ValueError, "mixes"):
            verify_audit_coverage({**nov2, "filed_through": "2026-11-02"})

    def test_snapshot_finalize_failure_allows_retry_at_the_same_path(self):
        target = self.root / "retryable-snapshot"
        with open_store(":memory:") as db:
            with patch.object(Path, "write_text", side_effect=OSError("manifest write failed")):
                with self.assertRaisesRegex(OSError, "manifest write failed"):
                    export_snapshot(db, target)
            self.assertFalse(target.exists())
            self.assertEqual(list(self.root.iterdir()), [self.snapshot])
            export_snapshot(db, target)
            snapshot = (target / "manifest.json").read_bytes()
            with self.assertRaises(FileExistsError):
                export_snapshot(db, target)
            self.assertEqual((target / "manifest.json").read_bytes(), snapshot)
        tables = json.loads(snapshot)["tables"]
        self.assertTrue(tables)
        for table, meta in tables.items():
            parquet = target / (table + ".parquet")
            self.assertEqual(hashlib.sha256(parquet.read_bytes()).hexdigest(), meta["sha256"])

    def test_effective_rows_exact_provenance_and_retry_safety(self):
        first = self.build("first")
        second = self.build("second", max_rows=3)
        self.assertEqual(first, second)
        audit = json.loads((self.root / "first" / "audit.json").read_bytes())
        self.assertEqual(first["coverage"], {"firm:KDP": 2, "fund:KDP": 1})
        self.assertEqual(first["coverage_detail"], {
            "firm:KDP": {"position_rows": 2, "distinct_reporters": 1, "distinct_filings": 2},
            "fund:KDP": {"position_rows": 1, "distinct_reporters": 1, "distinct_filings": 1},
        })
        self.assertEqual(audit["coverage_detail"], first["coverage_detail"])
        self.assertEqual(audit["filings"], {
            "0000000001-26-000002": "2" * 64, "0000000001-26-000003": "3" * 64,
            "0000000002-26-000001": "4" * 64,
        })
        sql = (self.root / "first" / "stage.sql").read_text()
        self.assertEqual(sql, (self.root / "second" / "stage.sql").read_text())
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(STAGING_SCHEMA)
        # A partial upload is repaired by retrying the whole staged write set.
        db.executescript("\n".join(sql.splitlines()[:2]))
        db.executescript(sql)
        db.executescript(sql)
        self.assertEqual(
            db.execute("SELECT release_id FROM ownership_releases WHERE status='active'").fetchall(),
            [("retained",)],
        )
        rows = db.execute("""
            SELECT lane, reporter_id, reporter_name, value_usd, source_row FROM ownership_positions
            ORDER BY lane, accession
        """).fetchall()
        self.assertEqual(rows, [
            ("firm", "cik:0000000001", "O'Reilly", "20.250000000000", 1),
            ("firm", "cik:0000000001", "O'Reilly", "30.750000000000", 1),
            ("fund", "series:S000000123", "Fund", "8.123456789012345678", 1),
        ])
        # An import retry cannot repair or mutate a generation that is active.
        db.execute("UPDATE ownership_releases SET status='retired' WHERE release_id='retained'")
        db.execute("UPDATE ownership_releases SET status='active' WHERE release_id=?", [first["release_id"]])
        db.execute("DELETE FROM ownership_positions WHERE lane='fund'")
        db.executescript(sql)
        self.assertEqual(db.execute("SELECT count(*) FROM ownership_positions").fetchone(), (2,))

    def test_archived_firm_incrementally_materializes_all_reviewed_issuers(self):
        normalized = Path(__file__).resolve().parents[1] / "CapitalSignal/data/history/normalized/13f"
        accession = "0000093751-26-000747"
        raw = gzip.decompress((normalized / f"{accession}.json.gz").read_bytes())
        digest = hashlib.sha256(raw).hexdigest()
        self.assertEqual(digest, "cd37baacc46dafe449815e3d4a77bb213beee2b43cdf49005af320c27c8e7b4c")
        doc = json.loads(raw, parse_float=Decimal)
        snapshot = self.root / "archived-snapshot"
        with open_store(":memory:") as db:
            totals = (digest, 4310, Decimal("3435560457924"))
            self.assertTrue(load_filing(db, doc, digest, source_totals=totals))
            self.assertFalse(load_filing(db, doc, digest, source_totals=totals))
            for _, cusip, cik in ISSUERS.values():
                db.execute("INSERT INTO entities VALUES (?)", ["cik:" + cik])
                db.execute("INSERT INTO issuer_observations VALUES (?, ?, ?, 'fixture', 'observed_mapping_only')",
                           ["cusip:" + cusip, "cik:" + cik, self.period])
            export_snapshot(db, snapshot)
        output = self.root / "archived-stage"
        receipt = materialize(
            snapshot, hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest(),
            output, period=self.period, release_date=self.release_date,
            tickers=ISSUERS, max_rows=4, max_chunk_bytes=4096,
        )
        self.assertEqual(verify_export(output, receipt["audit_sha256"], 4096)["rows"], 4)
        audit = json.loads((output / "audit.json").read_bytes())
        self.assertEqual(audit["filings"], {accession: digest})
        self.assertEqual(
            {r[1]: (r[2], r[8], Decimal(r[5]), Decimal(r[6])) for r in audit["rows"]},
            {
                "cusip:037833100": ("cik:0000093751", 289, Decimal(622507478), Decimal(207307440324)),
                "cusip:49271V100": ("cik:0000093751", 2148, Decimal(64903446), Decimal(1983977190)),
                "cusip:67066G104": ("cik:0000093751", 2765, Decimal(1025075347), Decimal(234355573846)),
                "cusip:78409V104": ("cik:0000093751", 3310, Decimal(14479644), Decimal(5711785169)),
            },
        )
        self.assertTrue(all(row[10] == doc["source"] for row in audit["rows"]))

    def test_archived_restatement_replaces_source_rows_without_doubling_positions(self):
        archive = Path(__file__).resolve().parents[1] / "CapitalSignal/data/history/normalized/13f"
        original = "0001172661-26-005270"
        amended = "0001172661-26-005497"
        filings = (
            (original, "4ce0a5fad94a741dc169f3eccf5450d89b8ab1d2cc736bf0c8db66349534c3de", 29358966012),
            (amended, "f0c100c63158e5b6a1373e7f5d53668585aa3007382f18b307f2f5cd3d6ffd7e", 29354578386),
        )
        audits = []
        with open_store(":memory:") as db:
            for _, cusip, cik in ISSUERS.values():
                db.execute("INSERT INTO entities VALUES (?)", ["cik:" + cik])
                db.execute("INSERT INTO securities VALUES (?)", ["cusip:" + cusip])
                db.execute("INSERT INTO issuer_observations VALUES (?, ?, ?, 'fixture', 'observed_mapping_only')",
                           ["cusip:" + cusip, "cik:" + cik, self.period])
            for accession, pin, usd in filings:
                raw = gzip.decompress((archive / f"{accession}.json.gz").read_bytes())
                self.assertEqual(hashlib.sha256(raw).hexdigest(), pin)
                doc = json.loads(raw, parse_float=Decimal)
                totals = (pin, 1891, Decimal(usd))
                self.assertTrue(load_filing(db, doc, pin, source_totals=totals))
                self.assertFalse(load_filing(db, doc, pin, source_totals=totals))
                snapshot = self.root / (accession + "-snapshot")
                output = self.root / accession
                export_snapshot(db, snapshot)
                manifest_pin = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
                receipt = materialize(snapshot, manifest_pin, output, period=self.period,
                                      release_date=self.release_date, tickers=ISSUERS, max_rows=4)
                self.assertEqual(verify_export(output, receipt["audit_sha256"])["rows"], 4)
                audit = json.loads((output / "audit.json").read_bytes())
                self.assertEqual(audit["filings"], {accession: pin})
                audits.append(audit)
            self.assertEqual(db.execute(
                "SELECT accession, status FROM ownership_revision_status ORDER BY accession"
            ).fetchall(), [(original, "superseded"), (amended, "effective")])
            self.assertEqual(db.execute("SELECT count(*) FROM firm_holdings").fetchone()[0], 3782)

        before, after = audits
        self.assertEqual([row[1:7] for row in before["rows"]], [row[1:7] for row in after["rows"]])
        self.assertEqual(after["scope_reconciliation"]["firm:KDP"]["superseded"], 1)
        delta = compare_audits(before, after)["by_lane"]["firm"]
        self.assertEqual((delta["added"], delta["removed"], delta["unchanged"]), (4, 4, 0))

    def test_historical_export_uses_the_nport_filing_effective_at_the_cutoff(self):
        normalized = Path(__file__).resolve().parents[1] / "CapitalSignal/data/history/normalized"
        filings = (
            ("13f", "0000093751-26-000747",
             "cd37baacc46dafe449815e3d4a77bb213beee2b43cdf49005af320c27c8e7b4c", 4310, "3435560457924"),
            ("funds", "0000910472-26-017170",
             "795e98d0988ed7921babe363e3148c33155eb47361d8a3e11185963dc7962542", 95, "316779487.59"),
            ("funds", "0000910472-26-017171",
             "94989ea91055c99efeebb0ecae1fe73ae371430f00ac2556fd010456191bfe09", 221, "213574104.2"),
            ("funds", "0000910472-26-018925",
             "914f69c13b7c29ad38c0d570cb516ccb125533a6a80b23dc8f9c272b2b14171b", 95, "316779487.59"),
            ("funds", "0000910472-26-018926",
             "eec00e1c5dffe024d7c54c8e6768dd653b8b6dd801e943a0c717bc8fc496ceea", 221, "213574104.2"),
        )
        snapshot = self.root / "history-snapshot"
        with open_store(":memory:") as db:
            for lane, accession, pin, count, usd in reversed(filings):
                raw = gzip.decompress((normalized / lane / f"{accession}.json.gz").read_bytes())
                self.assertEqual(hashlib.sha256(raw).hexdigest(), pin)
                doc = json.loads(raw, parse_float=Decimal)
                totals = (pin, count, Decimal(usd))
                self.assertTrue(load_filing(db, doc, pin, source_totals=totals))
                self.assertFalse(load_filing(db, doc, pin, source_totals=totals))
            for _, cusip, cik in ISSUERS.values():
                db.execute("INSERT INTO entities VALUES (?)", ["cik:" + cik])
                db.execute("INSERT INTO issuer_observations VALUES (?, ?, ?, 'fixture', 'observed_mapping_only')",
                           ["cusip:" + cusip, "cik:" + cik, self.period])
            export_snapshot(db, snapshot)

        pin = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
        expected_fund_positions = {
            ("cusip:67066G104", "series:S000102349", 45): (Decimal("211771"), Decimal("48364260.98")),
            ("cusip:037833100", "series:S000102349", 84): (Decimal("76931"), Decimal("25619561.62")),
            ("cusip:037833100", "series:S000102350", 87): (Decimal("21660"), Decimal("7213213.2")),
        }

        for cutoff, effective, superseded in (
            (date(2026, 11, 29), {"0000910472-26-017170", "0000910472-26-017171"}, 0),
            (date(2026, 11, 30), {"0000910472-26-018925", "0000910472-26-018926"}, 3),
        ):
            with self.subTest(cutoff=cutoff):
                output = self.root / cutoff.isoformat()
                result = materialize(snapshot, pin, output, period=self.period, release_date=self.release_date,
                                     tickers=ISSUERS, max_rows=7, filed_through=cutoff)
                self.assertEqual(verify_export(output, result["audit_sha256"])["rows"], 7)
                audit = json.loads((output / "audit.json").read_bytes())
                self.assertEqual(audit["filed_through"], cutoff.isoformat())
                fund = [row for row in audit["rows"] if row[0] == "fund"]
                self.assertEqual({row[7] for row in fund}, effective)
                self.assertEqual({(row[1], row[2], row[8]): (Decimal(row[5]), Decimal(row[6])) for row in fund},
                                 expected_fund_positions)
                self.assertEqual(sum(scope["superseded"] for scope in audit["scope_reconciliation"].values()),
                                 superseded)
                self.assertEqual(audit["coverage"]["firm:KDP"], 1)
                self.assertEqual(audit["coverage"]["fund:KDP"], 0)
                if superseded:
                    with self.assertRaisesRegex(ValueError, "filed after the cutoff"):
                        verify_audit_coverage(dict(audit, filed_through="2026-11-29"))

    def test_archived_state_street_fund_preserves_its_kdp_filing_row(self):
        accession = "0001410368-26-123615"
        archive = Path(__file__).resolve().parents[1] / "CapitalSignal/data/history/normalized/funds"
        payload = gzip.decompress((archive / f"{accession}.json.gz").read_bytes())
        digest = hashlib.sha256(payload).hexdigest()
        self.assertEqual(digest, "1e37846bdc71ed0a45228ecdd459865d87ce144e018cd164ddfdf89af0aab7e1")
        doc = json.loads(payload, parse_float=Decimal)
        snapshot = self.root / "state-street-snapshot"
        with open_store(":memory:") as db:
            totals = (digest, 4715, Decimal("1050705220.52"))
            self.assertTrue(load_filing(db, doc, digest, source_totals=totals))
            self.assertFalse(load_filing(db, doc, digest, source_totals=totals))
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("""
                INSERT INTO issuer_observations VALUES
                    ('cusip:49271V100','cik:0001418135','2026-09-30','fixture','observed_mapping_only')
            """)
            export_snapshot(db, snapshot)
        output = self.root / "state-street-release"
        pin = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
        result = materialize(snapshot, pin, output, period=self.period, release_date=self.release_date,
                             tickers=("KDP",), max_rows=1)
        self.assertEqual(verify_export(output, result["audit_sha256"])["rows"], 1)
        audit = json.loads((output / "audit.json").read_bytes())
        self.assertEqual(audit["filings"], {accession: digest})
        row, = audit["rows"]
        self.assertEqual((row[0], row[1], row[2], Decimal(row[5]), Decimal(row[6]), row[7], row[8]),
                         ("fund", "cusip:49271V100", "series:S000001637",
                          Decimal("6051"), Decimal("183587.34"), accession, 1576))
        self.assertEqual(row[10], doc["source"])

    def test_fund_without_selected_positions_remains_in_the_archive_only(self):
        archive = Path(__file__).resolve().parents[1] / "CapitalSignal/data/history/normalized/funds"
        scoped = "0000910472-26-017296"
        unscoped = "0000910472-26-018927"
        filings = (
            (scoped, "805426684f71d147370e5a3d5fd12957eb73ce16103f43b42266be1035f8e393", 30, "71999598.41"),
            (unscoped, "19f5317f60e818425c39c9124d6153d44f5f079da1b06474ed322f2d52f10011", 143, "271620223.89"),
        )
        snapshot = self.root / "fund-coverage-snapshot"
        with open_store(":memory:") as db:
            for accession, pin, count, total in filings:
                raw = gzip.decompress((archive / f"{accession}.json.gz").read_bytes())
                self.assertEqual(hashlib.sha256(raw).hexdigest(), pin)
                doc = json.loads(raw, parse_float=Decimal)
                totals = (pin, count, Decimal(total))
                self.assertTrue(load_filing(db, doc, pin, source_totals=totals))
                self.assertFalse(load_filing(db, doc, pin, source_totals=totals))
            for _, cusip, cik in ISSUERS.values():
                db.execute("INSERT INTO entities VALUES (?)", ["cik:" + cik])
                db.execute("INSERT OR IGNORE INTO securities VALUES (?)", ["cusip:" + cusip])
                db.execute("INSERT INTO issuer_observations VALUES (?, ?, ?, 'fixture', 'observed_mapping_only')",
                           ["cusip:" + cusip, "cik:" + cik, self.period])
            self.assertEqual(db.execute("SELECT count(*) FROM effective_fund_holdings").fetchone()[0], 173)
            export_snapshot(db, snapshot)

        output = self.root / "fund-coverage-stage"
        pin = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
        result = materialize(snapshot, pin, output, period=self.period, release_date=self.release_date,
                             tickers=ISSUERS, max_rows=2)
        self.assertEqual(verify_export(output, result["audit_sha256"])["rows"], 2)
        audit = json.loads((output / "audit.json").read_bytes())
        self.assertEqual(audit["filings"], {scoped: filings[0][1]})
        self.assertEqual([(r[1], r[2], r[8], Decimal(r[5]), Decimal(r[6])) for r in audit["rows"]],
                         [("cusip:037833100", "series:S000081357", 4, Decimal("12000"), Decimal("3996240")),
                          ("cusip:67066G104", "series:S000081357", 16, Decimal("22500"), Decimal("5138550"))])
        self.assertEqual(audit["coverage"]["fund:KDP"], 0)
        self.assertEqual(audit["coverage"]["fund:SPGI"], 0)

    def test_archived_new_holdings_withhold_repeats_and_keep_nonoverlapping_lines(self):
        archive = Path(__file__).resolve().parents[1] / "CapitalSignal/data/history/normalized/13f"
        filings = (
            ("0001389848-26-000011", "99b8e37a164014abd08b4ea7a86553b8954a40aff34c2d0c5f75830ae0283263"),
            ("0001389848-26-000019", "b92ccb184f9b9ae8e30adbac6287d8edb575daf8c6ea38be09c18141fa2d00d9"),
            ("0002013499-26-000005", "ddaf27cf496f0594be9748929462ea51dae235d3fbc1ad9c43ac637f1bfa207f"),
            ("0002013499-26-000006", "5771669f38352a0ec6c37f6bf6fb749ead12aeda462890652fbc6ca5ce747d7d"),
        )
        snapshot = self.root / "additive"
        with open_store(":memory:") as db:
            for accession, pin in filings:
                raw = gzip.decompress((archive / f"{accession}.json.gz").read_bytes())
                self.assertEqual(hashlib.sha256(raw).hexdigest(), pin)
                doc = json.loads(raw, parse_float=Decimal)
                self.assertTrue(load_filing(db, doc, pin))
                self.assertFalse(load_filing(db, doc, pin))
            for _, cusip, cik in ISSUERS.values():
                db.execute("INSERT INTO entities VALUES (?)", ["cik:" + cik])
                db.execute("INSERT OR IGNORE INTO securities VALUES (?)", ["cusip:" + cusip])
                db.execute("INSERT INTO issuer_observations VALUES (?, ?, ?, 'fixture', 'observed_mapping_only')",
                           ["cusip:" + cusip, "cik:" + cik, self.period])
            self.assertEqual(db.execute(
                "SELECT count(*) FROM ownership_revision_status WHERE status='effective'"
            ).fetchone()[0], 4)
            export_snapshot(db, snapshot)
        output = self.root / "additive-stage"
        manifest_pin = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
        receipt = materialize(snapshot, manifest_pin, output, period=self.period,
                              release_date=self.release_date, tickers=ISSUERS, max_rows=2)
        self.assertEqual(verify_export(output, receipt["audit_sha256"])["rows"], 2)
        audit = json.loads((output / "audit.json").read_bytes())
        self.assertEqual([(row[2], row[7], row[8]) for row in audit["rows"]],
                         [("cik:0001389848", "0001389848-26-000019", ordinal) for ordinal in (14, 88)])
        for scope in ("firm:AAPL", "firm:NVDA"):
            reconciliation = audit["scope_reconciliation"][scope]
            self.assertEqual((reconciliation["normalized_rows"], reconciliation["published"],
                              reconciliation["ambiguous_additive_overlap"]), (3, 1, 2))

    def test_staging_holds_both_sides_of_an_additive_identifier_change_only_after_publication(self):
        snapshot = self.root / "identifier-change"
        def position(cusip, shares, usd):
            return {"cusip": cusip, "shares": shares, "share_type": "SH",
                    "class": "COM", "value_usd": usd}

        with open_store(":memory:") as db:
            for serial, cik, filed, revision, lines in (
                (1, "0000000011", "2026-11-01", None,
                 [position("49271V100", 100, 500), position("037833100", 7, 100)]),
                (2, "0000000011", "2026-11-02", "NEW HOLDINGS",
                 [position("67066G104", 100, 500), position("037833100", 7, 100)]),
                (3, "0000000012", "2026-11-01", None, [position("49271V100", 20, 75)]),
            ):
                accession = f"{cik}-26-{serial:06d}"
                load_filing(db, {
                    "accession": accession, "form": "13F-HR/A" if revision else "13F-HR",
                    "amendment_type": revision, "manager_cik": cik, "manager_name": "Example",
                    "report_date": self.period.isoformat(), "filing_date": filed, "holdings": lines,
                    "source": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}.txt",
                }, str(serial) * 64)
            for ticker in ("AAPL", "KDP", "NVDA"):
                _, cusip, cik = ISSUERS[ticker]
                db.execute("INSERT INTO entities VALUES (?)", ["cik:" + cik])
                db.execute("INSERT INTO issuer_observations VALUES (?, ?, ?, 'fixture', 'observed_mapping_only')",
                           ["cusip:" + cusip, "cik:" + cik, self.period])
            export_snapshot(db, snapshot)

        pin = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
        prior, latest = self.root / "prior-identifier-change", self.root / "latest-identifier-change"
        for output, cutoff in ((prior, date(2026, 11, 1)), (latest, None)):
            receipt = materialize(snapshot, pin, output, period=self.period, release_date=self.release_date,
                                  tickers=("AAPL", "KDP", "NVDA"), max_rows=10, filed_through=cutoff)
            verify_export(output, receipt["audit_sha256"], measure_sqlite=True)
        before = json.loads((prior / "audit.json").read_bytes())
        after = json.loads((latest / "audit.json").read_bytes())
        self.assertEqual(before["coverage"]["firm:KDP"], 2)
        self.assertEqual([(r[1], r[2]) for r in after["rows"]], [("cusip:49271V100", "cik:0000000012")])
        for ticker in ("KDP", "NVDA"):
            self.assertEqual(after["scope_reconciliation"]["firm:" + ticker]["ambiguous_additive_identity_change"], 1)
        self.assertEqual(after["scope_reconciliation"]["firm:AAPL"]["ambiguous_additive_overlap"], 2)

    def test_reconciles_normalized_scope_and_explains_exclusions(self):
        receipt = self.build("reconciled")
        audit = json.loads((self.root / "reconciled" / "audit.json").read_bytes())
        self.assertEqual(receipt["scope_reconciliation"], audit["scope_reconciliation"])
        self.assertEqual(audit["scope_reconciliation"], {
            "firm:KDP": {
                "normalized_rows": 9, "published": 2, "superseded": 1, "missing_baseline": 1,
                "ambiguous_revision": 2, "ineligible_instrument": 1,
                "ineligible_quantity_or_value": 1, "unverified_provenance": 1,
            },
            "fund:KDP": {
                "normalized_rows": 1, "published": 1, "superseded": 0, "missing_baseline": 0,
                "ambiguous_revision": 0, "ineligible_instrument": 0,
                "ineligible_quantity_or_value": 0, "unverified_provenance": 0,
            },
        })

    def test_rejects_budget_bad_pin_and_unresolved_issuer_before_writing(self):
        for name, expected, kwargs in (
            ("budget", "budget exceeded", {"max_rows": 2}),
            ("pin", "checksum differs", {"pin": "9" * 64}),
            ("issuer", "unresolved issuer identity", {"tickers": ("AAPL",)}),
            ("byte-budget", "chunk byte budget", {"max_chunk_bytes": 1}),
            ("zero-budget", "must be positive", {"max_chunk_bytes": 0}),
        ):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, expected):
                self.build(name, **kwargs)
            self.assertFalse((self.root / name).exists())

    def test_chunked_export_resumes_and_preserves_release_identity(self):
        expected = self.build("whole")
        self.assertEqual(self.build("chunked", max_chunk_bytes=1000), expected)
        root = self.root / "chunked"
        chunks = sorted(root.glob("stage-*.sql"))
        self.assertGreater(len(chunks), 1)
        self.assertFalse((root / "stage.sql").exists())
        contents = [path.read_bytes() for path in chunks]
        self.assertTrue(all(0 < len(data) <= 1000 for data in contents))
        self.assertEqual(b"".join(contents), (self.root / "whole" / "stage.sql").read_bytes())
        expected_files = ["audit.json", *(path.name for path in chunks)]
        checksum_entries = [line.split("  ", 1) for line in (root / "stage.sha256").read_text().splitlines()]
        self.assertEqual([name for _, name in checksum_entries], expected_files)
        for checksum, name in checksum_entries:
            self.assertEqual(hashlib.sha256((root / name).read_bytes()).hexdigest(), checksum)
        self.assertEqual(checksum_entries[0][0], expected["audit_sha256"])

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(STAGING_SCHEMA)
        db.executescript(contents[0].decode())
        db.execute("UPDATE ownership_releases SET audit_sha256='bad' WHERE release_id=?",
                   (expected["release_id"],))
        for data in contents:
            db.executescript(data.decode())
        self.assertEqual(db.execute("SELECT count(*) FROM ownership_positions").fetchone()[0], 0)
        db.execute("UPDATE ownership_releases SET audit_sha256=? WHERE release_id=?",
                   (expected["audit_sha256"], expected["release_id"]))
        for data in contents + contents:
            db.executescript(data.decode())
        self.assertEqual(db.execute("SELECT count(*) FROM ownership_positions").fetchone()[0], 3)
        self.assertEqual(db.execute("SELECT release_id FROM ownership_releases WHERE status='active'").fetchone(),
                         ("retained",))

    def test_failed_local_write_leaves_no_export_and_retry_is_exact(self):
        output = self.root / "retry"
        write_bytes = Path.write_bytes

        def fail_checksum(path, content):
            self.assertFalse(output.exists())
            if path.name == "stage.sha256":
                raise OSError("simulated staging write failure")
            return write_bytes(path, content)

        with patch.object(Path, "write_bytes", fail_checksum):
            with self.assertRaisesRegex(OSError, "simulated staging write failure"):
                self.build("retry", max_chunk_bytes=1000)
        self.assertFalse(output.exists())
        self.assertEqual(list(self.root.glob(".ownership-stage-*")), [])

        receipt = self.build("retry", max_chunk_bytes=1000)
        with patch.object(Path, "write_bytes", side_effect=AssertionError("exact replay rewrote output")):
            self.assertEqual(self.build("retry", max_chunk_bytes=1000), receipt)
        verify_export(output, receipt["audit_sha256"], 1000)

        first_chunk = next(output.glob("stage-*.sql"))
        first_chunk.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "existing staging file differs"):
            self.build("retry", max_chunk_bytes=1000)
        self.assertEqual(first_chunk.read_bytes(), b"changed")
        first_chunk.unlink()
        with self.assertRaisesRegex(ValueError, "existing staging directory does not match"):
            self.build("retry", max_chunk_bytes=1000)

    def test_chunk_budget_counts_utf8_bytes_without_splitting_a_statement(self):
        statement = "SELECT 'é';"
        with self.assertRaisesRegex(ValueError, "one staging statement exceeds"):
            list(stage_chunks([statement], len(statement) + 1))
        encoded = (statement + "\n").encode("utf-8")
        self.assertEqual(list(stage_chunks([statement, statement], len(encoded))), [encoded, encoded])

    def test_stage_files_enforce_the_d1_limit_per_utf8_statement(self):
        prefix, suffix = "SELECT '", "';"
        value_bytes = D1_MAX_SQL_STATEMENT_BYTES - len(prefix) - len(suffix)
        statement = prefix + "é" * (value_bytes // 2) + "x" * (value_bytes % 2) + suffix
        encoded = (statement + "\n").encode("utf-8")
        self.assertEqual(len(encoded), D1_MAX_SQL_STATEMENT_BYTES + 1)
        for budget in (None, 2 * len(encoded)):
            with self.subTest(chunk_budget=budget):
                with patch("materialize_ownership_d1.stage_statements", return_value=[statement, statement]):
                    self.assertEqual(list(stage_files({}, "a" * 64, budget).values()), [encoded + encoded])

                oversized = prefix + "é" + statement[len(prefix):]
                with patch("materialize_ownership_d1.stage_statements", return_value=[oversized]):
                    with self.assertRaisesRegex(ValueError, "D1 SQL limit of 100000 bytes"):
                        stage_files({}, "a" * 64, budget)

    def test_export_verifier_rejects_modified_sql_even_with_updated_checksums(self):
        receipt = self.build("verify", max_chunk_bytes=1000)
        root = self.root / "verify"
        pin = receipt["audit_sha256"]
        verification = verify_export(root, pin, 1000)
        self.assertEqual(verification["release_id"], receipt["release_id"])
        self.assertEqual(verification["rows"], 3)
        self.assertLessEqual(verification["largest_file_bytes"], 1000)
        path = root / verification["files"][-1]
        original_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        changed = path.read_bytes() + b"SELECT 1;\n"
        path.write_bytes(changed)
        checksums = root / "stage.sha256"
        checksums.write_text(checksums.read_text().replace(original_hash, hashlib.sha256(changed).hexdigest()))
        with self.assertRaisesRegex(ValueError, "SQL differs"):
            verify_export(root, pin, 1000)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "file set"):
            verify_export(root, pin, 1000)

    def test_export_verifier_rejects_a_pinned_audit_with_false_coverage(self):
        self.build("wrong-coverage")
        root = self.root / "wrong-coverage"
        path = root / "audit.json"
        audit = json.loads(path.read_bytes())
        audit["coverage"] = {"firm:KDP": 1, "fund:KDP": 2}
        payload = json.dumps(audit).encode()
        path.write_bytes(payload)
        with self.assertRaisesRegex(ValueError, "coverage differs from position counts"):
            verify_export(root, hashlib.sha256(payload).hexdigest())

    def test_export_verifier_rejects_an_incomplete_list_and_checks_single_file(self):
        receipt = self.build("numbered", max_chunk_bytes=1000)
        root = self.root / "numbered"
        checksums = root / "stage.sha256"
        checksums.write_text("\n".join(checksums.read_text().splitlines()[:-1]) + "\n")
        with self.assertRaisesRegex(ValueError, "checksum list"):
            verify_export(root, receipt["audit_sha256"], 1000)
        self.assertEqual(self.build("single"), receipt)
        self.assertEqual(verify_export(self.root / "single", receipt["audit_sha256"])["files"], ["stage.sql"])
        with self.assertRaisesRegex(ValueError, "audit checksum"):
            verify_export(self.root / "single", "1" * 64)

    def test_measures_sqlite_with_legacy_retained_rows_and_idempotent_replay(self):
        receipt = self.build("candidate", max_chunk_bytes=1000)
        candidate = self.root / "candidate"
        saved = json.loads((candidate / "audit.json").read_bytes())
        legacy = self.root / "legacy.json"
        legacy.write_text(json.dumps({"period": saved["period"], "rows": saved["rows"]}))
        legacy_pin = hashlib.sha256(legacy.read_bytes()).hexdigest()
        result = verify_export(candidate, receipt["audit_sha256"], 1000,
                               retained_audits=[(legacy, legacy_pin)])
        metrics = result["local_sqlite"]
        self.assertEqual((metrics["retained_rows"], metrics["total_rows"]), (3, 6))
        self.assertGreater(metrics["page_index_growth_bytes"], 0)
        self.assertEqual(metrics["total_bytes"], metrics["retained_bytes"] + metrics["page_index_growth_bytes"]
                         + metrics["candidate_growth_bytes"])
        self.assertEqual((metrics["replay_added_rows"], metrics["replay_growth_bytes"]), (0, 0))
        self.assertGreater(metrics["retained_bytes"], 0)
        with self.assertRaisesRegex(ValueError, "distinct audited releases"):
            verify_export(candidate, receipt["audit_sha256"], 1000,
                          retained_audits=[(legacy, legacy_pin), (legacy, legacy_pin)])

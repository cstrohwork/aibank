import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    import ownership_store as store
    from audit_ownership_shadow import reconcile, stored_totals
    from compare_ownership_checkpoints import compare
    from ownership_change_pages import change_files, verify_change_pages
    from read_ownership_shadow import csv_value, read_page, read_position_changes
    from switch_ownership_checkpoint import switch_checkpoint
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class OwnershipStoreTests(unittest.TestCase):
    def setUp(self):
        self.db = store.open_store(":memory:")
        self.addCleanup(self.db.close)

    def test_checkpoint_switch_rejects_stale_writers_and_supports_rollback(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            active, prior, new = (root / name for name in ("active.duckdb", "prior.duckdb", "new.duckdb"))
            for index, path in enumerate((prior, new), start=1):
                with store.open_store(path) as db:
                    db.execute("INSERT INTO entities VALUES (?)", [f"cik:{index:010}"])
            old_sha, new_sha = (hashlib.sha256(path.read_bytes()).hexdigest() for path in (prior, new))
            with self.assertRaisesRegex(ValueError, "existing symlink"):
                switch_checkpoint(prior, new, old_sha, new_sha)
            active.symlink_to(prior.name)
            with self.assertRaisesRegex(ValueError, "replacement ownership checkpoint differs"):
                switch_checkpoint(active, new, old_sha, old_sha)
            self.assertEqual(active.resolve(), prior)
            with ThreadPoolExecutor(max_workers=2) as pool:
                attempts = [pool.submit(switch_checkpoint, active, new, old_sha, new_sha) for _ in range(2)]
            errors = [attempt.exception() for attempt in attempts if attempt.exception()]
            self.assertEqual(len(errors), 1)
            self.assertIn("active ownership checkpoint differs", str(errors[0]))
            self.assertEqual(active.resolve(), new)
            self.assertFalse(switch_checkpoint(active, new, new_sha, new_sha)["changed"])
            rollback = switch_checkpoint(active, prior, new_sha, old_sha)
            self.assertEqual(rollback["active"]["sha256"], old_sha)
            self.assertEqual(active.resolve(), prior)

    def test_checkpoint_comparison_keeps_accession_and_amendment_deltas_separate(self):
        filing = {
            "accession": "0000000001-26-000001", "form": "13F-HR", "manager_cik": "1",
            "report_date": "2026-09-30", "filing_date": "2026-10-01", "source": "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt",
            "holdings": [{"cusip": "67066G104", "shares": "2", "value_usd": 125}],
        }
        amendment = {
            **filing, "accession": "0000000001-26-000002", "form": "13F-HR/A",
            "filing_date": "2026-10-02", "amendment_type": "RESTATEMENT",
            "source": "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000002.txt",
            "holdings": [{"cusip": "67066G104", "shares": "1", "value_usd": 70}],
        }
        with TemporaryDirectory() as temporary:
            prior, new = (Path(temporary) / name for name in ("prior.duckdb", "new.duckdb"))
            for path in (prior, new):
                with store.open_store(path) as db:
                    store.load_filing(db, filing, "original")
                    if path == new:
                        store.load_filing(db, amendment, "amendment")
            report = compare(prior, new)
            self.assertEqual(report["added"]["accessions"], [amendment["accession"]])
            self.assertEqual(report["removed"]["accessions"], [])
            self.assertEqual(report["retained_changes"][filing["accession"]],
                             {"status": {"previous": "effective", "candidate": "superseded"}})
            self.assertEqual(Decimal(report["added"]["totals"]["firm"]["reported_usd"]), Decimal("70"))
            self.assertEqual(report["candidate"]["fund"]["holdings_rows"], 0)
            self.assertEqual(compare(new, prior)["removed"]["accessions"], [amendment["accession"]])
            with store.open_store(new) as db:
                db.execute("DELETE FROM firm_holdings WHERE accession = ?", [amendment["accession"]])
            with self.assertRaisesRegex(ValueError, amendment["accession"]):
                compare(prior, new)

    def test_pinned_reader_rejects_cursor_after_candidate_switch(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            previous, candidate = (root / name for name in ("previous.duckdb", "candidate.duckdb"))
            for index, path in enumerate((previous, candidate), start=1):
                with store.open_store(path) as db:
                    db.execute("INSERT INTO entities VALUES (?)", [f"cik:{index:010}"])
            digest = hashlib.sha256(previous.read_bytes()).hexdigest()
            active = root / "active.duckdb"
            active.symlink_to(previous)
            reader = Path(__file__).resolve().parents[1] / "scripts" / "read_ownership_shadow.py"
            command = [sys.executable, str(reader), str(active), "firm", "2026-09-30",
                       "--cusip", "67066G104", "--database-sha256", digest,
                       "--after", "0000000001-26-000001", "1"]
            pinned = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(pinned.stdout)["database_sha256"], digest)
            replacement = root / "next.duckdb"
            replacement.symlink_to(candidate)
            replacement.replace(active)
            rejected = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(rejected.returncode, 2)
            self.assertIn("ownership candidate changed", rejected.stderr)
            self.assertEqual(rejected.stdout, "")

    def load(self, number, filed, kind=None, *, evidence=None, **changes):
        doc = {
            "accession": f"0000000001-26-{number:06}",
            "form": "13F-HR/A" if kind else "13F-HR",
            "manager_cik": "1",
            "report_date": "2026-09-30",
            "filing_date": filed,
            "amendment_type": kind,
            "holdings": [{"cusip": "67066G104", "shares": "2", "value_usd": 125}],
        }
        doc.update(changes)
        doc.setdefault("source", f"https://www.sec.gov/Archives/edgar/data/{int(doc['manager_cik'])}/{doc['accession']}.txt")
        raw = json.dumps(doc).encode()
        return store.load_filing(self.db, doc, hashlib.sha256(raw).hexdigest(), date_evidence=evidence)

    def effective(self):
        return [row[0] for row in self.db.execute(
            "SELECT accession FROM effective_firm_holdings ORDER BY accession"
        ).fetchall()]

    def test_late_original_and_restatement(self):
        self.load(2, "2026-10-03", "NEW HOLDINGS")
        self.assertEqual(self.effective(), [])
        self.load(1, "2026-10-02")
        self.assertEqual(self.effective(), ["0000000001-26-000001", "0000000001-26-000002"])
        self.load(3, "2026-10-04", "RESTATEMENT")
        self.load(4, "2026-10-05", "NEW HOLDINGS")
        self.assertEqual(self.effective(), ["0000000001-26-000003", "0000000001-26-000004"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM firm_holdings").fetchone()[0], 4)

    def test_13f_cutoff_recomputes_amendments_before_selecting_holdings(self):
        self.load(1, "2026-10-02")
        self.load(2, "2026-10-03", "NEW HOLDINGS")
        self.load(3, "2026-10-04", "RESTATEMENT")
        options = {"cusip": "67066G104", "reporter": "cik:0000000001"}
        period = date(2026, 9, 30)
        for filed, expected in ((date(2026, 10, 1), []), (date(2026, 10, 2), [1]),
                                (date(2026, 10, 3), [1, 2]), (date(2026, 10, 4), [3])):
            _, rows, _ = read_page(self.db, "firm", period, **options, filed_through=filed)
            self.assertEqual([int(row["accession"][-6:]) for row in rows], expected)
        with self.assertRaisesRegex(ValueError, "13F only"):
            read_page(self.db, "fund", period, cusip=options["cusip"], filed_through=date(2026, 10, 3))

    def test_position_history_pages_across_periods_and_uses_effective_rows(self):
        prior, period = date(2026, 6, 30), date(2026, 9, 30)
        self.load(1, "2026-10-02")
        self.load(2, "2026-07-10", report_date=prior.isoformat())
        self.load(3, "2026-10-04", "RESTATEMENT")
        filters = dict(cusip="67066G104", reporter="cik:0000000001", from_period=prior, limit=1)
        _, first, cursor = read_page(self.db, "firm", period, **filters)
        self.assertEqual((first[0]["report_date"], first[0]["accession"]), (prior, "0000000001-26-000002"))
        self.assertEqual(cursor, [prior, "0000000001-26-000002", 1])
        _, second, last = read_page(self.db, "firm", period, **filters, after=cursor)
        self.assertEqual((second[0]["report_date"], second[0]["accession"]), (period, "0000000001-26-000003"))
        self.assertIsNone(last)
        with self.assertRaisesRegex(ValueError, "outside the reporting period range"):
            read_page(self.db, "firm", period, **filters, after=(date(2026, 3, 31), *cursor[1:]))
        with self.assertRaisesRegex(ValueError, "history requires"):
            read_page(self.db, "firm", period, cusip=filters["cusip"], from_period=prior)

    def test_position_change_uses_effective_rows_and_does_not_assume_zero(self):
        prior = date(2026, 6, 30)
        period = date(2026, 9, 30)
        shares = lambda count, value: dict(cusip="67066G104", shares=count, value_usd=value, share_type="SH")
        self.load(1, "2026-08-02", report_date=prior.isoformat(), holdings=[shares(3, 60)])
        self.load(2, "2026-10-02", holdings=[shares(7, 150)])
        self.load(3, "2026-10-03", "RESTATEMENT", holdings=[shares(5, 125), dict(shares(2, 9), put_call="Call")])
        self.load(4, "2026-10-02", manager_cik="2", holdings=[shares(2, 15)])
        self.load(5, "2026-08-02", manager_cik="3", report_date=prior.isoformat(), holdings=[shares(1, 12)])
        self.load(6, "2026-10-02", manager_cik="4", holdings=[shares(1, 12), shares(5, 50)])

        _, paired, cursor = read_position_changes(self.db, "firm", period, prior, cusip="67066G104", limit=1)
        self.assertEqual(paired[0]["share_change"], Decimal(2))
        self.assertEqual(paired[0]["reported_value_change_usd"], Decimal(65))
        self.assertEqual(paired[0]["current_accession"], "0000000001-26-000003")
        self.assertEqual(paired[0]["current_report_date"], period)
        _, unpaired, cursor = read_position_changes(self.db, "firm", period, prior, cusip="67066G104",
                                                     after_reporter=cursor)
        self.assertIsNone(cursor)
        self.assertEqual([r["comparison_status"] for r in unpaired],
                         ["prior_not_observed", "current_not_observed", "multiple_reported_lines"])
        self.assertTrue(all(r["share_change"] is None and r["reported_value_change_usd"] is None for r in unpaired))
        audit = {"source_commit": "a" * 40, "database_sha256": "b" * 64}
        args = self.db, "NVDA", "67066G104", "firm", period, prior, 2, audit
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, payload in change_files(*args):
                (root / name).write_bytes(payload)
            self.assertEqual(verify_change_pages(root, change_files(*args)), 2)
            index = json.loads((root / "index.json").read_bytes())
            self.assertEqual(index["coverage"], {"paired": 1, "prior_not_observed": 1,
                                                "current_not_observed": 1, "multiple_reported_lines": 1})
            last = json.loads((root / "0002.json").read_bytes())
            self.assertIsNone(last["next_reporter"])
            self.assertIsNone(last["positions"][0]["share_change"])
            (root / "0002.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "does not match|differs from audited"):
                verify_change_pages(root, change_files(*args))

    def test_fund_change_preserves_exact_value_when_reported_shares_are_unavailable(self):
        doc = {
            "form": "NPORT-P", "registrant_cik": "0000850027", "series_id": "S000032099",
        }
        for n, report, filed, balance, value in (
            (1, "2026-06-30", "2026-08-01", "2.25", "10.000000000000000001"),
            (2, "2026-09-30", "2026-11-01", "N/A", "10.000000000000000002"),
        ):
            store.load_filing(self.db, dict(
                doc, accession=f"0000850027-26-{n:06}", report_date=report, filing_date=filed,
                source=f"https://www.sec.gov/Archives/edgar/data/850027/0000850027-26-{n:06}.txt", holdings=[
                    dict(cusip="67066G104", asset_category="EC", balance_units="NS",
                         balance=balance, reported_value_usd=value),
                    dict(cusip="67066G104", asset_category="DE", balance_units="NC",
                         balance="5", reported_value_usd="100"),
                ],
            ), f"digest-{n}")
        _, rows, _ = read_position_changes(
            self.db, "fund", date(2026, 9, 30), date(2026, 6, 30), cusip="67066G104",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["comparison_status"], "reported_shares_unavailable")
        self.assertIsNone(rows[0]["share_change"])
        self.assertEqual(rows[0]["reported_value_change_usd"], Decimal("0.000000000000000001"))
        record = next(change_files(
            self.db, "NVDA", "67066G104", "fund", date(2026, 9, 30), date(2026, 6, 30), 100,
            {"source_commit": "a" * 40, "database_sha256": "b" * 64},
        ))
        self.assertEqual(record[0], "0001.json")
        [exported] = json.loads(record[1])["positions"]
        self.assertIsNone(exported["share_change"])
        self.assertEqual(exported["reported_value_change_usd"], "0.000000000000000001")

    def test_same_day_order_unknown_until_acceptance_evidence(self):
        self.load(1, "2026-10-02")
        self.load(2, "2026-10-03", "RESTATEMENT")
        self.load(3, "2026-10-03", "NEW HOLDINGS")
        self.assertEqual(self.effective(), [])
        self.load(4, "2026-10-04", "RESTATEMENT", accepted_at="2026-10-04T12:00:00Z")
        self.load(5, "2026-10-04", "NEW HOLDINGS", accepted_at="2026-10-04T13:00:00Z")
        self.assertEqual(self.effective(), ["0000000001-26-000004", "0000000001-26-000005"])
        self.load(6, "2026-10-05", "unrecognized")
        self.assertEqual(self.effective(), [])

    def test_replay_conflict_and_atomic_bad_position(self):
        self.assertTrue(self.load(1, "2026-10-02"))
        self.assertFalse(self.load(1, "2026-10-02"))
        with self.assertRaisesRegex(ValueError, "archive changed"):
            self.load(1, "2026-10-02", manager_name="different")
        with self.assertRaises(store.duckdb.ConstraintException):
            self.load(2, "2026-10-03", manager_cik="2", holdings=[{"cusip": "49271V100"}])
        self.assertEqual(self.db.execute("SELECT count(*) FROM filings").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM entities").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM securities").fetchone()[0], 1)

    def test_unbound_source_cannot_change_existing_filing_or_fund_identity(self):
        self.assertTrue(self.load(1, "2026-10-02"))
        registrar = "0000725781"
        accepted = {
            "accession": "0000725781-26-000153", "form": "NPORT-P",
            "registrant_cik": registrar, "series_id": "S000027837",
            "report_date": "2026-07-31", "filing_date": "2026-09-28",
            "source": "https://www.sec.gov/Archives/edgar/data/725781/0000725781-26-000153.txt",
            "holdings": [{"cusip": "49271V100", "balance": "1", "reported_value_usd": "10"}],
        }
        self.assertTrue(store.load_filing(self.db, accepted, "valid"))
        for source in ("https://www.sec.gov/Archives/edgar/data/2/0000000001-26-000002.txt",
                       "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt"):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "source URL"):
                self.load(2, "2026-10-03", "RESTATEMENT", source=source)

        october = {**accepted, "accession": "0000725781-26-000200",
                   "report_date": "2026-10-31", "filing_date": "2026-12-29",
                   "source": "https://www.sec.gov/Archives/edgar/data/725781/0000725781-26-000200.txt"}
        for invalid in ({**october, "registrant_cik": "0000826644"},
                        {**october, "source": "https://example.invalid/0000725781-26-000200.txt"}):
            with TemporaryDirectory() as temp:
                src = Path(temp) / (invalid["accession"] + ".json.gz")
                src.write_bytes(gzip.compress(json.dumps(invalid).encode()))
                with self.assertRaisesRegex(ValueError, "source URL"):
                    store.load_archive(self.db, src)

        self.assertEqual(self.effective(), ["0000000001-26-000001"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM filings").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM fund_reporter_registrant_conflicts").fetchone(), (0,))
        self.assertEqual(self.db.execute("SELECT accession FROM effective_fund_holdings").fetchall(),
                         [(accepted["accession"],)])
        self.assertTrue(store.load_filing(self.db, october, "correct"))
        self.assertFalse(store.load_filing(self.db, october, "correct"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM fund_reporter_registrant_conflicts").fetchone(), (0,))

    def test_reconciliation_mismatch_never_commits_partial_filing(self):
        doc = {
            "accession": "0000000001-26-000001", "form": "13F-HR", "manager_cik": "1",
            "report_date": "2026-09-30", "filing_date": "2026-10-02", "source": "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt",
            "holdings": [{"cusip": "67066G104", "shares": "2", "value_usd": 125}],
        }
        raw = json.dumps(doc).encode()
        altered = [(*row[:-1], Decimal(126)) for row in store.position_rows(doc, "firm")]
        with patch.object(store, "position_rows", return_value=iter(altered)):
            with self.assertRaisesRegex(ValueError, "database reconciliation mismatch"):
                reconcile(self.db, doc["accession"], doc["form"], raw, doc, insert=True)
        for table in ("filings", "firm_holdings", "entities", "securities", "entity_observations"):
            self.assertEqual(self.db.execute(f"SELECT count(*) FROM {table}").fetchone(), (0,))
        self.assertEqual(reconcile(self.db, doc["accession"], doc["form"], raw, doc, insert=True), (True, 1))
        self.assertEqual(reconcile(self.db, doc["accession"], doc["form"], raw, doc, insert=True), (False, 1))

    def test_verified_filing_date_changes_revision_order_without_rewriting_source(self):
        accepted, official = date(2026, 10, 2), date(2026, 10, 4)
        evidence = store.FilingDateEvidence(accepted, official, accepted, "a" * 64, "b" * 64,
                                            "c" * 40, "d" * 64)
        accession = "0000000001-26-000002"
        self.load(1, "2026-10-01")
        self.load(3, "2026-10-03", "RESTATEMENT")
        self.assertTrue(self.load(2, "2026-10-02", "NEW HOLDINGS", evidence=evidence))
        self.assertFalse(self.load(2, "2026-10-02", "NEW HOLDINGS", evidence=evidence))
        self.assertFalse(self.load(2, "2026-10-02", "NEW HOLDINGS"))
        store.check_filing_date(self.db, accession, evidence)
        self.assertEqual(self.effective(), [accession, "0000000001-26-000003"])
        _, rows, _ = read_page(self.db, "firm", date(2026, 9, 30), cusip="67066G104")
        self.assertEqual(rows[0]["filing_date"], official)
        self.load(4, "2026-10-02")
        with self.assertRaisesRegex(ValueError, "filing-date evidence differs"):
            self.load(4, "2026-10-02", evidence=evidence)
        self.assertEqual(self.db.execute("SELECT count(*) FROM filing_date_evidence").fetchone(), (1,))

    def test_standalone_fund_precision_matches_normalized_archive(self):
        doc = {
            "accession": "0000850027-26-000030", "form": "NPORT-P",
            "registrant_cik": "0000850027", "identity_registrant_cik": "0000850027",
            "fund_id": "CIK0000850027", "identity_basis": "explicit_not_applicable_series",
            "series_name_reported": "N/A", "series_lei_reported": "N/A",
            "report_date": "2026-09-30", "filing_date": "2026-10-21",
            "source": "https://www.sec.gov/Archives/edgar/data/850027/0000850027-26-000030.txt",
            "holdings": [{"cusip": "49271V100", "balance": "2.7199999997392297",
                          "reported_value_usd": "-1953.1899999999441"}],
        }
        self.assertTrue(store.load_filing(self.db, doc, "fixture"))
        self.assertEqual(self.db.execute(
            "SELECT fund_id, quantity, value_usd FROM effective_fund_holdings"
        ).fetchone(), (
            "fund:registrant:0000850027", Decimal("2.7199999997392297"),
            Decimal("-1953.1899999999441"),
        ))

    def test_legacy_series_converges_with_modern_id_without_weakening_identity_checks(self):
        cik = "cik:0000702435"
        legacy = {"series_id": "S000032099"}
        modern = dict(legacy, fund_id="S000032099", identity_basis="sec_series_id")
        self.assertEqual(store.fund_identity(legacy, cik), store.fund_identity(modern, cik))
        self.assertEqual(store.fund_identity(legacy, cik), "series:S000032099")
        for unsupported in (
            {"series_id": "S000000000"},
            {"series_id": "N/A"},
            dict(legacy, fund_id="S000032100", identity_basis="sec_series_id"),
            dict(modern, identity_registrant_cik="0000747546"),
        ):
            with self.subTest(unsupported=unsupported), self.assertRaises(ValueError):
                store.fund_identity(unsupported, cik)

    def test_zero_lei_is_not_a_verified_standalone_match(self):
        cik = "cik:0001407736"
        doc = dict(fund_id="CIK0001407736", identity_registrant_cik="0001407736",
                   identity_basis="matching_registrant_series_lei",
                   registrant_lei="0" * 20, series_lei_reported="0" * 20)
        with self.assertRaisesRegex(ValueError, "invalid registrant or series LEI match"):
            store.fund_identity(doc, cik)
        valid_lei = "549300DLEPB2S2JE2L46"
        doc.update(registrant_lei=valid_lei, series_lei_reported=valid_lei)
        self.assertEqual(store.fund_identity(doc, cik), "fund:registrant:0001407736")

    def test_archived_firm_and_fund_reconciliation(self):
        root = Path(__file__).resolve().parents[1] / "CapitalSignal/data/history/normalized"
        alternate = os.getenv("OWNERSHIP_ARCHIVE_FIXTURES")
        files = [
            ("13f", "0001104659-26-117771", "firm_holdings", "value_usd"),
            ("13f", "0000009631-26-000040", "firm_holdings", "value_usd"),
            ("funds", "0000005094-26-000036", "fund_holdings", "reported_value_usd"),
            ("funds", "0000005138-26-000062", "fund_holdings", "reported_value_usd"),
        ]
        paths = [((Path(alternate) if alternate else root / folder) / (acc + ".json.gz"))
                 for folder, acc, _, _ in files]
        self.assertTrue(all(path.is_file() for path in paths), paths)
        expected_totals = {}
        for path, (_, accession, table, value_key) in zip(paths, files):
            raw = gzip.decompress(path.read_bytes())
            doc = json.loads(raw, parse_float=Decimal)
            expected = sum(Decimal(str(row[value_key])) for row in doc["holdings"])
            expected_totals[accession] = (hashlib.sha256(raw).hexdigest(), len(doc["holdings"]), expected)
            self.assertTrue(store.load_archive(self.db, path))
            self.assertFalse(store.load_archive(self.db, path))
            self.assertEqual(self.db.execute(
                f"SELECT count(*), sum(value_usd) FROM {table} WHERE accession = ?", [accession]
            ).fetchone(), (len(doc["holdings"]), expected))
            self.assertEqual(self.db.execute(
                "SELECT normalized_sha256, source_url FROM filings WHERE accession = ?", [accession]
            ).fetchone(), (hashlib.sha256(raw).hexdigest(), doc["source"]))

        self.assertEqual(stored_totals(self.db), expected_totals)

        for accession, security, shares, value in [
            ("0001104659-26-117771", "cusip:67066G104", 1241900, 283625122),
            ("0000009631-26-000040", "cusip:49271V100", 1027978, 31188615),
        ]:
            self.assertEqual(self.db.execute(
                """SELECT quantity, value_usd FROM effective_firm_holdings
                WHERE accession = ? AND security_id = ? AND option_side IS NULL""",
                [accession, security],
            ).fetchall(), [(shares, value)])

        columns, kdp, after = read_page(
            self.db, "firm", date(2026, 9, 30), cusip="49271V100", limit=1,
        )
        self.assertIn("source_url", columns)
        self.assertEqual(kdp[0]["quantity"], 1027978)
        self.assertIsNone(after)
        self.assertEqual(csv_value(" =SUM(A1)"), "' =SUM(A1)")
        self.assertEqual(csv_value(Decimal("-1")), Decimal("-1"))
        with self.assertRaises(ValueError):
            read_page(self.db, "fund", date(2026, 8, 31), reporter="cik:0000005094")
        _, fund_first, after = read_page(
            self.db, "fund", date(2026, 8, 31), reporter="fund:registrant:0000005094",
            limit=2,
        )
        _, fund_next, _ = read_page(
            self.db, "fund", date(2026, 8, 31), reporter="fund:registrant:0000005094",
            limit=2, after=after,
        )
        self.assertEqual([row["source_row"] for row in fund_first + fund_next], [1, 2, 3, 4])

        # A fund amendment replaces that fund's report without changing the manager lane.
        fund = json.loads(gzip.decompress(paths[2].read_bytes()), parse_float=Decimal)
        amendment = copy.copy(fund)
        amendment.update(accession="0000005094-26-999999", form="NPORT-P/A",
                         filing_date="2026-11-01", holdings=[],
                         source="https://www.sec.gov/Archives/edgar/data/5094/0000005094-26-999999.txt")
        store.load_filing(self.db, amendment, "synthetic amendment")
        self.assertEqual(self.db.execute("SELECT count(*) FROM effective_fund_holdings WHERE fund_id = ?",
                                        ["fund:registrant:0000005094"]).fetchone()[0], 0)
        self.assertGreater(self.db.execute("SELECT count(*) FROM effective_firm_holdings").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()

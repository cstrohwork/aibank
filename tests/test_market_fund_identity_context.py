import gzip
import hashlib
import json
from datetime import date
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_ownership_market as market
import ownership_store as store


PERIOD = date(2026, 9, 30)


def write_filing(root, number, *, fund, day, period=PERIOD, registrant="0002020928",
                 series="S000105688", holdings=None):
    accession = f"{registrant}-26-{number:06d}"
    doc = {
        "accession": accession,
        "form": "NPORT-P" if fund else "13F-HR",
        "report_date": period.isoformat(),
        "filing_date": day.isoformat(),
        "source": f"https://www.sec.gov/Archives/edgar/data/{int(registrant)}/{accession}.txt",
    }
    if fund:
        doc.update(registrant_cik=registrant, registrant_name="Legal registrant",
                   identity_registrant_cik=registrant, identity_basis="sec_series_id",
                   series_id=series, fund_id=series, fund_name="Test Fund")
        doc["holdings"] = holdings if holdings is not None else [{
            "cusip": "037833100", "issuer": "Apple", "asset_category": "EC",
            "balance": "10", "balance_units": "NS", "currency_code": "USD",
            "reported_value_usd": "2500",
        }]
    else:
        doc.update(manager_cik=registrant, manager_name="Test Manager")
        doc["holdings"] = [{"cusip": sid.split(":")[1], "issuer": ticker, "shares": "10",
                            "share_type": "SH", "value_usd": "100"} for sid, ticker in market.TICKERS.items()]
    file = root / ("funds" if fund else "13f") / (accession + ".json.gz")
    file.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
    return accession


class MarketFundIdentityContextTests(unittest.TestCase):
    def test_off_period_identity_becomes_visible_at_filing_cutoff(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archives"
            (archive / "funds").mkdir(parents=True)
            (archive / "13f").mkdir()
            write_filing(archive, 1, fund=False, day=date(2026, 10, 15))
            selected = write_filing(archive, 2, fund=True, day=date(2026, 10, 20))
            control = write_filing(archive, 3, fund=True, day=date(2026, 10, 20), series="S000100001")
            write_filing(archive, 4, fund=True, period=date(2026, 6, 30), day=date(2026, 10, 21))
            conflicting = write_filing(archive, 5, fund=True, period=date(2026, 8, 31),
                                       day=date(2026, 10, 22), registrant="0001750821",
                                       holdings=[{"balance": "invalid"}])
            tracked = "\n".join(str(path) for path in sorted(archive.glob("*/*.json.gz"))).encode()
            for date_, outcome, context_count, expected in (
                (date(2026, 10, 20), "effective", 0, {selected, control}),
                (date(2026, 10, 21), "effective", 1, {selected, control}),
                (date(2026, 10, 22), "ambiguous_revision", 2, {control}),
            ):
                with self.subTest(cutoff=date_):
                    workspace = root / date_.isoformat()
                    workspace.mkdir()
                    with patch.object(market, "ROOT", archive), patch.object(subprocess, "check_output", return_value=tracked):
                        receipt = market.load_archive(workspace, PERIOD, date_)
                    self.assertEqual(receipt["fund_identity_context"], {
                        "selected_period": 2, "off_period": context_count, "rejected_off_period": 0,
                    })
                    self.assertEqual(receipt["source_rows"], {"firm": 4, "fund": 2})
                    self.assertEqual(receipt["loaded_filings"], 3)
                    with duckdb.connect() as db:
                        market.materialize(db, workspace, receipt)
                        self.assertEqual(db.execute(
                            "SELECT status FROM revisions WHERE accession=?", [selected]
                        ).fetchone(), (outcome,))
                        conflicts = [("series:S000105688", 2, 3)] if context_count == 2 else []
                        self.assertEqual(db.execute(
                            "SELECT reporter_id, registrant_count, observed_accessions "
                            "FROM fund_reporter_registrant_conflicts"
                        ).fetchall(), conflicts)
                        self.assertEqual(receipt["fund_identity_context"]["conflicted_reporters"], len(conflicts))
                        self.assertEqual({row[0] for row in db.execute(
                            "SELECT accession FROM market_positions WHERE lane='fund'"
                        ).fetchall()}, expected)
                        self.assertEqual(db.execute(
                            "SELECT count(*) FROM filings WHERE report_date<>?", [PERIOD]
                        ).fetchone(), (0,))
                        self.assertEqual(db.execute(
                            "SELECT count(*) FROM market_fund_identity_context WHERE accession=?", [conflicting]
                        ).fetchone(), (int(context_count == 2),))
                        out = workspace / "assets"
                        out.mkdir()
                        market.assets(db, out, receipt)
                        for prefix in ("r", "s"):
                            actual = set()
                            for file in out.glob(f"{prefix}-*.json.gz"):
                                for line in gzip.decompress(file.read_bytes()).splitlines():
                                    row = json.loads(line)
                                    if row[0] == "fund":
                                        actual.add(row[7])
                            self.assertEqual(actual, expected)

    def test_rejected_observable_context_holds_only_resolved_reporter(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archives"
            (archive / "funds").mkdir(parents=True)
            (archive / "13f").mkdir()
            write_filing(archive, 1, fund=False, day=date(2026, 10, 15))
            held = write_filing(archive, 2, fund=True, day=date(2026, 10, 20))
            control = write_filing(archive, 3, fund=True, day=date(2026, 10, 20), series="S000100001")
            rejected = write_filing(archive, 4, fund=True, period=date(2026, 8, 31),
                                    day=date(2026, 10, 22), registrant="0001750821")
            source = archive / "funds" / f"{rejected}.json.gz"
            malformed = json.loads(gzip.decompress(source.read_bytes()))
            # Same legal registrant and a structurally valid URL, but a different filing accession.
            malformed["source"] = "https://www.sec.gov/Archives/edgar/data/1750821/0001750821-26-000009.txt"
            source.write_bytes(gzip.compress(json.dumps(malformed).encode(), mtime=0))
            tracked = "\n".join(str(path) for path in sorted(archive.glob("*/*.json.gz"))).encode()
            for cutoff in (date(2026, 10, 21), date(2026, 10, 22)):
                workspace = root / cutoff.isoformat()
                workspace.mkdir()
                with patch.object(market, "ROOT", archive), patch.object(subprocess, "check_output", return_value=tracked):
                    receipt = market.load_archive(workspace, PERIOD, cutoff)
                affected = cutoff.day == 22
                self.assertEqual(receipt["fund_identity_context"]["rejected_off_period"], int(affected))
                with duckdb.connect() as db:
                    market.materialize(db, workspace, receipt)
                    self.assertEqual(db.execute(
                        "SELECT accession FROM market_positions WHERE lane='fund' ORDER BY accession"
                    ).fetchall(), [(control,)] if affected else [(held,), (control,)])
                    self.assertEqual(receipt["outcomes_fund"].get("unverified_fund_identity_context", 0), int(affected))
                    self.assertEqual(db.execute(
                        "SELECT status FROM ownership_revision_status WHERE accession=?", [held]
                    ).fetchone(), ("unverified_fund_identity_context" if affected else "effective",))
                    self.assertEqual(db.execute(
                        "SELECT accession FROM effective_fund_holdings ORDER BY accession"
                    ).fetchall(), [(control,)] if affected else [(held,), (control,)])
                    self.assertEqual(db.execute("SELECT count(*) FROM fund_holdings").fetchone(), (2,))
                    self.assertEqual(receipt["fund_identity_context"]["conflicted_reporters"], 0)
                if affected:
                    [record] = json.loads((workspace / "fund-identity-rejections.json").read_bytes())
                    self.assertEqual(record["accession"], rejected)
                    self.assertEqual(record["archive_path"], str(source))
                    self.assertEqual(record["reporter_id"], "series:S000105688")
                    self.assertEqual(record["filing_date"], "2026-10-22")
                    self.assertIsNotNone(record["archive_sha256"])
                    self.assertIsNotNone(record["normalized_sha256"])

    def test_unknown_rejected_identity_aborts_with_evidence(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archive"
            (archive / "funds").mkdir(parents=True)
            (archive / "13f").mkdir()
            unknown = archive / "funds" / "0001750821-26-000004.json.gz"
            unknown.write_bytes(b"not gzip")
            with patch.object(market, "ROOT", archive), patch.object(
                subprocess, "check_output", return_value=str(unknown).encode()
            ):
                with self.assertRaisesRegex(RuntimeError, "unknown reporter scope"):
                    market.load_archive(root, PERIOD, date(2026, 12, 28))
            [record] = json.loads((root / "fund-identity-rejections.json").read_bytes())
            self.assertIsNone(record["reporter_id"])
            self.assertIsNone(record["filing_date"])
            self.assertIsNone(record["normalized_sha256"])
            self.assertIsNotNone(record["archive_sha256"])

    def test_duplicate_accession_in_two_lanes_aborts_before_cutoff_filter(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archive"
            (archive / "funds").mkdir(parents=True)
            (archive / "13f").mkdir()
            write_filing(archive, 1, fund=False, day=date(2026, 10, 15))
            write_filing(archive, 1, fund=True, period=date(2026, 8, 31), day=date(2026, 10, 22))
            tracked = "\n".join(str(path) for path in sorted(archive.glob("*/*.json.gz"))).encode()
            with patch.object(market, "ROOT", archive), patch.object(subprocess, "check_output", return_value=tracked):
                with self.assertRaisesRegex(RuntimeError, "duplicate accession paths"):
                    market.load_archive(root, PERIOD, date(2026, 12, 28))

    def test_fund_locator_binds_the_legal_cik_and_accession(self):
        registrant = "cik:0000002230"
        accession = "0001104659-26-120570"
        root = "https://www.sec.gov/Archives/edgar/data"
        for path in ("2230/0001104659-26-120570.txt", "2230/000110465926120570/primary_doc.xml"):
            self.assertTrue(market.fund_source_matches(f"{root}/{path}", registrant, accession))
        for path in ("2230/0001104659-26-120571.txt", "18748/0001104659-26-120570.txt",
                     "2230/000110465926120571/primary_doc.xml", "2230/000110465926120570/"):
            self.assertFalse(market.fund_source_matches(f"{root}/{path}", registrant, accession))

    def test_firm_locator_binds_manager_and_full_accession(self):
        manager = "cik:0000002230"
        accession = "0001104659-26-120570"
        root = "https://www.sec.gov/Archives/edgar/data"
        supported = (
            "2230/0001104659-26-120570.txt",
            "2230/0001104659-26-120570-index.htm",
            "2230/000110465926120570/holdings_09.30.26.xml",
        )
        unrelated = (
            "2230/0001104659-26-120571.txt",
            "1104659/0001104659-26-120570.txt",
            "2230/000110465926120571/primary_doc.xml",
            "2230/000110465926120570/",
            "2230/0001104659-26-120570.txt?type=13F",
            "2230/company.htm",
        )
        for path in supported:
            with self.subTest(path=path):
                self.assertTrue(market.firm_source_matches(f"{root}/{path}", manager, accession))
        for path in unrelated:
            with self.subTest(path=path):
                self.assertFalse(market.firm_source_matches(f"{root}/{path}", manager, accession))

    def test_unverified_firm_restatement_locator_holds_only_its_visible_chain(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archive"
            (archive / "13f").mkdir(parents=True)
            (archive / "funds").mkdir()
            original = write_filing(archive, 1, fund=False, day=date(2026, 10, 19))
            other_manager = write_filing(archive, 2, fund=False, day=date(2026, 10, 19), registrant="0001750821")
            other_fund = write_filing(archive, 3, fund=True, day=date(2026, 10, 19))
            amended = write_filing(archive, 4, fund=False, day=date(2026, 12, 1))
            path = archive / "13f" / f"{amended}.json.gz"
            document = json.loads(gzip.decompress(path.read_bytes()))
            document.update(form="13F-HR/A", amendment_type="RESTATEMENT")
            valid_source = document["source"]
            wrong_manager = valid_source.replace("/2020928/", "/1750821/")
            wrong_accession = valid_source.replace(amended, original)
            tracked = "\n".join(map(str, sorted(archive.glob("*/*.json.gz")))).encode()
            cases = (
                ("earlier-cutoff", date(2026, 11, 30), wrong_manager, original, "effective"),
                ("wrong-manager", date(2026, 12, 1), wrong_manager, None, "unverified_selected_revision"),
                ("wrong-accession", date(2026, 12, 1), wrong_accession, None, "unverified_selected_revision"),
                ("reviewed", date(2026, 12, 1), valid_source, amended, "superseded"),
            )
            for label, cutoff, source, effective, status in cases:
                with self.subTest(case=label):
                    document["source"] = source
                    normalized = json.dumps(document).encode()
                    compressed = gzip.compress(normalized, mtime=0)
                    path.write_bytes(compressed)
                    workspace = root / label
                    workspace.mkdir()
                    with patch.object(market, "ROOT", archive), patch.object(
                        subprocess, "check_output", return_value=tracked
                    ):
                        receipt = market.load_archive(workspace, PERIOD, cutoff)
                    with duckdb.connect() as db:
                        market.materialize(db, workspace, receipt)
                        expected = {other_manager, other_fund}
                        if effective is not None:
                            expected.add(effective)
                        observed = {row[0] for row in db.execute(
                            "SELECT DISTINCT accession FROM market_positions"
                        ).fetchall()}
                        self.assertEqual(observed, expected)
                        self.assertEqual(db.execute(
                            "SELECT status FROM revisions WHERE accession=?", [original]
                        ).fetchone(), (status,))
                        self.assertEqual(db.execute(
                            "SELECT count(*) FROM firm_holdings WHERE accession=?", [original]
                        ).fetchone(), (4,))
                    if effective is None:
                        reject_path = workspace / "selected-revision-rejections.json"
                        [record] = json.loads(reject_path.read_bytes())
                        self.assertEqual(record["accession"], amended)
                        self.assertEqual(record["reporter_id"], "cik:0002020928")
                        self.assertEqual(record["source_url"], source)
                        self.assertEqual(record["archive_sha256"], hashlib.sha256(compressed).hexdigest())
                        self.assertEqual(record["normalized_sha256"], hashlib.sha256(normalized).hexdigest())
                        self.assertIn("firm source URL does not match manager and accession", record["reason"])
                    else:
                        self.assertEqual(receipt["selected_revision_rejections"], [])

    def test_rejected_visible_replacement_holds_prior_effective_rows_at_cutoff(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archive"
            (archive / "funds").mkdir(parents=True)
            (archive / "13f").mkdir()
            write_filing(archive, 1, fund=False, day=date(2026, 10, 15))
            original = write_filing(archive, 2, fund=True, day=date(2026, 10, 20))
            control = write_filing(archive, 3, fund=True, day=date(2026, 10, 20), series="S000100001")
            replacement = write_filing(archive, 4, fund=True, day=date(2026, 12, 1))
            selected = archive / "funds" / f"{replacement}.json.gz"
            amended = json.loads(gzip.decompress(selected.read_bytes()))
            amended["form"] = "NPORT-P/A"
            tracked = "\n".join(str(path) for path in sorted(archive.glob("*/*.json.gz"))).encode()
            variants = (
                ("as-filed", date(2026, 11, 30), None, {original, control}, "effective"),
                ("valid", date(2026, 12, 1), "2500", {replacement, control}, "superseded"),
                ("invalid", date(2026, 12, 1), None, {control}, "unverified_selected_revision"),
            )
            for label, cutoff, value, expected, status in variants:
                with self.subTest(variant=label):
                    amended["holdings"][0]["reported_value_usd"] = value
                    selected.write_bytes(gzip.compress(json.dumps(amended).encode(), mtime=0))
                    workspace = root / label
                    workspace.mkdir()
                    with patch.object(market, "ROOT", archive), patch.object(
                        subprocess, "check_output", return_value=tracked
                    ):
                        receipt = market.load_archive(workspace, PERIOD, cutoff)
                    with duckdb.connect() as db:
                        market.materialize(db, workspace, receipt)
                        with self.assertRaisesRegex(duckdb.Error, "require the canonical archive"):
                            db.execute(store.revision_query(filed_through=True, family="fund"),
                                       [cutoff, PERIOD, PERIOD, None, None]).fetchall()
                        for source in ("effective_fund_holdings", "market_positions"):
                            where = " WHERE lane='fund'" if source == "market_positions" else ""
                            self.assertEqual({row[0] for row in db.execute(
                                f"SELECT accession FROM {source}{where}"
                            ).fetchall()}, expected)
                        self.assertEqual(db.execute(
                            "SELECT status FROM ownership_revision_status WHERE accession=?", [original]
                        ).fetchone(), (status,))
                        self.assertEqual(db.execute(
                            "SELECT count(*) FROM fund_holdings WHERE accession=?", [original]
                        ).fetchone(), (1,))
                    if label == "invalid":
                        [record] = json.loads((workspace / "selected-revision-rejections.json").read_bytes())
                        self.assertEqual(record["accession"], replacement)
                        self.assertEqual(record["reporter_id"], "series:S000105688")
                        self.assertEqual(record["revision"], "replace")
                        self.assertEqual(record["report_date"], PERIOD.isoformat())
                        self.assertEqual(record["filing_date"], "2026-12-01")
                        self.assertIsNotNone(record["normalized_sha256"])
                        self.assertEqual(receipt["selected_revision_holds"], {
                            "rejected_filings": 1, "reporter_periods": 1,
                        })
                    else:
                        self.assertFalse((workspace / "selected-revision-rejections.json").exists())

    def test_unknown_firm_amendment_clock_aborts_before_materialization(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archive"
            (archive / "funds").mkdir(parents=True)
            (archive / "13f").mkdir()
            write_filing(archive, 1, fund=False, day=date(2026, 10, 15))
            write_filing(archive, 2, fund=True, day=date(2026, 10, 20))
            amendment = write_filing(archive, 3, fund=False, day=date(2026, 12, 1))
            subject = archive / "13f" / f"{amendment}.json.gz"
            doc = json.loads(gzip.decompress(subject.read_bytes()))
            doc.update(form="13F-HR/A", amendment_type="RESTATEMENT", filing_date="2026-12-32")
            subject.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
            tracked = "\n".join(str(path) for path in sorted(archive.glob("*/*.json.gz"))).encode()
            for cutoff in (date(2026, 11, 30), date(2026, 12, 28)):
                with self.subTest(cutoff=cutoff):
                    workspace = root / cutoff.isoformat()
                    workspace.mkdir()
                    with patch.object(market, "ROOT", archive), patch.object(
                        subprocess, "check_output", return_value=tracked
                    ):
                        with self.assertRaisesRegex(RuntimeError, "unverified filing clock"):
                            market.load_archive(workspace, PERIOD, cutoff)
                    [record] = json.loads((workspace / "selected-revision-rejections.json").read_bytes())
                    self.assertEqual(record["accession"], amendment)
                    self.assertEqual(record["reporter_id"], "cik:0002020928")
                    self.assertEqual(record["revision"], "replace")
                    self.assertEqual(record["report_date"], PERIOD.isoformat())
                    self.assertIsNone(record["filing_date"])
                    self.assertEqual(record["source_filing_date"], "2026-12-32")
                    self.assertIsNotNone(record["normalized_sha256"])
                    self.assertFalse((workspace / "warehouse.duckdb").exists())

    def test_conflicting_amendment_accession_cannot_establish_scope_or_cutoff(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archive"
            (archive / "funds").mkdir(parents=True)
            (archive / "13f").mkdir()
            write_filing(archive, 1, fund=False, day=date(2026, 10, 15))
            write_filing(archive, 2, fund=True, day=date(2026, 10, 20))
            claimed_accession = "0002020928-26-999999"
            for family, folder, form in (("firm", "13f", "13F-HR/A"), ("fund", "funds", "NPORT-P/A")):
                accession = write_filing(archive, 3, fund=family == "fund", day=date(2026, 12, 1))
                subject = archive / folder / f"{accession}.json.gz"
                doc = json.loads(gzip.decompress(subject.read_bytes()))
                doc.update(accession=claimed_accession, form=form, amendment_type="RESTATEMENT",
                           accepted_at="2026-12-01T16:00:00Z")
                tracked = "\n".join(str(path) for path in sorted(archive.glob("*/*.json.gz"))).encode()
                for claimed_date in ("2026-12-01", "2026-12-32", None):
                    doc["filing_date"] = claimed_date
                    normalized = json.dumps(doc).encode()
                    compressed = gzip.compress(normalized, mtime=0)
                    subject.write_bytes(compressed)
                    for cutoff in (date(2026, 11, 30), date(2026, 12, 28)):
                        with self.subTest(family=family, claimed_date=claimed_date, cutoff=cutoff):
                            with TemporaryDirectory(dir=root) as work:
                                workspace = Path(work)
                                with patch.object(market, "ROOT", archive), patch.object(
                                    subprocess, "check_output", return_value=tracked
                                ):
                                    with self.assertRaisesRegex(RuntimeError, "amendment accession conflicts"):
                                        market.load_archive(workspace, PERIOD, cutoff)
                                [record] = json.loads((workspace / "selected-revision-rejections.json").read_bytes())
                                self.assertEqual(record["accession"], accession)
                                self.assertEqual(record["claimed_accession"], claimed_accession)
                                self.assertEqual(record["archive_path"], str(subject))
                                self.assertEqual(record["archive_sha256"], hashlib.sha256(compressed).hexdigest())
                                self.assertEqual(record["normalized_sha256"], hashlib.sha256(normalized).hexdigest())
                                self.assertEqual((record["family"], record["form"], record["revision"]),
                                                 (family, form, "replace"))
                                self.assertEqual(record["source_report_date"], PERIOD.isoformat())
                                self.assertEqual(record["source_filing_date"], claimed_date)
                                self.assertEqual(record["source_accepted_at"], doc["accepted_at"])
                                for key in ("reporter_id", "report_date", "filing_date", "accepted_at", "source_url"):
                                    self.assertIsNone(record[key], key)
                                self.assertNotIn(accession, (workspace / "filings.csv").read_text())
                                self.assertNotIn(claimed_accession, (workspace / "filings.csv").read_text())
                                self.assertFalse((workspace / "warehouse.duckdb").exists())
                subject.unlink()

    def test_misfiled_amendment_aborts_before_materialization_at_any_cutoff(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "archive"
            (archive / "funds").mkdir(parents=True)
            (archive / "13f").mkdir()
            write_filing(archive, 1, fund=False, day=date(2026, 10, 15))
            write_filing(archive, 2, fund=True, day=date(2026, 10, 20))
            for fund, family, archive_family, form, src, dest in (
                (True, "fund", "firm", "NPORT-P/A", "funds", "13f"),
                (False, "firm", "fund", "13F-HR/A", "13f", "funds"),
            ):
                accession = write_filing(archive, 3, fund=fund, day=date(2026, 12, 1))
                archived = archive / src / f"{accession}.json.gz"
                doc = json.loads(gzip.decompress(archived.read_bytes()))
                doc.update(form=form, amendment_type="RESTATEMENT", accepted_at="2026-12-01T16:00:00Z")
                subject = archived.rename(archive / dest / archived.name)
                tracked = "\n".join(str(path) for path in sorted(archive.glob("*/*.json.gz"))).encode()
                for claimed_accession in (accession, "0002020928-26-999999"):
                    for claimed_date in ("2026-12-01", "2026-12-32", None):
                        doc.update(accession=claimed_accession, filing_date=claimed_date)
                        normalized = json.dumps(doc).encode()
                        compressed = gzip.compress(normalized, mtime=0)
                        subject.write_bytes(compressed)
                        for cutoff in (date(2026, 11, 30), date(2026, 12, 28)):
                            with self.subTest(family=family, claimed_accession=claimed_accession,
                                              claimed_date=claimed_date, cutoff=cutoff), TemporaryDirectory(dir=root) as work:
                                workspace = Path(work)
                                with patch.object(market, "ROOT", archive), patch.object(
                                    subprocess, "check_output", return_value=tracked
                                ):
                                    with self.assertRaisesRegex(RuntimeError, "amendment form conflicts"):
                                        market.load_archive(workspace, PERIOD, cutoff)
                                [record] = json.loads((workspace / "selected-revision-rejections.json").read_bytes())
                                self.assertTrue(record["archive_lane_conflict"])
                                self.assertEqual(record["accession_conflict"], claimed_accession != accession)
                                self.assertEqual(record["archive_family"], archive_family)
                                self.assertEqual((record["family"], record["form"], record["revision"]), (family, form, "replace"))
                                self.assertEqual(record["accession"], accession)
                                self.assertEqual(record["claimed_accession"], claimed_accession)
                                self.assertEqual(record["archive_path"], str(subject))
                                self.assertEqual(record["archive_sha256"], hashlib.sha256(compressed).hexdigest())
                                self.assertEqual(record["normalized_sha256"], hashlib.sha256(normalized).hexdigest())
                                self.assertEqual(record["source_report_date"], PERIOD.isoformat())
                                self.assertEqual(record["source_filing_date"], claimed_date)
                                self.assertEqual(record["source_accepted_at"], doc["accepted_at"])
                                self.assertEqual(record["claimed_source_url"], doc["source"])
                                for key in ("reporter_id", "report_date", "filing_date", "accepted_at", "source_url"):
                                    self.assertIsNone(record[key], key)
                                for table in ("filings", "market_fund_identity_context", "firm_holdings", "fund_holdings"):
                                    self.assertNotIn(accession, (workspace / f"{table}.csv").read_text())
                                self.assertFalse((workspace / "warehouse.duckdb").exists())
                subject.unlink()

    def test_market_warehouse_cannot_be_reinitialized_with_canonical_views(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "market.duckdb"
            with duckdb.connect(str(path)) as db:
                db.execute("CREATE TABLE market_fund_identity_context(accession VARCHAR)")
            with self.assertRaisesRegex(ValueError, "cannot be reopened"):
                store.open_store(path)
            with store.open_store(path, read_only=True) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM market_fund_identity_context").fetchone(), (0,))

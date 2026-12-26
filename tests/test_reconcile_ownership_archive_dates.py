from datetime import date
import gzip
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from reconcile_ownership_archive_dates import inspect_original, reconcile


def fixture(accession, form, portfolio, *, xml_day=None, pointer=False):
    tag = "repPdDate" if form.startswith("NPORT") else "reportCalendarOrQuarter"
    xml_day = xml_day or date.fromisoformat(portfolio).isoformat()
    raw = (
        f"<ACCEPTANCE-DATETIME>20260615180000\nACCESSION NUMBER:\t{accession}\n"
        f"CONFORMED SUBMISSION TYPE:\t{form}\nCONFORMED PERIOD OF REPORT:\t{portfolio}\n"
        f"FILED AS OF DATE:\t20260616\n<DOCUMENT>\n<TYPE>{form}\n"
        f"<XML><filing><{tag}>{xml_day}</{tag}></filing></XML>\n</DOCUMENT>"
    ).encode()
    compressed = gzip.compress(raw, mtime=0)
    return {
        "accession": accession, "form": form, "filing_date": "2026-06-16",
        "source": f"https://www.sec.gov/Archives/edgar/data/123/{accession}.txt",
        "raw_bytes": len(raw), "sha256": sha256(raw).hexdigest(),
        "raw_file": f"history/raw/2026/{accession}.txt.gz", "archive_bytes": len(compressed),
        "status": "archived", "normalized_files": ["existing.json.gz"] if pointer else [],
    }, raw, compressed


class ArchivePortfolioDateTests(unittest.TestCase):
    def test_verified_header_dates_keep_public_date_separate_from_acceptance(self):
        record, raw, _ = fixture("0000000123-26-000001", "NPORT-P/A", "20260430", pointer=True)
        record["release_asset_sha256"] = "example"
        actual = inspect_original(record, raw)
        self.assertEqual(actual["portfolio_date"], "2026-04-30")
        self.assertEqual(actual["public_filing_date"], "2026-06-16")
        self.assertEqual(actual["accepted_at"], "2026-06-15T18:00:00-04:00")

    def test_portfolio_date_conflict_is_held(self):
        record, raw, _ = fixture("0000000123-26-000001", "13F-HR", "20260331", xml_day="2026-06-30")
        record["release_asset_sha256"] = "example"
        actual = inspect_original(record, raw)
        self.assertIsNone(actual["portfolio_date"])
        self.assertEqual(actual["portfolio_date_header"], "2026-03-31")
        self.assertEqual(actual["portfolio_dates_xml"], ["2026-06-30"])

    def test_conflicting_primary_xml_dates_are_held(self):
        for alias in ("repPdDate", "reportingPeriod"):
            with self.subTest(alias=alias):
                record, raw, _ = fixture("0000000123-26-000001", "NPORT-P", "20260331")
                raw = raw.replace(b"</filing>", f"<{alias}>2026-04-30</{alias}></filing>".encode())
                record.update(raw_bytes=len(raw), sha256=sha256(raw).hexdigest(), release_asset_sha256="example")
                actual = inspect_original(record, raw)
                self.assertIsNone(actual["portfolio_date"])
                self.assertEqual(actual["portfolio_dates_xml"], ["2026-03-31", "2026-04-30"])
                self.assertEqual(actual["normalized_state"], "pointer_absent")

    def test_matching_namespace_alias_keeps_verified_portfolio_date(self):
        record, raw, _ = fixture("0000000123-26-000001", "NPORT-P/A", "20260331")
        raw = raw.replace(b"</filing>", b'<sec:reportDate xmlns:sec="urn:test">03-31-2026</sec:reportDate></filing>')
        record.update(raw_bytes=len(raw), sha256=sha256(raw).hexdigest(), release_asset_sha256="example")
        self.assertEqual(inspect_original(record, raw)["portfolio_date"], "2026-03-31")

    def test_impossible_header_calendar_date_does_not_abort_original_review(self):
        record, raw, _ = fixture("0000000123-26-000001", "13F-HR", "20260331")
        raw = raw.replace(b"20260331", b"20260230")
        record.update(raw_bytes=len(raw), sha256=sha256(raw).hexdigest(), release_asset_sha256="example")
        actual = inspect_original(record, raw)
        self.assertIsNone(actual["portfolio_date"])
        self.assertEqual(actual["portfolio_dates_xml"], ["2026-03-31"])
        self.assertEqual(actual["accepted_at"], "2026-06-15T18:00:00-04:00")

    def test_reconciliation_keeps_in_scope_missing_pointer_distinct_from_older_source(self):
        cases = [
            fixture("0000000123-26-000001", "13F-HR", "20251231"),
            fixture("0000000123-26-000002", "NPORT-P/A", "20251130"),
            fixture("0000000123-26-000003", "NPORT-P", "20260430", pointer=True),
        ]
        with TemporaryDirectory() as name:
            path = Path(name) / "fixture.tar"
            with tarfile.open(path, "w") as archive:
                for record, _, original in cases:
                    info = tarfile.TarInfo(record["raw_file"])
                    info.size = len(original)
                    archive.addfile(info, BytesIO(original))
            pin = sha256(path.read_bytes()).hexdigest()
            after = {r["accession"]: dict(r, release_asset_sha256=pin) for r, _, _ in cases}
            after["other"] = {"form": "10-K", "status": "archived"}
            results = reconcile({}, after, {pin: path}, "2025-12-31", {"2025-12-31", "2026-03-31"})
            self.assertEqual(results["new_archived"], 4)
            self.assertEqual(results["new_position_forms"], 3)
            reported = {(r["scope"], r["normalized_state"]) for r in results["summary"]}
            self.assertEqual(reported, {
                ("priority_portfolio_date", "pointer_absent"),
                ("deferred_older_portfolio_date", "pointer_absent"),
                ("other_in_scope_portfolio_date", "pointer_present"),
            })
            path.write_bytes(path.read_bytes() + b"changed")
            with self.assertRaisesRegex(ValueError, "shard digest differs"):
                reconcile({}, after, {pin: path}, "2025-12-31", set())

    def test_original_hash_is_checked_before_reading_metadata(self):
        record, raw, _ = fixture("0000000123-26-000001", "13F-HR", "20260331")
        with self.assertRaisesRegex(ValueError, "original submission does not match ledger"):
            inspect_original(record, raw.replace(b"20260331", b"20260630"))

    def test_removed_archive_accession_is_a_failed_reconciliation(self):
        before = {"prior": {"status": "archived"}}
        with self.assertRaisesRegex(ValueError, "lost previously archived accessions"):
            reconcile(before, {}, {}, "2025-12-31", set())


if __name__ == "__main__":
    unittest.main()

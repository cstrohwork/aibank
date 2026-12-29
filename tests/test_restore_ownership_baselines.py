from datetime import date
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_store import load_filing, open_store
    from restore_ownership_baselines import restore
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


def filing(number, form, filed, period):
    accession = f"0000000001-26-{number:06}"
    return dict(
        accession=accession, source=f"https://www.sec.gov/Archives/edgar/data/1/{accession}.txt",
        form=form, filing_date=filed, report_date=period, manager_cik="0000000001",
        amendment_type="NEW HOLDINGS" if form.endswith("/A") else "",
        holdings=[{"cusip": "49271V100", "shares": "2", "value_usd": 125}],
    )


class BaselineRestoreTests(unittest.TestCase):
    def test_recovers_matching_period_without_loading_unrelated_report(self):
        original = filing(1, "13F-HR", "2026-08-12", "2026-06-30")
        later_amendment = filing(2, "13F-HR/A", "2026-10-02", "2026-06-30")
        unrelated = filing(3, "13F-HR", "2026-05-12", "2026-03-31")
        archive, blobs = {}, {}
        for doc in (original, later_amendment, unrelated):
            accession = doc["accession"]
            path = "history/normalized/13f/" + accession + ".json.gz"
            archive[accession] = dict(doc, cik=doc["manager_cik"], status="archived",
                                      normalized_files=[path])
            blobs["CapitalSignal/data/" + path] = json.dumps(doc).encode()
        raw = blobs["CapitalSignal/data/" + archive[later_amendment["accession"]]["normalized_files"][0]]
        with open_store(":memory:") as db:
            load_filing(db, later_amendment, hashlib.sha256(raw).hexdigest())
            with patch("restore_ownership_baselines.read_batch",
                       side_effect=lambda _, __, path: blobs[path]):
                dry = restore(db, None, None, archive, "2026-10-01", "2027-01-01", False)
                self.assertEqual(db.execute("SELECT count(*) FROM filings").fetchone(), (1,))
                report = restore(db, None, None, archive, "2026-10-01", "2027-01-01", True)
                repeated = restore(db, None, None, archive, "2026-10-01", "2027-01-01", True)
            self.assertEqual(dry["chains_by_family"], {"firm": {"matching_prior_filing_available": 1}, "fund": {}})
            self.assertEqual(report["chains"], [
                {"family": "firm", "reporter_id": "cik:0000000001", "report_date": "2026-06-30",
                 "status": "recovered_effective", "matching_prior_accessions": [original["accession"]]},
            ])
            self.assertEqual(report["missing_chains_before"], 1)
            self.assertEqual(report["missing_chains_after"], 0)
            self.assertEqual(report["recovered_effective_chains"], 1)
            self.assertEqual(report["results"]["inserted"], 1)
            self.assertEqual(repeated["results"], {})
            actual = db.execute("""
                SELECT accession FROM effective_firm_holdings
                WHERE report_date = ? ORDER BY accession
            """, [date(2026, 6, 30)]).fetchall()
            self.assertEqual(actual, [(original["accession"],), (later_amendment["accession"],)])
            self.assertEqual(db.execute("SELECT count(*) FROM filings").fetchone(), (2,))

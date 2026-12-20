import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_store import load_filing, open_store
    from verify_nport_cohort import verify_cohort
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership snapshot") from error


class VerifyNportCohortTests(unittest.TestCase):
    def test_keeps_verified_zero_separate_from_missing_receipts(self):
        with open_store(":memory:") as db:
            target = []
            receipts = []
            for index, (series, form, cusip) in enumerate((
                ("S000000001", "NPORT-P", "49271V100"),
                ("S000000001", "NPORT-P/A", "037833100"),
                ("S000000002", "NPORT-P", "49271V100"),
            ), 1):
                accession = f"0000000100-26-{index:06}"
                filed = f"2026-11-0{index}"
                pin = str(index) * 64
                load_filing(db, {
                    "accession": accession, "form": form, "series_id": series,
                    "registrant_cik": "100", "registrant_name": "Registrant", "fund_name": series,
                    "filing_date": filed, "report_date": "2026-09-30",
                    "source": "https://www.sec.gov/Archives/edgar/data/100/sample.txt",
                    "holdings": [{"cusip": cusip, "balance": "3.5", "balance_units": "NS",
                                  "asset_category": "EC", "reported_value_usd": "17.125"}],
                }, pin)
                target.append({"accession": accession, "form": form, "filing_date": filed, "report_date": "2026-09-30"})
                receipts.append({
                    "accession": accession, "series_id": series, "report_date": "2026-09-30",
                    "normalized_sha256": pin, "xml_sha256": "e" * 64, "filing_position_count": 1,
                    "verified_positions": [[1, cusip, "3.5", "17.125"]] if cusip == "49271V100" else [],
                    "scoped_position_counts": {"49271V100": int(cusip == "49271V100")},
                })
            denominator = {"family": "fund", "cik": "0000000100", "report_period": "2026-09-30",
                           "filed_from": "2026-10-01", "filed_through": "2026-12-20", "target_period": target}
            result = verify_cohort(db, denominator, receipts, {"49271V100"})
            self.assertEqual(result["outcomes"], {"effective_with_positions": 1,
                                                 "effective_with_verified_zero": 1, "superseded": 1})
            self.assertEqual(result["effective_positions_by_cusip"], {"49271V100": 1})
            with self.assertRaisesRegex(ValueError, "one SEC XML receipt"):
                verify_cohort(db, denominator, receipts[:1] + receipts[2:], {"49271V100"})
            with self.assertRaisesRegex(ValueError, "does not match the denominator"):
                verify_cohort(db, dict(denominator, target_period=target[:2]), receipts[:2], {"49271V100"})
            receipts[2]["verified_positions"][0][-1] = "17.12"
            with self.assertRaisesRegex(ValueError, "scoped positions differ"):
                verify_cohort(db, denominator, receipts, {"49271V100"})

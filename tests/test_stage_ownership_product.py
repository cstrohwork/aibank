from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_store import load_filing, open_store
    from stage_ownership_product import build_payload, validate_checkpoint
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class StagedOwnershipTests(unittest.TestCase):
    def test_legacy_projection_excludes_multiple_lines_and_unverified_sources(self):
        with open_store(":memory:") as db:
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("INSERT INTO securities VALUES ('cusip:49271V100')")
            db.execute("""INSERT INTO issuer_observations
                VALUES ('cusip:49271V100', 'cik:0001418135', '2026-01-01',
                        'source', 'observed_mapping_only')""")
            basic = {"cusip": "49271V100", "shares": "200", "value_usd": 2500, "share_type": "SH"}
            for number, holdings, host in [
                (1, [basic], "www.sec.gov"),
                (2, [basic, {**basic, "shares": "999"}], "www.sec.gov"),
                (3, [{**basic, "put_call": "PUT"}], "www.sec.gov"),
                (4, [basic], "example.com"),
                (5, [{**basic, "value_usd": 1500}], "www.sec.gov"),
            ]:
                accession = f"0000000001-26-{number:06}"
                load_filing(db, {
                    "accession": accession, "form": "13F-HR", "filing_date": "2026-10-22",
                    "report_date": "2026-09-30", "manager_cik": str(number),
                    "manager_name": f"Manager {number}", "holdings": holdings,
                    "source": f"https://{host}/Archives/edgar/data/{number}/{accession}.txt",
                }, str(number))
            payload = build_payload(db, "KDP", date(2026, 9, 30), date(2026, 12, 9), 1, "a" * 40)
            self.assertEqual(payload["eligible_managers"], 2)
            self.assertEqual(len(payload["positions"]), 1)
            self.assertEqual(payload["positions"][0]["manager_cik"], "0000000001")
            self.assertEqual(payload["positions"][0]["shares"], "200")
            self.assertIn("displayed subset", payload["note"])
            with self.assertRaisesRegex(ValueError, "complete, read-only audit"):
                validate_checkpoint(db, {})

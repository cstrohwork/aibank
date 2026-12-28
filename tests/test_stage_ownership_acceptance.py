from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_store import load_filing, open_store
    from export_ownership_acceptance_overlay import stage
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class StageAcceptanceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.warehouse = self.root / "warehouse.duckdb"
        self.receipt = self.root / "receipt.json"
        self.output = self.root / "output"
        self.accession = "0000000123-26-000001"
        self.doc = {
            "accession": self.accession, "manager_cik": "123", "manager_name": "Example",
            "form": "13F-HR", "report_date": "2025-12-31", "filing_date": "2026-02-25",
            "source": f"https://www.sec.gov/Archives/edgar/data/123/{self.accession}.txt",
        }
        self.proof = {
            "schema_version": 1, "source_revision": "a" * 40, "normalized_tree": "b" * 40,
            "ledger_sha256": "c" * 64, "portfolio_date": "2025-12-31",
            "raw_shard_sha256": ["f" * 64], "held": {"0000000123-26-000002": {}},
            "recovered": {self.accession: {
                "form": "13F-HR", "family": "firm", "portfolio_date": "2025-12-31",
                "normalized_filing_date": "2026-02-25", "public_filing_date": "2026-02-26",
                "accepted_at": "2026-02-26T00:20:00+00:00", "acceptance_date": "2026-02-25",
                "knowledge_date": "2026-02-26", "normalized_sha256": "d" * 64,
                "source_sha256": "e" * 64, "shard_sha256": "f" * 64, "source_position_count": 1,
                "source": self.doc["source"],
            }},
        }
        with open_store(self.warehouse) as db:
            load_filing(db, dict(self.doc, holdings=[{"cusip": "49271V100", "shares": "2", "value_usd": 50}]), "d" * 64)
        self.warehouse_pin = sha256(self.warehouse.read_bytes()).hexdigest()

    def run_stage(self, *, warehouse_pin=None, receipt_pin=None):
        value = json.dumps(self.proof).encode()
        self.receipt.write_bytes(value)
        return stage(self.warehouse, warehouse_pin or self.warehouse_pin,
                     self.receipt, receipt_pin or sha256(value).hexdigest(), self.output)

    def test_round_trips_exact_times_and_replays_without_mutating_the_warehouse(self):
        manifest = self.run_stage()
        self.assertEqual(manifest["accepted"], {"firm": {"filings": 1, "source_position_lines": 1}})
        self.assertEqual(manifest["held_accessions"], 1)
        parquet = self.output / "acceptance.parquet"
        self.assertEqual(sha256(parquet.read_bytes()).hexdigest(), manifest["parquet_sha256"])
        self.assertEqual(self.run_stage(), manifest)
        self.assertEqual(sha256(self.warehouse.read_bytes()).hexdigest(), self.warehouse_pin)
        with open_store(self.warehouse, read_only=True) as db:
            fingerprint = db.execute("""
                SELECT CAST(official_filing_date AS VARCHAR),CAST(knowledge_date AS VARCHAR),epoch_us(accepted_at)
                FROM read_parquet(?)
            """, [str(parquet)]).fetchone()
        self.assertEqual(fingerprint, ("2026-02-26", "2026-02-26", 1772065200000000))
        parquet.write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "existing staging file differs"):
            self.run_stage()
        self.assertEqual(parquet.read_bytes(), b"edited")

    def test_checks_pins_source_and_conservative_knowledge_date_before_publishing(self):
        with self.assertRaisesRegex(ValueError, "receipt digest differs"):
            self.run_stage(receipt_pin="0" * 64)
        with self.assertRaisesRegex(ValueError, "warehouse differs from its expected pin"):
            self.run_stage(warehouse_pin="0" * 64)
        row = self.proof["recovered"][self.accession]
        row["knowledge_date"] = "2026-02-25"
        with self.assertRaisesRegex(ValueError, "evidence does not reconcile"):
            self.run_stage()
        row.update(knowledge_date="2026-02-26", source_position_count=2)
        with self.assertRaisesRegex(ValueError, "differs from the pinned warehouse"):
            self.run_stage()
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()

from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_retained_ownership_market import build, native_manifest, prepare_positions


class RetainedOwnershipMarketTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.prior = {"assets": {}, "published": {}, "report_period": "2026-09-30"}
        self.manifest = self.root / "manifest.json"
        raw = (json.dumps(self.prior) + "\n").encode()
        self.manifest.write_bytes(raw)
        self.native_pin = sha256(raw).hexdigest()
        self.worker_pin = sha256(raw[:-1]).hexdigest()

    def write_parquet(self, lane, accessions):
        path = self.root / f"ownership-{lane}.parquet"
        with duckdb.connect() as db:
            db.execute("CREATE TABLE positions (accession VARCHAR, shares VARCHAR)")
            db.executemany("INSERT INTO positions VALUES (?, '10')", [(a,) for a in accessions])
            db.table("positions").write_parquet(str(path))
        count = len(accessions)
        self.prior["assets"][path.name] = {"bytes": path.stat().st_size, "rows": count,
                                           "sha256": sha256(path.read_bytes()).hexdigest()}
        self.prior["published"][lane] = {"position_rows": count}
        return path

    def test_native_predecessor_pin_is_distinct_from_worker_pin(self):
        self.assertEqual(native_manifest(self.manifest, self.native_pin), (self.prior, self.worker_pin))
        with self.assertRaisesRegex(ValueError, "native predecessor"):
            native_manifest(self.manifest, self.worker_pin)

    def test_removes_only_served_firm_positions_from_the_held_accessions(self):
        self.write_parquet("firm", ["hold", "hold", "retain"])
        self.write_parquet("fund", ["fund"])
        with duckdb.connect() as db:
            affected = prepare_positions(db, self.root, {"hold": 3, "never served": 2}, self.prior)
            self.assertEqual(affected, {"hold": 2})
            self.assertCountEqual(db.execute("SELECT * FROM market_positions").fetchall(),
                                  [("retain", "10"), ("fund", "10")])

    def test_rejects_unpinned_bytes_and_scope_excess(self):
        asset = self.write_parquet("firm", ["hold", "hold"])
        self.write_parquet("fund", ["fund"])
        with duckdb.connect() as db, self.assertRaisesRegex(ValueError, "source denominator"):
            prepare_positions(db, self.root, {"hold": 1}, self.prior)
        data = asset.read_bytes()
        asset.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        with duckdb.connect() as db, self.assertRaisesRegex(ValueError, "position asset mismatch"):
            prepare_positions(db, self.root, {"hold": 2}, self.prior)

    def test_rejects_fund_overlap(self):
        self.write_parquet("firm", ["hold"])
        self.write_parquet("fund", ["hold"])
        with duckdb.connect() as db, self.assertRaisesRegex(ValueError, "overlaps fund"):
            prepare_positions(db, self.root, {"hold": 1}, self.prior)

    def test_cannot_stage_with_an_unreviewed_hold_manifest(self):
        hold = self.root / "hold.json"
        hold.write_bytes(b"{}")
        output = self.root / "candidate"
        with self.assertRaisesRegex(ValueError, "hold manifest digest mismatch"):
            build(self.root, self.native_pin, hold, "0" * 64, "1" * 64, output)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()

import gzip
import json
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from probe_ownership_market import COLUMNS, digest, probe, shard


class MarketProbeTests(unittest.TestCase):
    def setUp(self):
        self.security = "cusip:594918104"
        self.firm = "cik:0000315066"
        self.fund = "series:S000000043"
        self.period = "2026-09-30"
        self.manifest = {
            "schema_version": 1, "tag": "ownership-market-20260930-aaaaaaaaaaaaaaaa",
            "report_period": self.period, "columns": COLUMNS, "distinct_securities": 1,
            "published": {lane: dict(position_rows=1, security_count=1, reporter_count=1)
                          for lane in ("firm", "fund")},
            "assets": {},
        }
        # The live manifest is decoded from JSON before verification.
        self.manifest["columns"] = list(COLUMNS)
        self.files = {}
        self.rows = [self.position("firm", self.firm, 1), self.position("fund", self.fund, 2)]
        self.put("catalog.json.gz", gzip.compress(json.dumps([
            ["security", self.security, "Microsoft", 1, 1, "MSFT"],
            ["reporter", self.firm, "Firm", 1, 0, None], ["reporter", self.fund, "Fund", 0, 1, None],
        ]).encode()), 3)
        self.put_shard("s", self.security, self.rows)
        for row in self.rows:
            self.put_shard("r", row[3], [row])
            self.put(f"ownership-{row[0]}.parquet", b"descriptor only", 1)

    def position(self, lane, reporter, ordinal):
        accession = "0000000001-26-000001"
        return [lane, self.security, "Microsoft", reporter, "Reporter", "12.125", "1.001",
                accession, ordinal, "2026-11-10",
                f"https://www.sec.gov/Archives/edgar/data/1/{accession}.txt", self.period]

    def put(self, name, data, count):
        self.files[name] = data
        self.manifest["assets"][name] = dict(bytes=len(data), rows=count, sha256=digest(data))

    def put_shard(self, orientation, key, rows):
        data = gzip.compress("".join(json.dumps(row) + "\n" for row in rows).encode())
        self.put(shard(orientation, key), data, len(rows))

    def get(self, route, params, _):
        if route == "manifest":
            return json.dumps(self.manifest).encode()
        self.assertEqual(params["tag"], self.manifest["tag"])
        return self.files[params["asset"]]

    def run_probe(self):
        return probe(self.get, self.manifest, [self.security], [self.firm, self.fund])

    def test_reconciles_catalog_and_both_shard_orientations(self):
        receipt = self.run_probe()
        self.assertEqual(receipt["catalog_entries"], 3)
        self.assertEqual(receipt["issuer_counts"][self.security], {"firm": 1, "fund": 1})
        self.assertEqual(receipt["reporter_counts"][self.fund], {"firm": 0, "fund": 1})
        self.assertEqual([row["rows"] for row in receipt["intersections"]], [1, 1])
        self.assertEqual(len(receipt["verified_assets"]), 4)

    def test_rejects_unchanged_row_count_with_changed_amount(self):
        row = self.rows[0].copy()
        row[6] = "1.002"
        self.put_shard("r", self.firm, [row])
        with self.assertRaisesRegex(ValueError, "issuer and reporter positions differ"):
            self.run_probe()

    def test_rejects_changed_asset_bytes_and_manifest_total(self):
        name = shard("s", self.security)
        original = self.files[name]
        self.files[name] = original + b"x"
        with self.assertRaisesRegex(ValueError, "asset digest or length differs"):
            self.run_probe()
        self.files[name] = original
        self.manifest["assets"][name]["rows"] += 1
        with self.assertRaisesRegex(ValueError, "orientation"):
            self.run_probe()

    def test_rejects_wrong_source_accession(self):
        row = self.rows[0].copy()
        row[10] = row[10].replace("26-000001", "26-000003")
        self.put_shard("s", self.security, [row, self.rows[1]])
        with self.assertRaisesRegex(ValueError, "invalid provenance"):
            self.run_probe()


if __name__ == "__main__":
    unittest.main()

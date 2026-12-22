from contextlib import chdir
from datetime import date
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from build_ownership_market import ROOT, load_archive
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the market archive builder") from error


class MarketArchivePinTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(chdir(tmp.name))
        self.git("init", "-q")
        self.git("config", "user.name", "Market archive test")
        self.git("config", "user.email", "archive@example.invalid")
        self.firm = self.write("13f", "0000000001-26-000001")
        self.fund = self.write("funds", "0000000002-26-000001")
        self.git("add", str(ROOT))
        self.git("commit", "-qm", "normalized fixture")
        self.source = self.git("rev-parse", "HEAD")

    @staticmethod
    def git(*args):
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()

    def write(self, family, accession, *, shares="1", period="2026-09-30"):
        doc = {
            "accession": accession, "report_date": period, "filing_date": "2026-11-16",
            "source": f"https://www.sec.gov/Archives/edgar/data/1/{accession}.txt",
        }
        if family == "13f":
            doc.update(form="13F-HR", manager_cik="0000000001", manager_name="Manager",
                       holdings=[{"cusip": "594918104", "shares": shares, "value_usd": "10"}])
        else:
            doc.update(form="NPORT-P", registrant_cik="0000000002", registrant_name="Registrant",
                       series_id="S000000001", fund_name="Fund",
                       holdings=[{"cusip": "594918104", "balance": shares, "reported_value_usd": "10.1"}])
        path = ROOT / family / (accession + ".json.gz")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
        return path

    def load(self, source=None):
        work = Path("work")
        work.mkdir(exist_ok=True)
        return load_archive(work, date(2026, 9, 30), date(2026, 12, 22), source or self.source)

    def test_loads_the_exact_archive_from_the_pinned_commit(self):
        receipt = self.load()
        self.assertEqual(receipt["archive_files"], 2)
        self.assertEqual(receipt["source_rows"], {"firm": 1, "fund": 1})
        self.assertEqual(receipt["quarantined_files"], 0)

    def test_rejects_same_path_valid_gzip_with_different_pinned_bytes(self):
        self.write("13f", self.firm.name.removesuffix(".json.gz"), shares="2")
        with self.assertRaisesRegex(RuntimeError, "archive bytes differ from pinned source"):
            self.load()

    def test_rejects_symlink_even_when_it_points_to_the_same_bytes(self):
        indirect = Path("external.json.gz")
        indirect.write_bytes(self.firm.read_bytes())
        self.firm.unlink()
        self.firm.symlink_to(indirect.resolve())
        with self.assertRaisesRegex(RuntimeError, "expected a regular pinned archive"):
            self.load()

    def test_explicit_pin_applies_even_after_head_advances(self):
        self.write("13f", self.firm.name.removesuffix(".json.gz"), shares="2")
        self.git("add", str(ROOT))
        self.git("commit", "-qm", "revised fixture")
        with self.assertRaisesRegex(RuntimeError, "archive bytes differ from pinned source"):
            self.load()
        self.assertEqual(self.load(self.git("rev-parse", "HEAD"))["loaded_filings"], 2)


if __name__ == "__main__":
    unittest.main()

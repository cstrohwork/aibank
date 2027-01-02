from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import duckdb
    import build_ownership_market as market
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership market builder") from error


PERIOD = date(2026, 9, 30)
CUTOFF = date(2026, 12, 28)
ORIGINAL = "0000000001-26-000001"
AMENDMENT = "0000000001-26-000002"
OTHER_FIRM = "0000000002-26-000001"
FUND = "0000000003-26-000001"


class MarketRoleHoldTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.archive = self.root / "normalized"

    def filing(self, accession, *, form="13F-HR", cik="1", amount="100", amendment_type="RESTATEMENT"):
        doc = {
            "accession": accession, "form": form, "report_date": PERIOD.isoformat(),
            "source": f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession}.txt",
            "filing_date": "2026-11-15" if form == "13F-HR/A" else "2026-10-15"
        }
        if form.startswith("13F"):
            family = "13f"
            doc.update(manager_cik=cik, manager_name="Test manager", amendment_type=amendment_type,
                       holdings=[{"issuer": ticker, "cusip": sec[6:], "class": "COM",
                                  "share_type": "SH", "shares": "10", "value_usd": amount}
                                 for sec, ticker in market.TICKERS.items()])
        else:
            family = "funds"
            doc.update(registrant_cik=cik, registrant_name="Test registrant",
                       fund_name="Test fund", series_id="S000000001",
                       holdings=[{"issuer": ticker, "cusip": sec[6:], "asset_category":"EC",
                                  "balance_units": "NS", "balance": "10", "reported_value_usd": amount}
                                 for sec, ticker in market.TICKERS.items()])
        path = self.archive / family / f"{accession}.json.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
        return {"accession": accession, "normalized_archive_sha256": market.digest(path), "source_rows": 4}

    def read_holds(self, rows, expected=None, period=PERIOD):
        path = self.root / "role.json"
        path.write_text(json.dumps({"schema_version": 1, "report_period": PERIOD.isoformat(),
                                    "archive_evidence_sha256": "c" * 64, "filings": rows}))
        return market.read_firm_role_holds(path, expected or market.digest(path), period)

    def load(self, work, holds):
        work.mkdir()
        tracked = "\n".join(str(p) for p in sorted(self.archive.glob("*/*.json.gz"))).encode()
        with patch.object(market, "ROOT", self.archive), patch.object(market.subprocess, "check_output", return_value=tracked):
            return market.load_archive(work, PERIOD, CUTOFF, firm_role_holds=holds)

    def test_effective_role_hold_stays_out_of_both_indexes_without_fallback(self):
        self.filing(ORIGINAL)
        amendment = self.filing(AMENDMENT, form="13F-HR/A", amount="110")
        self.filing(OTHER_FIRM, cik="2")
        self.filing(FUND, form="NPORT-P", cik="3")
        work = self.root / "work"
        holds, evidence = self.read_holds([amendment])
        self.assertEqual(evidence, "c" * 64)
        receipt = self.load(work, holds)
        with duckdb.connect() as db:
            market.materialize(db, work, receipt, firm_role_holds=holds)
            self.assertEqual(receipt["outcomes_firm"]["source_manager_role_hold"], 4)
            self.assertEqual(receipt["published"]["firm"]["position_rows"], 4)
            self.assertEqual(receipt["published"]["fund"]["position_rows"], 4)
            self.assertEqual(db.execute("SELECT accession FROM filings ORDER BY accession").fetchall(),
                             [(a,) for a in (ORIGINAL, AMENDMENT, OTHER_FIRM, FUND)])
            out = self.root / "out"
            out.mkdir()
            descriptors = market.assets(db, out, receipt)
        orientations = []
        for prefix in ("s", "r"):
            rows = []
            for path in out.glob(f"{prefix}-*.json.gz"):
                self.assertEqual(market.digest(path), descriptors[path.name]["sha256"])
                for line in gzip.decompress(path.read_bytes()).splitlines():
                    row = json.loads(line)
                    self.assertIn(row[7], (OTHER_FIRM, FUND))
                    rows.append((row[0], row[1], row[3], row[7], row[8]))
            self.assertEqual(len(rows), 8)
            orientations.append(set(rows))
        self.assertEqual(orientations[0], orientations[1])

    def test_role_hold_does_not_clear_additive_overlap_on_related_original(self):
        self.filing(ORIGINAL)
        amendment = self.filing(AMENDMENT, form="13F-HR/A", amendment_type="NEW HOLDINGS")
        self.filing(OTHER_FIRM, cik="2")
        self.filing(FUND, form="NPORT-P", cik="3")
        holds, _ = self.read_holds([amendment])
        work = self.root / "overlap"
        receipt = self.load(work, holds)
        with duckdb.connect() as db:
            market.materialize(db, work, receipt, firm_role_holds=holds)
            self.assertEqual(db.execute("""
                SELECT accession, outcome FROM firm_classified GROUP BY ALL ORDER BY accession
            """).fetchall(), [(ORIGINAL, "ambiguous_additive_overlap"),
                              (AMENDMENT, "source_manager_role_hold"), (OTHER_FIRM, "published")])

    def test_missing_wrong_digest_wrong_count_and_fund_lane_fail_closed(self):
        amendment = self.filing(AMENDMENT, form="13F-HR/A")
        fund = self.filing(FUND, form="NPORT-P", cik="3")
        for i, row in enumerate((
            dict(amendment, accession=OTHER_FIRM),
            dict(amendment, normalized_archive_sha256="0" * 64),
            dict(amendment, source_rows=3),
            fund,
        )):
            with self.subTest(row=row):
                holds, _ = self.read_holds([row])
                with self.assertRaisesRegex(RuntimeError, "firm role hold entries did not match selected archives"):
                    self.load(self.root / f"mismatch-{i}", holds)

    def test_manifest_rejects_duplicate_wrong_period_or_wrong_digest(self):
        row = self.filing(AMENDMENT, form="13F-HR/A")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.read_holds([row, row])
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.read_holds([row], expected=hashlib.sha256(b"changed proof").hexdigest())
        with self.assertRaisesRegex(ValueError, "invalid firm role hold manifest"):
            self.read_holds([row], period=date(2026, 6, 30))


if __name__ == "__main__":
    unittest.main()

"""Use SCOPE77_LEDGER for the pinned compressed archive state, no network."""
import json
import os
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_ttmkeys_scope77 as m


class KeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = m.ROOT / "2026-12-30-us-ttmkeys-scope77.json"
        cls.report = json.loads(cls.path.read_bytes())
        cls.rows = cls.report["rows"]
        cls.ledger = Path(os.environ.get("SCOPE77_LEDGER", m.ROOT.parent / "data/history/archive_state.json.gz"))

    def test_replay(self):
        self.assertEqual(m.encode(m.build(self.ledger)), self.path.read_bytes())

    def test_unique_and_held(self):
        self.assertEqual(len({tuple(r["key"]) for r in self.rows}), 324)
        self.assertEqual(Counter(r["parent_pr"] for r in self.rows if not r["reason"]),
                         {609: 17, 627: 68, 635: 46})
        for r in self.rows:
            self.assertIsNone(r["release_value"])
            self.assertTrue(r["release_hold"])
            self.assertFalse(r["canonical_eligible"])

    def test_dependency_oracle(self):
        # Derive expected evidence from filing years independently of observation IDs.
        filings = self.report["filings"]
        counts = Counter()
        for r in self.rows:
            if r["reason"]:
                continue
            cik, end, metric = r["key"]
            prior = end.startswith("2025") or "_yoy" in metric
            years = {"2024", "2025", "2026"} if prior else {"2025", "2026"}
            expected = {a for a, f in filings.items() if f["cik"] == cik and f["filed"][:4] in years
                        and (prior or f["form"] != "10-K" or f["filed"].startswith("2026"))}
            self.assertEqual(set(r["accessions"]), expected)
            self.assertEqual(len(r["missing_originals"]), 4 if prior else 2)
            counts[len(r["missing_originals"])] += 1
        self.assertEqual(counts, {2: 43, 4: 88})

    def test_archive_holds(self):
        filings = self.report["filings"]
        self.assertEqual(Counter(f["status"] for f in filings.values()),
                         {"absent_from_retained_ledger": 22, "current_parent_digest_matched": 6})
        for a, f in filings.items():
            self.assertEqual(f["numeric_dependencies"],
                             sum(not r["reason"] and a in r["accessions"] for r in self.rows))

    def test_cursor_alias_and_conflict(self):
        hits = [r for r in self.rows if r["prior_cursor"]]
        self.assertEqual(len(hits), 14)
        self.assertEqual(len(self.report["cursor_only"]), 4)
        self.assertEqual(sum(not r["reason"] for r in hits), 6)
        self.assertTrue(all(r["prior_cursor"]["value"] is None for r in hits))
        self.assertEqual(sum(r["prior_cursor"]["metric"] == "free_cash_flow" for r in hits), 2)
        self.assertIn(["0001899287", "2026-09-30", "net_income"],
                      [r["key"] for r in hits if r["reason"] == "original_cache_value_conflict"])

    def test_reject_wrong_source(self):
        meta = dict(cik="1", accession="a", form="10-Q", filed="2026-11-12")
        src = dict(accession="a", raw_sha256="a", raw_bytes=3)
        entry = dict(meta, filing_date=meta["filed"], sha256="b", status="archived", raw_bytes=3)
        for bad in [None, entry, dict(entry, cik="2", sha256="a")]:
            with self.assertRaises(ValueError):
                m.check_archive(meta, bad, src)

    def test_reject_collision_basis_and_drift(self):
        with self.assertRaises(ValueError):
            m.distinct({"x": 0}, "x", 1)
        with self.assertRaises(ValueError):
            m.key(dict(period_type="ttm", currency="EUR"))
        with self.assertRaises(ValueError):
            m.verified(self.path, m.ARCHIVE)

"""Run directly with private input directory and immutable firm control."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import firm_revision_scope107 as app

ROOT = None
PIN = "7404e9ba1996cee497c3de9da559b24098cc765051b4f285f115d9111329c8c8"


class TestLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("private firm inputs required")
        cls.p = app.build(ROOT, CONTROL)
        cls.ledger = cls.p["ledger"]

    def test_full_control(self):
        self.assertEqual(app.sha(app.encode(self.p)), PIN)
        self.assertFalse(self.p["approved"])
        self.assertIsNone(self.p["observed_successor"])
        self.assertEqual(len(self.ledger), 8775)
        self.assertEqual(sum(self.p["added"].values()), 98)
        self.assertEqual(sum(self.p["removed"].values()), 1438)
        self.assertEqual(sum(r["review_rows"] for r in self.ledger.values()), 3427752-1438+98)
        self.assertEqual(sum(r["market_rows"] for r in self.ledger.values()), 3436018)
        self.assertEqual(Counter(r["resolver_disposition"] for r in self.ledger.values()),
                         dict(effective=8750, manager_role=18, competing_originals=6, ambiguous_order=1))

    def test_resolver_is_not_clearance(self):
        veto = {a for a, v in self.ledger.items() if v["exclusion"]}
        self.assertEqual(len(veto), 44)
        self.assertEqual({a for a in veto if self.ledger[a]["resolver_disposition"] == "effective"},
                         set(self.p["removed"]))
        self.assertEqual(len(self.p["removed"]), 19)
        for a, r in self.ledger.items():
            self.assertFalse(r["approved"])
            self.assertEqual(r["position_sha256"] is None, a in veto)
            self.assertEqual(r["review_rows"] == 0, a in veto)
            self.assertEqual(r["policy"] == "review_only", a not in veto)

    def test_wrong_ordinal_and_value(self):
        records = app.read(ROOT, "filings.json.gz")
        with app.open_verified(CONTROL, self.p["predecessor"]) as db:
            a = next(k for k, v in records.items() if v["rows"] == 1 and not v["clocks"])
            row, = db.execute("SELECT * FROM positions WHERE accession=?", (a,))
            self.assertEqual(app.position_leaf(a, [row], records[a], {}), self.ledger[a]["position_sha256"])
            for i, wrong in [(4, "0"), (7, row[7]+1), (2, ""), (10, "")]:
                changed = list(row)
                changed[i] = wrong
                with self.assertRaises(ValueError):
                    app.position_leaf(a, [changed], records[a], {})

    def test_changed_clock(self):
        tx = app.read(ROOT, "transition.json")
        a = next(iter(self.p["added"]))
        clocks = {(x["row"][6], x["row"][7]): x["row"] for x in tx["review"] if x["row"][6] == a}
        rows = [clocks[key][:11] for key in sorted(clocks)]
        records = app.read(ROOT, "filings.json.gz")
        clocks[min(clocks)][14] = None
        with self.assertRaisesRegex(ValueError, "clock"):
            app.position_leaf(a, rows, records[a], clocks)

    def test_substitution(self):
        with self.assertRaisesRegex(ValueError, "packet"):
            app.compare(ROOT, dict(self.p, approved=True), PIN, CONTROL, None, None)
        with self.assertRaisesRegex(ValueError, "physical pin"):
            app.compare(ROOT, self.p, PIN, CONTROL, "0"*64, app.prior.OLD)
        with self.assertRaisesRegex(ValueError, "successor"):
            app.compare(ROOT, self.p, PIN, CONTROL, self.p["predecessor"], app.prior.OLD)


if __name__ == "__main__":
    ROOT, CONTROL = map(Path, sys.argv[1:3])
    unittest.main(argv=sys.argv[:1], verbosity=2)

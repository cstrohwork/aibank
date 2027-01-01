"""Run directly with the extracted private inputs and the immutable firm review."""
import gzip
import json
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import firm_cutoff_scope110 as app

ROOT = DB = None


class Cutoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("supply evidence root and clocked review path")
        cls.result = app.build(ROOT, DB)
        cls.rows = cls.result["positions"]
        cls.new = [x["row"] for x in cls.rows if x["row"][6] == app.CURRENT]

    def test_frozen(self):
        self.assertEqual(app.sha(app.encode(self.result)),
                         "d009b0f7c33aa467cdb2562e726e572622c625d139aea01a6282bee951a73319")
        self.assertFalse(self.result["accepted"] or self.result["production"] or self.result["exportable"])
        ledger = self.result["ledger"]
        self.assertEqual([(p, x["retained_rows"], x["review_only"], x["rejected"])
                          for p, x in ledger.items() if x["in_target"]],
                         [("2025-12-31", 352, 352, 0), ("2026-03-31", None, 0, 0),
                          ("2026-06-30", 278, 277, 1), ("2026-09-30", 32, 32, 0)])
        self.assertIsNone(ledger["2026-03-31"]["fingerprint"])
        self.assertFalse(ledger["2025-09-30"]["in_target"])

    def test_source_ordinals_and_units(self):
        positions = {x["row"][6:8]: x for x in self.rows}
        bad, = self.result["rejected"]
        key = ("0001848237-26-000013", 90)
        self.assertEqual((bad["accession"], bad["source_row"]), key)
        self.assertEqual(bad["reason"], "unresolved_security_identifier")
        self.assertEqual(len(positions), 1001)
        for a in app.PINS:
            doc = json.loads(gzip.decompress((ROOT/(a+".json.gz")).read_bytes()))
            for j, h in enumerate(doc["holdings"], 1):
                if (a, j) == key:
                    self.assertNotIn(key, positions)
                    self.assertEqual(bad["raw_line"], h)
                    continue
                x = positions.pop((a, j))
                row = x["row"]
                self.assertEqual(row[:4], ("cusip:"+h["cusip"], h["issuer"],
                                            "cik:"+doc["manager_cik"], doc["manager_name"]))
                self.assertEqual((x["share_class"], x["share_type"]), (h["class"], h["share_type"]))
                self.assertEqual((Decimal(row[4]), Decimal(row[5])), (Decimal(h["shares"]), h["value_usd"]))
                self.assertEqual(row[8:], (doc["filing_date"], doc["source"], doc["report_date"]))
                self.assertEqual(app.sha(app.encode(row)), x["tuple_sha256"])
                self.assertEqual(x["status"], "original")
                self.assertTrue(all(v is None for v in x["clocks"].values()))
                self.assertFalse(x["exportable"])
                self.assertIn("raw_header_and_form_unverified", x["holds"])
        self.assertFalse(positions)

    def test_scale_veto(self):
        checks = [p["unit_check"] for p in self.result["securities"].values()]
        self.assertEqual(len(checks), 32)
        self.assertEqual(sum(x["peers"] for x in checks), 62285)
        for x in checks:
            self.assertEqual(x["reason"], "unit_scale_review")
            self.assertTrue(998 < Fraction(x["ratio"]) < 1002)
        self.assertEqual(Counter(k for x in self.rows for k in x["holds"])["unit_scale_review"], 32)
        self.assertIsNone(app.scale([], self.new[0])["ratio"])

    def test_independent_reverse_and_holds(self):
        secs = self.result["securities"]
        self.assertEqual(sum(x["preserve_route_denial"] for x in secs.values()), 30)
        self.assertEqual(sum(x["existing_exclusions"] for x in secs.values()), 362)
        self.assertEqual(sum(x["rows_before"] for x in secs.values()), 93015)
        by_key = sorted(self.new)
        self.assertEqual(app.digest(by_key), self.result["reporter"]["hypothetical"])
        self.assertEqual(len(by_key), 32)
        with app.rev.open_verified(DB, app.PHYSICAL) as db:
            for row in by_key:
                p = secs[row[0]]
                rows = list(db.execute("SELECT * FROM positions WHERE security_id=? "
                                       "ORDER BY reporter_id DESC, accession DESC, source_row DESC", (row[0],)))
                rank, page, j, pin = p["insert_rank_page_ordinal_sha"][0]
                self.assertEqual((page, j, pin), ((rank-1)//200+1, row[7], app.sha(app.encode(row))))
                self.assertEqual(p["inverse"], app.digest(reversed(rows)))
                rows.insert(len(rows)+1-rank, row)
                self.assertEqual(p["hypothetical"], app.digest(reversed(rows)))
                self.assertIsNone(db.execute("SELECT 1 FROM positions WHERE accession=? AND source_row=?",
                                             row[6:8]).fetchone())
            with self.assertRaisesRegex(ValueError, "duplicate ordinal"):
                app.route(db, 2, app.OWNER, self.new+self.new[:1])
            with self.assertRaisesRegex(ValueError, "axis"):
                app.route(db, 2, "cik:0000000000", self.new)

    def test_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "physical pin"):
            app.rev.open_verified(ROOT/"cutoff.json", app.PHYSICAL)
        with self.assertRaisesRegex(ValueError, "cutoff evidence"):
            from unittest.mock import patch
            with patch.object(app, "CUTOFF", "0"*64):
                app.materialize(ROOT)


if __name__ == "__main__":
    ROOT, DB = Path(sys.argv.pop(1)), Path(sys.argv.pop(1))
    unittest.main(verbosity=2)

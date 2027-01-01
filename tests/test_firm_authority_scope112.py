"""Offline retained-filing regressions. Run with the private input directory."""
from collections import Counter
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import firm_authority_scope112 as app

ROOT = None


class Authority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("Run directly with private Scope112 inputs")
        cls.packet = app.build(ROOT)
        cls.reports = cls.packet["reports"]

    def test_frozen(self):
        self.assertEqual(app.sha(app.encode(self.packet)),
                         "c63844260f194ea071a1fd727a5fd7529d53637c8531574a13126a41fcbbc8c7")
        self.assertFalse(self.packet["production"] or self.packet["exportable"] or self.packet["admitted"])
        self.assertEqual(len(self.reports), 33)

    def test_ordinal_and_ordered_receipts(self):
        native = json.loads((ROOT/"output107.json").read_bytes())["ledger"]
        reasons = Counter()
        for a, f in self.reports.items():
            doc = json.loads(gzip.decompress((ROOT/"norm"/(a+".json.gz")).read_bytes()))
            ordered = hashlib.sha256()
            self.assertEqual(app.sha(app.encode(f["rows"])), f["ordinal_sha256"])
            for i, (item, h) in enumerate(zip(f["rows"], doc["holdings"], strict=True), 1):
                raw = item["raw"]
                self.assertEqual(raw["source_row"], i)
                self.assertEqual(raw["cusip"].upper(), h["cusip"].upper())
                self.assertEqual((raw["issuer_as_filed"], raw["class_as_filed"]), (h["issuer"], h["class"]))
                reasons[item["screen"]] += 1
                if item["screen"] != "eligible_before_revision_and_overlap":
                    self.assertIsNone(item["tuple_sha256"])
                    continue
                values = ["cusip:"+raw["cusip"].upper(), h["issuer"], "cik:"+doc["manager_cik"].zfill(10),
                          doc["manager_name"], format(Decimal(raw["shares"]), ".12f"),
                          format(Decimal(raw["value_xml"]), ".12f"), a, i, doc["filing_date"],
                          doc["source"], doc["report_date"]]
                self.assertEqual(app.sha(app.encode(values)), item["tuple_sha256"])
                ordered.update((json.dumps(values, ensure_ascii=False, separators=(",", ":"))+"\n").encode())
            self.assertEqual(ordered.hexdigest(), native[a]["position_sha256"])
        self.assertEqual(reasons, dict(eligible_before_revision_and_overlap=45591, ineligible_instrument=44,
                                       ineligible_quantity_or_value=37, unresolved_security_identifier=11))

    def test_roster(self):
        states = Counter()
        for f in self.reports.values():
            for row in f["rows"]:
                token = row["raw"]["other_manager"]
                role = row["role"]
                states[role["reference"]] += 1
                if role["reference"] == "resolved":
                    self.assertEqual(role["included_manager_ids"],
                                     ["cik:"+f["managers"][i.strip()]["declared_cik"].zfill(10)
                                      for i in token.split(",")])
                    self.assertNotIn(f["reporter_id"], role["included_manager_ids"])
                else:
                    self.assertFalse(role["included_manager_ids"])
        self.assertEqual(states, dict(resolved=13345, no_reference=29182, noncanonical_literal=2997,
                                      undeclared_sequence=96, missing_manager_cik=63))

    def test_no_partial_allocation(self):
        managers = {"2": {"manager_id": "cik:0000000002"}, "4": {"manager_id": None}}
        raw = dict(votes=["0", "0", "1"], shares="1", share_type="SH", option=None)
        for token, status in (("2,4", "missing_manager_cik"), ("2, 3", "undeclared_sequence"),
                              ("2,2", "noncanonical_literal"), ("2,", "noncanonical_literal"),
                              ("0", "noncanonical_literal"), ("NONE", "noncanonical_literal")):
            role = app.authority(dict(raw, other_manager=token), managers)
            self.assertEqual((role["reference"], role["included_manager_ids"]), (status, []))
        entry = "<otherManager2><sequenceNumber>2</sequenceNumber><otherManager><name>X</name></otherManager></otherManager2>"
        with self.assertRaisesRegex(ValueError, "sequence"):
            app.roster(ET.fromstring("<summary><otherManagers2Info>"+entry*2+"</otherManagers2Info></summary>"))

    def test_votes(self):
        counts = Counter()
        for f in self.reports.values():
            for item in f["rows"]:
                r, role = item["raw"], item["role"]
                if r["option"] or r["share_type"] != "SH":
                    self.assertIsNone(role["difference"])
                    expected = "instrument_review"
                else:
                    diff = sum(map(Decimal, r["votes"]))-Decimal(r["shares"])
                    self.assertEqual(Decimal(role["difference"]), diff)
                    expected = "equal" if not diff else "over" if diff > 0 else "under"
                    if diff:
                        self.assertIn("vote_reconciliation", f["holds"])
                        self.assertTrue(item["tuple_sha256"])
                self.assertEqual(role["vote_check"], expected)
                counts[expected] += 1
        self.assertEqual(counts, dict(equal=37925, instrument_review=51, under=7642, over=65))

    def test_distinct_clocks(self):
        self.assertEqual(sum(f["sec_accepted_at"][:10] < f["official_filed_on"]
                             for f in self.reports.values()), 6)
        for f in self.reports.values():
            self.assertIn("unit_review_open", f["holds"])
            self.assertEqual(f["portfolio_date"], "2026-09-30")
            for k in ("first_public_filed_on", "latest_public_update_on", "position_effective_date", "trade_date"):
                self.assertIsNone(f[k])
            self.assertTrue(f["submission_effective"])
            self.assertEqual(f["comparison"] is None, f["revision"] == "original")

    def test_chain(self):
        add, = [f["comparison"] for f in self.reports.values() if f["revision"] == "add"]
        self.assertEqual((add["original_rows"], add["nonoverlap"], add["acceptance"]), (1785, 806, None))
        revision, = [f["comparison"] for f in self.reports.values() if f["revision"] == "replace"]
        self.assertFalse(add["admitted"] or revision["admitted"])
        events = list(revision["historical_review_only"].values())
        self.assertEqual(Counter(e["status"] for e in events), dict(new=51, removed=26, unresolved=42))
        for k, n in (("prior", 69), ("current", 93)):
            self.assertEqual(sorted(i for e in events for i in e[k]), list(range(1, n+1)))
        for e in events:
            self.assertIsNone(e["trade_date"])
            self.assertIsNone(e["position_effective_date"])
            if e["prior"] and e["current"]:
                self.assertEqual((e["first_public_filed_on"], e["latest_public_update_on"]), (None, None))

    def test_fail_closed(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch)
            (path/"output107.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "output107.json"):
                app.build(path)
        with self.assertRaisesRegex(ValueError, "normalized Git blob"):
            app.normalized(ROOT, next(iter(self.reports)), "0"*40)


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)

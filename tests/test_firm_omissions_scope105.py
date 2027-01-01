"""Offline regression on restricted inputs. No release authority."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import firm_omissions_scope105 as firm


class Regression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = firm.build(ROOT)
        cls.env = firm.methods(ROOT)

    def test_receipt(self):
        j = self.result
        self.assertEqual(firm.sha(firm.encode(j)), "b898d82f2bc403a801464c01598ecb01a8e51587d295be2fe3f99092a4fc57ef")
        self.assertEqual((len(j["ledger"]), sum(j["rows"].values())), (277, 182825))
        self.assertEqual((j["approved"], j["admitted"], j["full_gap"]), (False, 0, None))
        self.assertEqual(j["counts"]["current_absent_if_same_states"], dict(original=146, add=1, replace=2))
        for key, row in j["ledger"].items():
            self.assertFalse(row["approved"])
            self.assertIsNone(row["trade_date"])
            self.assertIsNone(row["effective_date"])
            self.assertIsNone(row["in_full_gap"])
            self.assertEqual(row["rows"], sum(row["reasons"].values()))
            self.assertEqual(key in j["held"], row["portfolio"] == firm.PERIOD and not row["current_market"])
        for key, lines in j["held"].items():
            self.assertEqual(Counter(x[3] for x in lines), j["ledger"][key]["reasons"])
            self.assertEqual([x[0] for x in lines], list(range(1, len(lines)+1)))

    def test_revision(self):
        j = self.result
        self.assertEqual(j["statuses"]["scoped_ambiguous_order"], 37)
        self.assertEqual(j["statuses"]["overlap_chain_hold"], 8)
        self.assertEqual(j["rows"]["unresolved_chain"], 78)
        self.assertEqual(j["statuses"]["no_eligible_line"], 136)
        self.assertFalse(j["held"].keys() & j["clocked"].keys())

    def test_role_and_key_substitution(self):
        audit = json.loads(firm.read(ROOT, "audit.json"))
        old = firm.published(ROOT/"review.sqlite", audit)
        added = self.result["clocked"]
        market = dict(old, **added)
        with self.assertRaisesRegex(ValueError, "market transition"):
            firm.denominators(audit, old, old, added)
        a = next(k for k, v in old.items() if v[1] == "manager_role")
        old[a] = ("original", "superseded")
        with self.assertRaisesRegex(ValueError, "role gap"):
            firm.denominators(audit, old, market, added)

    def test_source_row_identity(self):
        a, clocks = next(iter(self.result["clocked"].items()))
        name = next(k for k in json.loads(firm.read(ROOT, "pins.json")) if k.endswith(a+".json.gz"))
        doc = json.loads(gzip.decompress((ROOT/name).read_bytes()))
        rows = list(self.env["position_rows"](doc, "firm"))
        reporter = self.result["ledger"][a]["reporter"]
        for change in [clocks[1], dict(clocks[0], trade_date=doc["filing_date"]),
                       dict(clocks[0], share_class=None)]:
            with self.assertRaises(ValueError):
                firm.check_original(rows, [change]+clocks[1:], reporter, doc)

    def test_partial_tree_cannot_resolve(self):
        with self.assertRaisesRegex(ValueError, "incomplete archive"):
            firm.complete(ROOT/"multi", self.env, json.loads(firm.read(ROOT, "audit.json")), {}, {}, {}, {})
        self.assertEqual(firm.tree_id({}), "4b825dc642cb6eb9a060e54bf8d69288fbee4904")


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)

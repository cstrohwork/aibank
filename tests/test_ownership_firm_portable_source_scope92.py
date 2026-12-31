from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_portable_source_scope92 as g


class Guard(unittest.TestCase):
    def test_issuer_is_veto_only(self):
        rows = [dict(selected=True, ordinal=j, issuer=name, title="Common")
                for j, name in enumerate(["Trust Holding Co", "Index ETF", "Abc ADR", "Bradric"])]
        self.assertEqual(g.instrument_conflicts(rows), [1, 2])

    def test_denials_accumulate(self):
        b = dict(conflicts=[3], recent=["a", "b"], targets=["k"], rows=[[None]*15+["x"]])
        self.assertEqual(g.holds({"voting"}, "a", b, Counter(k=1)),
                         ["excluded_security_dependency", "existing_clock", "filing_chain",
                          "generic_class_requires_review", "voting"])

    def test_inverse_refused(self):
        with self.assertRaisesRegex(ValueError, "portable successor"):
            g.reconcile(None, g.INVERSE, {})


@unittest.skipUnless(os.getenv("SOURCE92"), "retained private kit")
class Packet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ["SOURCE92"])
        receipt = json.loads(g.pinned(cls.folder/"receipt.json", g.RECEIPT))
        def read(name):
            return json.loads(g.pinned(cls.folder/name, receipt["files"][name]))
        cls.evidence = read("evidence.json")
        cls.routes = read("routes.json")
        cls.packets = read("packets.json")
        cls.a = "0001694886-26-000008"
        cls.packet = cls.packets[cls.a]
        cls.rid = cls.packet["reporter"]
        cls.before = {k: [[], [r[:11]+[None]*5 for r in cls.packet["rows"]
                                 if k in (r[0], r[2])], []]
                      for k in [cls.rid, *cls.packet["targets"]]}

    def test_denominator(self):
        self.assertEqual(len(self.packets), 141)
        self.assertEqual(len(self.routes), 629)
        self.assertEqual(len(self.evidence), 22042)
        self.assertEqual(len({tuple(v["key"]) for v in self.evidence}), 22042)
        self.assertEqual(sum(bool(v["reasons"]) for v in self.evidence), 21941)
        self.assertEqual(sum(bool(v["source_sha256"]) for v in self.evidence), 17701)
        self.assertEqual(sum(len(b["lines"]) for b in self.packets.values()), 18604)
        for x in self.evidence:
            self.assertFalse(x["admitted"])
            self.assertIsNone(x["latest_public_update_on"])
            self.assertIsNone(x["position_effective"])
            self.assertIsNone(x["trade_date"])
            self.assertEqual(x["first_public_filed_on"] is None, bool(x["reasons"]))
        for k, v in self.routes.items():
            self.assertFalse(v["approved"])
            self.assertEqual(v["candidate"] is not None, k in self.before)

    def test_class_and_date_veto(self):
        b = self.packets["0001903579-26-000005"]
        self.assertIn(1, b["conflicts"])
        self.assertEqual(b["reasons"], ["generic_class_requires_review"])
        self.assertEqual(b["report"]["accepted"], "2026-11-13T17:39:15-05:00")
        self.assertEqual(b["report"]["filed_as_of"], "2026-11-16")
        self.assertIn("filing_chain", self.packets["0001080166-26-000021"]["reasons"])

    def test_candidate(self):
        self.assertEqual(len(self.packet["lines"]), 101)
        self.assertTrue(all(not x["issues"] for x in self.packet["lines"]))
        self.assertEqual(sum(x["value"] for x in self.packet["lines"]), 425328122)
        result = g.reconcile(self.folder, g.BASE, self.before)
        self.assertEqual(len(result), 35)
        for k in self.packet["targets"]:
            row, = result[k]
            self.assertIn(row, result[self.rid])
            self.assertEqual(row[10:15], ["2026-09-30", None, "2026-11-10", None,
                                         "2026-11-10T07:23:52-05:00"])
            self.assertEqual(row[15], self.packet["raw"])

    def test_partial_or_wrong_order(self):
        for mutate in (lambda m: m.pop(self.packet["targets"][0]),
                       lambda m: m[self.rid][1].reverse(),
                       lambda m: m[self.rid].pop(),
                       lambda m: m[self.rid][0].extend(m[self.rid][1])):
            d = deepcopy(self.before)
            mutate(d)
            with self.assertRaises(ValueError):
                g.reconcile(self.folder, g.BASE, d)

    def test_drift(self):
        for i, val in ((4, "1"), (7, 1.0), (8, ""), (11, "original"), (12, "2026-11-10"),
                       (13, "2026-11-10"), (14, ""), (15, "0"*64)):
            d = deepcopy(self.before)
            d[self.rid][1][0][i] = val
            with self.assertRaises(ValueError):
                g.reconcile(self.folder, g.BASE, d)

    def test_amendment_quarantine(self):
        receipt = json.loads(g.pinned(self.folder/"receipt.json", g.RECEIPT))
        data = json.loads(g.pinned(self.folder/"delta.json", receipt["files"]["delta.json"]))
        x, y = data["original"], data["amendment"]
        self.assertEqual((x["table_rows"], x["table_value_literal"]), (87, 335432734))
        self.assertEqual((y["table_rows"], y["table_value_literal"]), (18, 53627079))
        self.assertEqual(y["accepted"], "2026-12-30T21:56:49-05:00")
        self.assertEqual(y["filed_as_of"], "2026-12-31")
        self.assertEqual(y["archive_day"], "2026-12-30")
        self.assertEqual(g.isolate(x, y)["current_replacements"], 0)
        for bad in (dict(y, portfolio_date=x["portfolio_date"]), dict(y, cik=""),
                    dict(y, date_conflict=False), dict(y, normalized=["unverified"])):
            with self.assertRaises(ValueError):
                g.isolate(x, bad)

    def test_additional_accession_veto(self):
        base = {g.ORIGINAL: dict(form="13F-HR")}
        new = {**base, g.NEW: dict(form="13F-HR/A")}
        self.assertEqual(g.delta(base, new), (1, 2))
        for other in (base, {**new, "a": dict(form="13F-NT")}, {**new, g.ORIGINAL: new[g.NEW]}):
            with self.assertRaises(ValueError):
                g.delta(base, other)

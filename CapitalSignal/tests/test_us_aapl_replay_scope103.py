from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import us_aapl_replay_scope103 as s

RECEIPT = ROOT/"validation/2026-12-31-us-aapl-replay-scope103.json"


class Pins(unittest.TestCase):
    def test_scope(self):
        r = json.loads(RECEIPT.read_bytes())
        self.assertEqual(r["review_arithmetic"]+r["unsupported"],r["denominator"])
        self.assertEqual(r["affected_rows"],6)
        self.assertFalse(r["approved"] or r["new_admissions"] or r["exportable"])
        self.assertEqual(r["control_sha256"],s.CONTROL)
        self.assertEqual(r["prior_receipt"],s.sha(
            (ROOT/"validation/2026-12-31-us-aapl-q4-scope102.json").read_bytes()))

    def test_no_caller_control(self):
        with self.assertRaisesRegex(ValueError,"digest"):
            s.replay(None,None,None,RECEIPT)


@unittest.skipUnless(os.getenv("KIT103"),"requires private packet and retained SQL")
class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["KIT103"])
        cls.db = Path(os.environ["SQL103"])
        cls.old = s.cache_pair(cls.root/"original",s.q.FACTS,s.q.FILED)
        cls.new = s.cache_pair(cls.root/"cache",s.NEW_FACTS,s.NEW_FILED)
        cls.controls = s.read(cls.root/"control.json",s.CONTROL)

    def test_exact_replay(self):
        rebuilt = s.replay(self.db,self.root/"original",self.root/"cache",self.root/"control.json")
        self.assertEqual(s.line(rebuilt["receipt"]),RECEIPT.read_bytes())
        for k,v in rebuilt.items():
            self.assertEqual(s.line(v),(self.root/"final"/(k+".json")).read_bytes())
        self.assertEqual(len(rebuilt["ledger"]),45)
        self.assertEqual(len({tuple(p["key"]) for p in rebuilt["proofs"]}),39)
        links = [x for p in rebuilt["proofs"] for x in p["links"]]
        self.assertEqual(len(links),188)
        for link in links:
            fact = rebuilt["facts"][link["fact"]]
            self.assertEqual(link["filed"],fact["filed"])
            self.assertEqual(link["accession"],fact["accession"])
            if link["cell"] is not None:
                self.assertEqual(rebuilt["statement_cells"][link["cell"]]["fact_sha256"],link["fact"])
            else:
                self.assertEqual(fact["accession"],"0000320193-26-000013")
                self.assertEqual(fact["end_date"],"2026-03-28")
                self.assertIn(fact["metric"],s.q.CASH)

    def test_filing_drift(self):
        for key in ("source_url","title","rows"):
            bad = deepcopy(self.new)
            bad[1]["periods"]["quarterly"]["statements"]["cash_flow"][key] = None
            with self.assertRaisesRegex(ValueError,"content drift"):
                s.compare_cache(self.old,bad)

    def test_upstream_drift(self):
        for key in ("source_sha256","fields"):
            bad = deepcopy(self.new)
            bad[0][key] = None
            with self.assertRaisesRegex(ValueError,"content drift"):
                s.compare_cache(self.old,bad)
        with self.assertRaisesRegex(ValueError,"stale"):
            s.compare_cache(self.new,self.old)

    def test_wrong_generation(self):
        with self.assertRaisesRegex(ValueError,"generation"):
            s.replay(RECEIPT,self.root/"original",self.root/"cache",self.root/"control.json")

    def test_cash_gap(self):
        row = next(r for r in self.controls["controls"].values() if r["metric"]=="free_cash_flow"
                   and r["calculation"]=="qoq")
        cells = {x["fact_sha256"]:i for i,x in enumerate(json.loads(
            (self.root/"final/statement_cells.json").read_bytes()))}
        ops = self.controls["inputs"]
        outcome = s.audit_row(row,ops,cells)
        self.assertEqual(sum(x["reason"] is not None for x in outcome["links"]),2)
        for broken in (dict(row,unit="USD"),dict(row,value=0),dict(row,input_ids=row["input_ids"]*2)):
            with self.assertRaises(ValueError):
                s.audit_row(broken,ops,cells)
        with self.assertRaisesRegex(ValueError,"unexplained"):
            s.audit_row(row,ops,{})

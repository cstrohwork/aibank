from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import us_aapl_q4_scope102 as s

RECEIPT = ROOT/"validation/2026-12-31-us-aapl-q4-scope102.json"


class Contract(unittest.TestCase):
    def test_coverage(self):
        m = json.loads(RECEIPT.read_bytes())
        self.assertEqual(m["upstream_keys"], m["null_decisions"])
        self.assertEqual(m["prior_controls"] + m["derived_review_only"] + m["unsupported"], 45)
        self.assertEqual(m["statement_cells"], 36)
        self.assertEqual(m["policy"], s.POLICY)
        self.assertFalse(m["approved"] or m["exportable"])

    def test_intervals(self):
        self.assertEqual(s.interval(2026,4,True), ("2026-06-28","2026-09-26"))
        self.assertEqual(s.interval(2026,3,True), ("2026-03-29","2026-06-27"))
        self.assertEqual(s.interval(2025,4,True), ("2025-06-29","2025-09-27"))

    def test_forbidden_subtraction(self):
        for n in ("eps_diluted","ebitda","gross_margin","weighted_average_shares"):
            with self.assertRaisesRegex(ValueError, "unsupported flow"):
                s.operand({},n,2026,4)

    def test_untrusted_sql(self):
        with self.assertRaisesRegex(ValueError, "generation"):
            s.sources(RECEIPT,None,{"sha256":s.FACTS})


@unittest.skipUnless(os.getenv("AAPL102_SQL"), "requires retained private inputs")
class Retained(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.args = tuple(Path(os.environ["AAPL102_"+key]) for key in ("SQL","CACHE","PACK","POLICY"))
        db,cache,pack,policy = cls.args
        m = s.read(policy/"receipt.json",s.POLICY)
        p = s.read(pack/"receipt.json",s.g.PACK)
        cls.rows,cls.doc = s.sources(db,cache,m["generation"])
        cls.points = s.reconcile(cls.rows)
        cls.decisions = s.read(policy/"decisions.json",m["files"]["decisions.json"])
        cls.reviews = s.read(policy/"review.json",m["files"]["review.json"])
        cls.prior = s.read(pack/"operands.json",p["files"]["operands.json"])

    def test_source_changes(self):
        for field,new in (("unit","shares"),("filed","2026-12-28"),("accession",""),
                          ("start_date","2024-09-28"),("tag","other"),("form","10-Q/A")):
            rows = deepcopy(self.rows)
            rows[0][field] = new
            with self.subTest(field=field), self.assertRaises(ValueError):
                s.reconcile(rows)
        for rows in (self.rows[1:], self.rows+self.rows[:1]):
            with self.assertRaisesRegex(ValueError,"vintage count"):
                s.reconcile(rows)

    def test_original_and_quarter_ties(self):
        for fy,reason in [(2025,"comparative drift"),(2026,"interim footing")]:
            rows = deepcopy(self.rows)
            next(r for r in rows if r["metric"] == "revenue" and r["fiscal_year"] == fy and
                 r["start_date"] == s.START[fy] and r["fiscal_period"] == "Q3")["value"] += 1
            with self.assertRaisesRegex(ValueError,reason):
                s.reconcile(rows)

    def test_wrong_display(self):
        for table,i,j in [("income_statement",2,1),("income_statement",4,0),
                          ("income_statement",1,0),("cash_flow",0,1),("cash_flow",22,2)]:
            doc = deepcopy(self.doc)
            cell = doc["periods"]["quarterly"]["statements"][table]["rows"][i][j]
            cell["text"] = cell["text"].strip("()") if i == 22 else "changed"
            with self.subTest(table=table,i=i,j=j), self.assertRaises(ValueError):
                s.corroborate(self.points,doc)

    def test_denial_integrity(self):
        for field,new in [("exportable",True),("value",0),("slot",0)]:
            d = deepcopy(self.decisions)
            next(x for x in d if x["key"][:4] == [s.CIK,"quarterly",s.END,"revenue"])[field] = new
            with self.assertRaises(ValueError):
                s.prepare(self.points,d,self.reviews,self.prior)

    def test_replay_and_lineage(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"new"
            s.build(*self.args,out)
            self.assertEqual((out/"receipt.json").read_bytes(), RECEIPT.read_bytes())
            data = {Path(k).stem:s.read(out/k,v)
                    for k,v in json.loads(RECEIPT.read_bytes())["files"].items()}
            self.assertEqual([x["upstream"] for x in data["ledger"]],
                [d for d in self.decisions if d["key"][:3] == [s.CIK,"quarterly",s.END]])
            self.assertTrue(all(not x["exportable"] and x["value"] is None for x in data["ledger"]))
            items = data["restricted"]
            amounts = {}
            for entry in data["ledger"]:
                if entry["candidate_index"] is None:
                    continue
                item = items[entry["candidate_index"]]
                self.assertFalse(item["approved"] or item["exportable"] or item["discrete_reported"])
                r = item["row"]
                self.assertEqual([r[k] for k in s.g.FIELDS],entry["upstream"]["key"])
                amounts[r["metric"],r["calculation"]] = r["value"]
                for oid in r["input_ids"]:
                    obj = data["operands"][oid]
                    self.assertEqual(s.sha(s.line(obj)[:-1]),oid)
                    for p in obj["payload"]["inputs"]:
                        self.assertEqual(data["facts"][s.sha(s.line(p))],p)
            self.assertEqual(len(amounts),27)
            self.assertEqual(amounts["revenue","actual"],114477000000)
            self.assertEqual(amounts["revenue","yoy"],114477/102466-1)
            self.assertEqual(amounts["revenue","qoq"],114477/109417-1)
            self.assertEqual(amounts["fcf_margin","actual"],25859/114477)
            self.assertEqual(amounts["gross_margin","qoq"],100*(54820/114477-54770/109417))
            with self.assertRaises(FileExistsError):
                s.build(*self.args,out)

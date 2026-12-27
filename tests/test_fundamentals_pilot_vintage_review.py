"""Exact-pilot optional retained fixture integration + fail-closed mutations."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_fundamentals_pilot_vintage_review as m

class ExactPilotVintageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=os.environ.get("CS227_PILOT_REVIEW_FIXTURE")
        if not root:
            raise unittest.SkipTest("exact retained pilot fixture path not set")
        root=Path(root)
        cls.path=root/"retro/pilot-strict.json"
        cls.cache=root/"cache/retro/pilot-strict"
        cls.scripts=Path(__file__).resolve().parents[1]/"scripts"
        cls.doc=json.loads(cls.path.read_bytes())
    def mutate(self,change,pattern):
        doc=copy.deepcopy(self.doc);change(doc)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"bad.json";p.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError,pattern):
                m.review(p,self.cache,self.scripts)
    def mutate_evidence(self,doc,kind,change,when=lambda e:True):
        old=next(h for h,e in doc["evidence"].items() if e["kind"]==kind and when(e))
        e=doc["evidence"].pop(old);change(e["payload"]);new=m.evidence_digest(e)
        doc["evidence"][new]=e
        for row in doc["rows"]:row["input_ids"]=[new if x==old else x for x in row["input_ids"]]
    def test_exact_pilot_replay(self):
        r=m.review(self.path,self.cache,self.scripts)
        self.assertEqual(r,m.review(self.path,self.cache,self.scripts))
        self.assertEqual((r["slots"],r["available"],r["generator_holds"]),(608,312,296))
        self.assertEqual(r["exact_evidence_counts"]["market_eps_exact_tuples"],4)
        self.assertEqual(r["exact_evidence_counts"]["filed_table_rows"],1)
        self.assertEqual(r["distinct_vintage_only_or_overlapping_holds"],4)
        self.assertEqual(r["distinct_specialized_only_holds"],4)
    def test_exact_source_pin(self):
        self.mutate(lambda d:d["source_pins"]["0000064040"]["filed_statements"].update(git_blob="0"*40),"source pin")
    def test_rehashed_companyfacts_tuple(self):
        self.mutate(lambda d:self.mutate_evidence(d,"normalized_observation",lambda p:p["inputs"][0].update(value=123456789012345),lambda e:e["payload"]["method"]=="reported"),"input not in exact")
    def test_rehashed_filed_cell(self):
        self.mutate(lambda d:self.mutate_evidence(d,"normalized_observation",lambda p:p["inputs"][0].update(reported_text="(196)"),lambda e:e["payload"]["method"]=="filed_annual_cash_flow_row"),"exact displayed row")
    def test_rehashed_filed_duration(self):
        self.mutate(lambda d:self.mutate_evidence(d,"normalized_observation",lambda p:p["inputs"][0]["duration_basis"].update(tag="not_revenue"),lambda e:e["payload"]["method"]=="filed_annual_cash_flow_row"),"duration basis")
    def test_rehashed_market_catalogue(self):
        self.mutate(lambda d:self.mutate_evidence(d,"reviewed_retrospective_market_input",lambda p:p["market"].update(close_price=1234567)),"market catalogue observation")
    def test_rehashed_future_filing(self):
        self.mutate(lambda d:self.mutate_evidence(d,"normalized_observation",lambda p:p["inputs"][0].update(filed="2027-01-01"),lambda e:e["payload"]["method"]=="reported"),"input chronology")

if __name__=="__main__":unittest.main()

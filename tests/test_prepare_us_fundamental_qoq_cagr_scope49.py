"""Synthetic regression-only boundary fixtures; real source replay is separate."""
import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_qoq_cagr_scope49 as m

class Scope49BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.cik=m.SCOPE[0]; self.ev={}
        self.rows=[dict(cik=self.cik,period_type="annual",period_end="2026-04-30",calculation="cagr_3y",metric=f"metric{i}",currency="USD",as_of=m.ASOF,formula_version=m.cagr.VERSION,canonical_admitted=False,canonical_eligible=False,original_filing_authentication="pending",input_ids=[],status="fixture_hold",value=None,unit=None) for i in range(34)]
        self.old={"rows":[dict(cik=self.cik,period_type="annual",period_end="2026-04-30",calculation="yoy",metric=f"metric{i}",status="held",input_ids=[]) for i in range(10)]}
        self.alias=[dict(cik=self.cik,metric=r["metric"],calculation="cagr_1y",value=None,canonical_admitted=False,source_row_sha256=m.core.sha(r)) for r in self.old["rows"]]
    def check(self):
        m.check_slots(self.rows,self.alias,self.old,self.cik,self.ev)
    def test_valid_held_rows(self):self.check()
    def test_duplicate_metric_slot(self):
        self.rows[-1]=copy.deepcopy(self.rows[0])
        with self.assertRaises(ValueError):self.check()
    def test_collision_existing_metric(self):
        self.old["rows"].append(copy.deepcopy(self.rows[0]))
        with self.assertRaises(ValueError):self.check()
    def test_hold_numeric_leak(self):
        self.rows[0]["value"]=0
        with self.assertRaises(ValueError):self.check()
    def test_available_requires_finite(self):
        self.rows[0].update(status="available",value=float("inf"),unit="ratio")
        with self.assertRaises(ValueError):self.check()
    def test_pending_not_canonical(self):
        self.rows[0]["canonical_eligible"]=True
        with self.assertRaises(ValueError):self.check()
    def test_missing_evidence(self):
        self.rows[0]["input_ids"]=["missing"]
        with self.assertRaises(ValueError):self.check()
    def test_alias_no_numeric_copy(self):
        self.alias[0]["value"]=0
        with self.assertRaises(ValueError):self.check()
    def test_alias_source_drift(self):
        self.alias[0]["source_row_sha256"]="not-source-row"
        with self.assertRaises(ValueError):self.check()
    def test_evidence_id_deduplicate_and_tamper(self):
        payload={"payload":{"inputs":[]}}
        k=m.core.sha(payload)
        m.merge_evidence(self.ev,{k:payload});m.merge_evidence(self.ev,{k:copy.deepcopy(payload)})
        self.assertEqual(len(self.ev),1)
        with self.assertRaises(ValueError):m.merge_evidence(self.ev,{k:{"payload":{"inputs":[1]}}})
    def test_formula_version_drift(self):
        self.rows[0]["formula_version"]="pretend"
        with self.assertRaises(ValueError):self.check()

if __name__=="__main__":unittest.main()

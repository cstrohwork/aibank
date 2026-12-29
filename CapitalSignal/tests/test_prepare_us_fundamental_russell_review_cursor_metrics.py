"""Regression tests for #227 review-cursor packaging; fixtures are not evidence."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_russell_review_cursor_metrics as prep
import prepare_us_fundamental_same_filing_yoy as yoy
import prepare_us_fundamental_ttm_bridge_290_309 as ttm


class Invariants(unittest.TestCase):
    def setUp(self):
        self.cik=prep.SCOPE[0]
        self.ev={}
        self.rows=[]
        for frequency,metrics,calc in (
            ("annual",yoy.METRICS,"yoy"),("quarterly",yoy.METRICS,"yoy"),("ttm",ttm.METRICS,"actual")):
            for m in metrics:
                self.rows.append(dict(cik=self.cik,period_type=frequency,metric=m,calculation=calc,
                                      currency="USD",status="held_reason",value=None,input_ids=[]))

    def verify(self):
        prep.verify_rows(self.rows,self.ev,self.cik)

    def test_all_explicit_held_slots(self):
        self.verify()

    def test_duplicate_slot_rejected(self):
        self.rows[1]=copy.deepcopy(self.rows[0])
        with self.assertRaisesRegex(ValueError,"slot conservation"):
            self.verify()

    def test_held_value_rejected(self):
        self.rows[0]["value"]=0
        with self.assertRaisesRegex(ValueError,"held measure"):
            self.verify()

    def test_unwitnessed_source_rejected(self):
        self.rows[0]["input_ids"]=["not-a-hash"]
        with self.assertRaisesRegex(ValueError,"orphan witness"):
            self.verify()

    def test_witness_tampering_rejected(self):
        key=yoy.evidence_id(self.ev,"fixture",{"value":1})
        self.rows[0]["input_ids"]=[key]
        self.ev[key]["payload"]["value"]=2
        with self.assertRaisesRegex(ValueError,"evidence hash"):
            self.verify()

    def test_available_period_and_witness_must_match(self):
        key=yoy.evidence_id(self.ev,"fixture",{"value":1})
        self.rows[0].update(status="available",value=0.1,input_ids=[key],
                            start_date="2025-01-01",end_date="2025-12-31",period_end="2025-12-31")
        self.verify()
        self.rows[0]["period_end"]="2026-01-01"
        with self.assertRaisesRegex(ValueError,"available measure"):
            self.verify()

    def test_scope_and_receipt_pin_mismatch(self):
        self.assertEqual(len(set(prep.SCOPE)),18)
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            p=Path(d)
            (p/(prep.RECEIPT_PREFIX+"369-392-receipt.json")).write_text("{}")
            with self.assertRaisesRegex(ValueError,"receipt mismatch"):
                prep.read_scope(p)


if __name__=="__main__":
    unittest.main()

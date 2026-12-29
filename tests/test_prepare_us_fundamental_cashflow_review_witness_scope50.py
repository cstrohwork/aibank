"""Synthetic regressions for scope50's exact held/available conservation gate."""
import copy, sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_cashflow_review_witness_scope50 as m

class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.cik=m.SCOPE[0]
        self.pin={"bytes":123,"sha256":"prior","git_blob":"prior"}
        self.ev={"synthetic":1}
        self.eid=m.core.sha(self.ev)
        self.old=[dict(cik=self.cik,period_type=p,metric=k,status="held",value=None,input_ids=[]) for p,k in m.TARGETS]
        self.old[0].update(status="available",value=1.25,input_ids=[self.eid])
        self.prior={"rows":self.old,"evidence":{self.eid:self.ev}}
        self.skip=[dict(period_type=self.old[0]["period_type"],metric=self.old[0]["metric"],prior_status="available")]
        self.rows=[dict(x,review_candidate=dict(status="held",value=None,reason="synthetic_fixture",canonical_eligible=False,independent_review="pending")) for x in self.old[1:]]
    def verify(self):
        with patch.object(m.old48,"verify_and_annotate",return_value=(0,0)):
            return m.verify_slots(self.cik,self.rows,self.skip,self.prior,{}, {},self.pin)
    def test_exact_slot_and_prior_available_pin(self):
        prior=copy.deepcopy(self.prior)
        _,_,pins=self.verify()
        self.assertEqual(self.prior,prior)
        self.assertEqual(pins[0]["prior_row_sha256"],m.core.sha(self.old[0]))
        self.assertEqual(pins[0]["prior_input_ids"],[self.eid])
        self.assertTrue(all(r["review_candidate"]["package_version"]==m.VERSION for r in self.rows))
    def test_missing_slot_rejected(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError,"slot conservation"):self.verify()
    def test_duplicate_slot_rejected(self):
        self.rows[-1]=copy.deepcopy(self.rows[-2])
        with self.assertRaisesRegex(ValueError,"slot conservation"):self.verify()
    def test_nonavailable_skip_rejected(self):
        self.old[0].update(status="held",value=None)
        with self.assertRaisesRegex(ValueError,"available slot"):self.verify()
    def test_corrupt_available_evidence_rejected(self):
        self.prior["evidence"][self.eid]={"synthetic":2}
        with self.assertRaisesRegex(ValueError,"evidence pin"):self.verify()
    def test_candidate_not_canonical(self):
        self.rows[0]["review_candidate"]["canonical_eligible"]=True
        with self.assertRaisesRegex(ValueError,"review status gate"):self.verify()
    def test_rank_order_exact_and_disjoint(self):
        rec={"review_prioritization":{"candidate_order":[{"cik":"unscoped"}]*112+[{"cik":c} for c in m.SCOPE]}}
        m.verify_rank(rec)
        rec["review_prioritization"]["candidate_order"][112:114]=reversed(rec["review_prioritization"]["candidate_order"][112:114])
        with self.assertRaisesRegex(ValueError,"rank nonoverlap"):m.verify_rank(rec)

if __name__=="__main__":unittest.main()

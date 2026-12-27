import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import prepare_fundamentals_annual_actual_vintage_review as m

def fact(val,acc,filed="2026-02-01",**kw):
    f={"taxonomy":"us-gaap","tag":"Revenue","unit":"USD","form":"10-K","fp":"FY",
       "start":"2025-01-01","end":"2025-12-31","filed":filed,"accn":acc,"val":val}
    f.update(kw); return f

def selected(f):
    return {"metric":"revenue","taxonomy":f["taxonomy"],"tag":f["tag"],"unit":f["unit"],
            "cik":"0000000001","start_date":f["start"],"end_date":f["end"],
            "filed":f["filed"],"accession":f["accn"],"form":f["form"],"value":f["val"]}

def evidence(p):
    return {"x":{"kind":"normalized_observation","payload":{"inputs":[p]}}}

def row(**kw):
    r={"cik":"0000000001","period_type":"annual","period_end":"2025-12-31","metric":"revenue",
       "calculation":"actual","as_of":"2026-12-27","formula_version":"v","status":"available","input_ids":["x"]}
    r.update(kw); return r

class AnnualActualReviewTests(unittest.TestCase):
    def setUp(self):
        self.a=fact(100,"a"); self.b=fact(110,"b","2026-03-01")
        self.raw={"fields":{"revenue":[self.a,self.b]}}
        self.w=m.actual_witnesses(self.raw,"2026-12-27"); self.ids={k:"w" for k in self.w}
    def test_actual_and_ttm_are_flagged(self):
        self.assertEqual(len(self.w),1)
        for kind in ("annual","ttm"):
            k=m.actual_matches(row(period_type=kind),evidence(selected(self.a)),self.w,self.ids)
            self.assertEqual(k[0]["selected_input"]["value"],100)
            self.assertEqual(k[0]["witness_id"],"w")
    def test_single_accession_future_invalid_chronology_and_currency(self):
        for b in (fact(110,"a"),fact(110,"b","2027-01-01"),fact(110,"b","2025-01-02"),fact(110,"b",unit="EUR")):
            self.assertEqual(m.actual_witnesses({"fields":{"revenue":[self.a,b]}},"2026-12-27"),{})
    def test_same_values_no_conflict(self):
        self.assertEqual(m.actual_witnesses({"fields":{"revenue":[self.a,fact(100,"b")]}},"2026-12-27"),{})
    def test_comparisons_and_nonavailable_not_recounted(self):
        for r in (row(calculation="yoy"),row(status="missing_component")):
            self.assertEqual(m.actual_matches(r,evidence(selected(self.a)),self.w,self.ids),[])
    def test_other_context_not_matched(self):
        self.assertEqual(m.actual_matches(row(),evidence(selected(fact(100,"a",tag="Other"))),self.w,self.ids),[])
    def test_cross_issuer_rejected(self):
        p=selected(self.a);p["cik"]="0000000002"
        with self.assertRaisesRegex(ValueError,"cross-issuer"):
            m.actual_matches(row(),evidence(p),self.w,self.ids)
    def test_exact_selected_comparative_marked_not_one_of_FY(self):
        p=selected(fact(100,"c",form="10-Q"))
        self.assertTrue(m.actual_matches(row(),evidence(p),self.w,self.ids)[0]["selected_input"]["not_one_of_retained_fy_observations"])

if __name__=="__main__":
    unittest.main()

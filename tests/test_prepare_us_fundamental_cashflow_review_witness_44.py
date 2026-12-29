"""Pure regressions plus optional exact retained-cache integration checks."""
import copy
import gzip
import json
import os
from pathlib import Path
import tempfile
import unittest

import prepare_us_fundamental_cashflow_review_witness_44 as w

def fact(value=10,accn="0000000123-26-000001",fp="Q2",fy=2026,form="10-Q",frame=""):
    return dict(start="2026-01-01",end="2026-06-30",val=value,accn=accn,fy=fy,fp=fp,
                form=form,filed="2026-08-01",taxonomy="us-gaap",tag="Revenue",unit="USD",frame=frame)

class PureTests(unittest.TestCase):
    def test_pick_equal_frames(self):
        self.assertEqual(w.pick([fact(frame="CY2026Q2"),fact()],"period")["frame"],"")
    def test_pick_ambiguity(self):
        with self.assertRaisesRegex(w.Hold,"period_ambiguous"):w.pick([fact(),fact(11)],"period")
    def test_pick_filing_ambiguity(self):
        with self.assertRaisesRegex(w.Hold,"period_filing_ambiguous"):
            w.pick([fact(),fact(accn="0000000123-26-000002")],"period",True)
    def test_original_filing_context(self):
        f=fact()
        self.assertEqual(w.original_revenue([fact(form="10-Q/A"),fact(fy=2025),f],2026,"Q2",
            "2026-01-01","2026-06-30","preceding","2026-06-30","2026-09-01"),f)
        with self.assertRaisesRegex(w.Hold,"preceding_missing"):
            w.original_revenue([f],2026,"Q2","2026-01-01","2026-06-30","preceding","2026-06-30","2026-08-01")
    def test_vintage_conflict_witness(self):
        captured=[]
        with self.assertRaisesRegex(w.Hold,"metric_vintage_conflict"):
            w.no_vintage_conflict([fact(),fact(11)],fact(),"metric",captured.append)
        self.assertEqual([x["val"] for x in captured],[11])
    def test_same_filing_comparative_missing(self):
        with self.assertRaisesRegex(w.Hold,"comparative_missing"):
            w.fact_in_filing([fact(accn="0000000123-26-000002")],fact(),"2026-01-01","2026-06-30","comparative")
    def test_growth(self):
        self.assertEqual(w.growth(12,10),12/10-1)
        self.assertEqual(w.growth(0,10),-1)
        for args,reason in [((4,0),"zero_growth_base"),((4,-1),"sign_change_growth_basis"),
                            ((-4,1),"sign_change_growth_basis"),((-4,-1),"negative_growth_basis")]:
            with self.subTest(args=args),self.assertRaisesRegex(w.Hold,reason):w.growth(*args)
    def test_fcf_period_and_vintage(self):
        a=dict(ttm_start="2025-10-01",ttm_end="2026-09-30",facts={"x":fact()},ttm=5)
        b=dict(ttm_start=a["ttm_start"],ttm_end=a["ttm_end"],facts={"x":fact()},ttm=9)
        self.assertEqual(w.linked_fcf(a,b),-4)
        b["facts"]["x"]["accn"]="0000000123-26-000002"
        with self.assertRaisesRegex(w.Hold,"fcf_vintage_mismatch"):w.linked_fcf(a,b)
        b["ttm_start"]="2025-09-30"
        with self.assertRaisesRegex(w.Hold,"fcf_period_mismatch"):w.linked_fcf(a,b)

@unittest.skipUnless(os.environ.get("CS_WITNESS_INPUT_ROOT"),"exact retained source paths not provided")
class ActualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(os.environ["CS_WITNESS_INPUT_ROOT"])
        cls.rec=json.loads((cls.root/"results"/(w.cursor.PREFIX+"receipt.json")).read_bytes())
        cls.cik=w.SCOPE[0]
        a=next(x for x in cls.rec["issuer_review_roster"] if x["cik"]==cls.cik)
        cls.u=json.loads((cls.root/"statements"/a["source"]["statement_cohort"]).read_bytes())["issuers"][cls.cik]
        cls.raw=json.loads(gzip.decompress((cls.root/"cache"/(cls.cik+".json.gz")).read_bytes()))
        cls.prior=json.loads((cls.root/"results"/a["panel"]).read_bytes())
    def test_real_row_gate_and_sign(self):
        rows,ev,skip=w.issuer(self.cik,self.u,self.raw,self.prior["rows"],self.prior["evidence"])
        self.assertEqual((len(rows),len(skip)),(7,0))
        w.verify_rows(self.cik,rows,ev,self.raw)
        before={(x["period_type"],x["metric"]):x for x in self.prior["rows"] if x["cik"]==self.cik}
        for row in rows:
            self.assertEqual({k:v for k,v in row.items() if k!="review_candidate"},before[row["period_type"],row["metric"]])
        rr={(r["period_type"],r["metric"]):r["review_candidate"] for r in rows}
        self.assertEqual(rr["quarterly","operating_cash_flow"]["reason"],"sign_change_growth_basis")
        self.assertEqual(rr["ttm","free_cash_flow"]["value"],-19272000)
        self.assertEqual(rr["ttm","free_cash_flow"]["economic_sign"],"negative")
        self.assertEqual(sum(x["status"]=="cache_corroborated_pending_original_review" for x in rr.values()),6)
    def test_changed_prior_comparative_rejected(self):
        raw=copy.deepcopy(self.raw)
        anchors=w.get_anchors(self.cik,self.u,raw,lambda m,f:None)
        fact=next(f for f in raw["fields"]["operating_cash_flow"] if f["accn"]==anchors["current"]["accn"] and f["start"]==anchors["prior_start"])
        fact["val"]+=1
        with self.assertRaisesRegex(w.Hold,"vintage_conflict|changed"):
            w.cash_operands(self.cik,self.u,raw,"operating_cash_flow",anchors,lambda m,f:None)
    def test_missing_preceding_cashflow_rejected(self):
        raw=copy.deepcopy(self.raw)
        anchors=w.get_anchors(self.cik,self.u,raw,lambda m,f:None)
        raw["fields"]["operating_cash_flow"]=[f for f in raw["fields"]["operating_cash_flow"] if f["accn"]!=anchors["current_previous"]["accn"]]
        with self.assertRaisesRegex(w.Hold,"current_preceding_ytd_missing"):
            w.cash_operands(self.cik,self.u,raw,"operating_cash_flow",anchors,lambda m,f:None)
    def test_raw_recomputation_tamper_fails(self):
        rows,ev,_=w.issuer(self.cik,self.u,self.raw,self.prior["rows"],self.prior["evidence"])
        row=next(r for r in rows if r["review_candidate"]["status"]=="cache_corroborated_pending_original_review")
        row["review_candidate"]["operands"]["current_discrete"]+=1
        with self.assertRaisesRegex(ValueError,"raw quarterly recomputation"):w.verify_rows(self.cik,rows,ev,self.raw)
    def test_full_reproducibility_and_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/"a",Path(d)/"b"
            args=(self.root/"statements",self.root/"cache",self.root/"results")
            p=w.build(*args,a);q=w.build(*args,b)
            self.assertEqual(p,q)
            self.assertEqual({x.name:x.read_bytes() for x in a.iterdir()},{x.name:x.read_bytes() for x in b.iterdir()})
            r=json.loads((a/p["path"]).read_bytes())
            self.assertEqual(r["bounded_slot_denominator"],105)
            self.assertEqual(r["reviewer_status_counts"],{"cache_corroborated_pending_original_review":81,"held":20})
            self.assertEqual(len(r["preexisting_available_skipped"]),4)
            self.assertEqual(r["canonical_admitted"],0)
            with self.assertRaisesRegex(ValueError,"output exists"):w.build(*args,a)

if __name__=="__main__":unittest.main()

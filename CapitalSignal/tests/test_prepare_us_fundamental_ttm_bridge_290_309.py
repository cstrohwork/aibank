import json,os,unittest
from pathlib import Path
import prepare_us_fundamental_ttm_bridge_290_309 as m

def f(start,end,val,accn,fy,fp,form,filed,tag="Revenues"):
    return dict(start=start,end=end,val=val,accn=accn,fy=fy,fp=fp,form=form,filed=filed,taxonomy="us-gaap",tag=tag,unit="USD",frame="")

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.a=f("2025-01-01","2025-12-31",100,"0000000001-26-000001",2025,"FY","10-K","2026-02-15")
        self.q=f("2026-07-01","2026-09-30",40,"0000000001-26-000002",2026,"Q3","10-Q","2026-10-25")
        self.c=dict(self.q,start="2026-01-01",val=108)
        self.p=dict(self.q,start="2025-01-01",end="2025-09-30",val=78)
        self.o=dict(self.p,accn="0000000001-25-000002",fy=2025,filed="2025-10-25")
        self.fs=[self.a,self.q,self.c,self.p,self.o]
        self.anchor,reason=m.anchors(self.a,self.q);self.assertIsNone(reason)
    def test_exact_bridge(self):
        x,h=m.bridge("revenue",self.a,self.fs,self.anchor)
        self.assertIsNone(h);self.assertEqual((x["value"],x["start_date"],x["end_date"]),(130,"2025-10-01","2026-09-30"))
        self.assertEqual(x["operands"],[self.a,self.c,self.p,self.o])
    def test_changed_comparative_is_held_and_witnessed(self):
        self.o["val"]=77
        x,h=m.bridge("revenue",self.a,self.fs,self.anchor)
        self.assertEqual(h,"prior_comparative_value_changed");self.assertEqual(x["operands"][-1]["val"],77)
    def test_missing_or_wrong_prior_context(self):
        for attr,v in (("tag","OtherRevenue"),("unit","EUR"),("filed","2026-03-15"),("fp","Q2"),("fy",2024),("start","2025-02-01")):
            with self.subTest(attr=attr):
                x,h=m.bridge("revenue",self.a,self.fs[:-1]+[dict(self.o,**{attr:v})],self.anchor)
                self.assertEqual(h,"prior_original_ytd_missing")
    def test_wrong_current_accession_held(self):
        self.c["accn"]="0000000001-26-000003"
        self.assertEqual(m.bridge("revenue",self.a,self.fs,self.anchor)[1],"current_ytd_missing")
    def test_conflicting_same_filing_current(self):
        self.assertEqual(m.bridge("revenue",self.a,self.fs+[dict(self.c,val=500)],self.anchor)[1],"current_ytd_ambiguous")
    def test_annual_conflict(self):
        later=dict(self.a,val=110,accn="0000000001-26-000004",filed="2026-03-01")
        self.assertEqual(m.bridge("revenue",self.a,self.fs+[later],self.anchor)[1],"annual_vintage_conflict")
    def test_nonmatching_fiscal(self):
        self.assertEqual(m.anchors(self.a,dict(self.q,fy=2027))[1],"anchor_fiscal_or_concept_change")
        self.assertEqual(m.anchors(self.a,dict(self.q,start="2025-07-01"))[1],"noncontiguous_fiscal_annual_interim")
    def test_negative_capex_held_but_negative_flow_actual(self):
        fs=[dict(x,val=-x["val"]) for x in self.fs]
        anc,_=m.anchors(fs[0],fs[1])
        self.assertEqual(m.bridge("capital_expenditure",fs[0],fs,anc)[1],"capex_sign_or_scope")
        self.assertEqual(m.bridge("operating_cash_flow",fs[0],fs,anc)[0]["value"],-130)
    def test_actual_rows_recompute(self):
        out=Path(os.environ.get("CS227_TTM_ARTIFACT_DIR",str(Path(__file__).resolve().parents[1]/"validation")))
        if not (out/"2026-12-28-us-ttm-bridge-290-309-receipt.json").exists():self.skipTest("actual output directory not supplied")
        files=sorted(out.glob("*-3[0-9][0-9].json"))+sorted(out.glob("*-29[0-9].json"))
        self.assertEqual(len(files),20)
        count=0;held=0;changed=0
        for p in files:
            x=json.loads(p.read_bytes())
            for r in x["rows"]:
                operands=[x["evidence"][i]["payload"] for i in r["input_ids"]]
                if r["status"]!="available":
                    self.assertIsNone(r["value"]);held+=1
                    if r["status"]=="prior_comparative_value_changed":
                        self.assertNotEqual(operands[2]["value"],operands[3]["value"]);changed+=1
                    continue
                x1,x2,x3,x4=[v["value"] for v in operands[:4]]
                self.assertEqual(x3,x4)
                want=x1+x2-x3
                if r["metric"]=="free_cash_flow":
                    y1,y2,y3,y4=[v["value"] for v in operands[4:8]]
                    self.assertEqual(y3,y4);want-=y1+y2-y3
                self.assertEqual(r["value"],want)
                self.assertEqual(operands[1]["inputs"][0]["accession"],operands[2]["inputs"][0]["accession"])
                count+=1
        self.assertEqual((count,held,changed),(358,353,12))

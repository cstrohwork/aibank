"""Synthetic unit tests for the additional source-role gate; actual caches in PR receipt."""
import copy,sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_cashflow_review_witness_scope48 as m
def f(st,en,fd,acc,fy,fp,val):
    return dict(taxonomy="us-gaap",tag="RevenueFromContractWithCustomerExcludingAssessedTax",unit="USD",start=st,end=en,filed=fd,accn=acc,form="10-K" if fp=="FY" else "10-Q",fy=fy,fp=fp,frame="",val=val)
def anchors():
    a=f("2025-01-01","2025-12-31","2026-02-10","0000000001-26-000001",2025,"FY",100)
    q=f("2026-07-01","2026-09-30","2026-11-01","0000000001-26-000003",2026,"Q3",35)
    p={**q,"start":"2025-07-01","end":"2025-09-30","val":28}
    o=f("2025-07-01","2025-09-30","2025-11-01","0000000001-25-000003",2025,"Q3",28)
    cp=f("2026-01-01","2026-06-30","2026-08-01","0000000001-26-000002",2026,"Q2",55)
    pp=f("2025-01-01","2025-06-30","2025-08-01","0000000001-25-000002",2025,"Q2",47)
    pc={**cp,"start":"2025-01-01","end":"2025-06-30","val":47}
    cy={**q,"start":"2026-01-01","val":90};py={**p,"start":"2025-01-01","val":75};po={**o,"start":"2025-01-01","val":75}
    return dict(zip(("annual","current_discrete","prior_comparative_discrete","prior_original_discrete","current_preceding_ytd","prior_original_preceding_ytd","prior_comparative_preceding_ytd","current_ytd","prior_comparative_ytd","prior_original_ytd"),(a,q,p,o,cp,pp,pc,cy,py,po)))
def metric_roles(a,tag="NetCashProvidedByUsedInOperatingActivities"):
    return {k:{**a[v],"tag":tag} for k,v in m.ROLE_TO_ANCHOR.items()}
class RoleTests(unittest.TestCase):
    def test_exact_roles_and_arithmetic(self):
        a=anchors();q,p=m.anchor_validation(a,list(a.values()));self.assertEqual((q["end"],p["end"]),("2026-09-30","2025-09-30"))
        r=metric_roles(a);self.assertEqual(m.role_source_validation("operating_cash_flow",r,a,list(r.values())),(35,28,115))
    def test_wrong_metric_filing_held(self):
        a=anchors();r=metric_roles(a);r["current_ytd"]["accn"]="0000000001-26-000099"
        with self.assertRaisesRegex(ValueError,"not aligned"):m.role_source_validation("operating_cash_flow",r,a,list(r.values()))
    def test_wrong_metric_period_held(self):
        a=anchors();r=metric_roles(a);r["current_ytd"]["end"]="2026-09-29"
        with self.assertRaisesRegex(ValueError,"not aligned"):m.role_source_validation("operating_cash_flow",r,a,list(r.values()))
    def test_comparative_changed_held(self):
        a=anchors();r=metric_roles(a);r["prior_original_ytd"]["val"]-=1
        with self.assertRaises((ValueError,m.witness44.Hold)):m.role_source_validation("operating_cash_flow",r,a,list(r.values()))
    def test_vintage_conflict_held(self):
        a=anchors();r=metric_roles(a)
        wrong={**r["current_ytd"],"accn":"0000000001-26-000009","filed":"2026-11-04","val":91}
        with self.assertRaisesRegex(m.witness44.Hold,"vintage_conflict"):m.role_source_validation("operating_cash_flow",r,a,list(r.values())+[wrong])
    def test_capex_definition_hold(self):
        a=anchors();r=metric_roles(a,"PaymentsToAcquireBusinessesNetOfCashAcquired")
        with self.assertRaisesRegex(ValueError,"capex sign/concept"):m.role_source_validation("capital_expenditure",r,a,list(r.values()))
    def test_capex_correct_concept(self):
        a=anchors();r=metric_roles(a,"PaymentsToAcquirePropertyPlantAndEquipment")
        self.assertEqual(m.role_source_validation("capital_expenditure",r,a,list(r.values())),(35,28,115))
    def test_wrong_prior_original_revenue_form(self):
        a=anchors();a["prior_original_discrete"]["form"]="10-Q/A"
        with self.assertRaises(ValueError):m.anchor_validation(a,list(a.values()))
    def test_wrong_fiscal_interval(self):
        a=anchors();a["current_preceding_ytd"]["end"]="2026-06-29"
        with self.assertRaises(ValueError):m.anchor_validation(a,list(a.values()))
if __name__=="__main__":unittest.main()

"""Synthetic regression fixtures only; production/data handoff uses pinned actual caches."""
import copy
import importlib
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_ttm_yoy_margins_scope47 as m
def fact(start,end,filed,acc,fy,fp,val,tag="RevenueFromContractWithCustomerExcludingAssessedTax",form=None):
    return dict(taxonomy="us-gaap",tag=tag,unit="USD",start=start,end=end,filed=filed,accn=acc,form=form or ("10-K" if fp=="FY" else "10-Q"),fy=fy,fp=fp,frame="",val=val)
# Two original FYs, three original Q3 YTDs, same-filing comparative YTDs.
A=fact("2025-01-01","2025-12-31","2026-02-10","0000000001-26-000001",2025,"FY",100)
P=fact("2024-01-01","2024-12-31","2025-02-10","0000000001-25-000001",2024,"FY",80)
Q=fact("2026-07-01","2026-09-30","2026-11-01","0000000001-26-000003",2026,"Q3",35)
PQ=fact("2025-07-01","2025-09-30","2025-11-01","0000000001-25-000003",2025,"Q3",28)
CY={**Q,"start":"2026-01-01","val":90}
PY={**Q,"start":"2025-01-01","end":"2025-09-30","val":75}
O={**PQ,"start":"2025-01-01","val":75}
PP={**PQ,"start":"2024-01-01","end":"2024-09-30","val":60}
OO=fact("2024-01-01","2024-09-30","2024-11-01","0000000001-24-000003",2024,"Q3",60)
FS=[A,P,Q,PQ,CY,PY,O,PP,OO]
def anchor(a,q):
    x,h=m.ttm.anchors(a,q)
    assert h is None,h
    return x
def bridge(a,q,fs=FS):
    return m.strict_bridge("revenue",a,fs,anchor(a,q),lambda _:None)
class BridgeTests(unittest.TestCase):
    def test_two_original_bridges(self):
        x,y=bridge(A,Q),bridge(P,PQ)
        self.assertEqual((x["value"],y["value"]),(115,95))
        self.assertTrue(m.adjacent_ttm(x,y));self.assertTrue(m.same_measure(x["operands"][3],y["operands"][1]))
        self.assertAlmostEqual(m.growth(x["value"],y["value"]),115/95-1)
    def test_prior_comparative_has_late_filing_not_original(self):
        self.assertFalse(m.original(PY))
        self.assertEqual(bridge(A,Q)["operands"][2],PY)
    def test_prior_original_missing(self):
        with self.assertRaisesRegex(m.Hold,"prior_original_ytd_missing"):bridge(A,Q,[x for x in FS if x!=O])
    def test_conflicting_vintage_hold(self):
        fs=FS+[{**O,"accn":"0000000001-25-000009","filed":"2025-11-05","val":74}]
        with self.assertRaises(m.Hold):bridge(A,Q,fs)
    def test_later_current_ytd_conflict_held(self):
        fs=FS+[{**CY,"form":"10-Q/A","filed":"2026-11-10","accn":"0000000001-26-000009","val":91}]
        with self.assertRaisesRegex(m.Hold,"retained_vintage_conflict"):bridge(A,Q,fs)
    def test_missing_prior_fiscal_boundary(self):
        self.assertTrue(m.consecutive_fy(A,P))
        self.assertFalse(m.consecutive_fy(A,{**P,"end":"2024-12-30"}))
    def test_not_adjacent_ttm(self):
        x,y=bridge(A,Q),bridge(P,PQ)
        y=copy.deepcopy(y);y["end_date"]="2025-09-29"
        self.assertFalse(m.adjacent_ttm(x,y))
    def test_growth_status(self):
        self.assertEqual(m.growth(0,5),-1)
        for c,p,why in ((1,0,"zero_growth_base"),(-3,-5,"negative_growth_basis"),(1,-5,"sign_change_growth_basis"),(-1,5,"sign_change_growth_basis")):
            with self.assertRaisesRegex(m.Hold,why):m.growth(c,p)
    def test_margin_negative_numerator(self):
        self.assertEqual(m.margin(-4,10),-.4)
        with self.assertRaisesRegex(m.Hold,"nonpositive"):m.margin(4,0)
    def test_reject_unsupported_capex_and_earnings_concepts(self):
        self.assertFalse(m.supported("capital_expenditure",{**A,"tag":"PaymentsToAcquireBusinessesNetOfCashAcquired"}))
        self.assertFalse(m.supported("net_income",{**A,"tag":"ProfitLoss"}))
if __name__=="__main__":unittest.main()

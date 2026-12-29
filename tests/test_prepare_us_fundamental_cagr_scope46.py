import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_cagr_scope46 as m

def fy(year, val=100, **changes):
    return dict(taxonomy="us-gaap",tag="Revenues",unit="USD",start=f"{year}-01-01",end=f"{year}-12-31",filed=f"{year+1}-02-15",accn=f"0000000001-{(year+1)%100:02d}-000001",form="10-K",fy=year,fp="FY",frame=None,val=val)|changes

class CAGRTests(unittest.TestCase):
    def test_growth(self):
        self.assertAlmostEqual(m.cagr([133.1,121,110,100],3),.1)
        self.assertAlmostEqual(m.cagr([161.051,146.41,133.1,121,110,100],5),.1)
        self.assertEqual(m.cagr([0,10,20,30],3),-1)
        for vals,why in [([100,90,80,0],"zero_growth_base"),([100,90,80,-1],"sign_change_growth_basis"),([-1,-1,-1,-1],"negative_growth_basis"),([100,0,80,70],"zero_intermediate_growth_basis"),([100,-2,80,70],"sign_change_growth_basis"),([-1,3,2,1],"sign_change_growth_basis")]:
            with self.subTest(vals=vals),self.assertRaisesRegex(m.Hold,why):m.cagr(vals,3)
    def test_fiscal_chain(self):
        self.assertTrue(m.adjacent(fy(2025),fy(2024)))
        self.assertFalse(m.adjacent(fy(2025),fy(2023)))
        self.assertFalse(m.adjacent(fy(2025),fy(2024,form="10-K/A")))
        self.assertFalse(m.adjacent(fy(2025),fy(2024,fy=2025)))
        self.assertFalse(m.adjacent(fy(2025),fy(2024,filed="2026-01-31")))
        self.assertFalse(m.adjacent(fy(2025),fy(2024,end="2024-12-30")))
        self.assertFalse(m.annual(fy(2024,unit="CAD")))
        # 53-week versus 52-week adjacent, different calendar year ends.
        a=fy(2025,start="2024-12-29",end="2026-01-03",filed="2026-02-15")
        b=fy(2024,start="2023-12-31",end="2024-12-28",filed="2025-02-15")
        self.assertTrue(m.adjacent(a,b))
    def test_vintage_and_multiple_contexts(self):
        a=fy(2024);b=fy(2024,val=101,filed="2026-02-15",fy=2025)
        seen=[]
        with self.assertRaisesRegex(m.Hold,"vintage_conflict"):m.no_conflict([a,b],a,seen.append,"historical")
        self.assertEqual(seen,[b])
        self.assertEqual(m.unique([a,a|{"frame":"CY2024"}],lambda f:None,"prior")["val"],100)
        with self.assertRaisesRegex(m.Hold,"ambiguous"):m.unique([a,b],lambda f:None,"prior")
        with self.assertRaisesRegex(m.Hold,"missing"):m.unique([],lambda f:None,"prior")
        self.assertEqual(m.unique([a],lambda f:None,"prior"),a)

if __name__=="__main__":unittest.main()

import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_qoq_margins_scope45 as s

def fact(start="2026-04-01",end="2026-06-30",value=100,**over):
    return dict(taxonomy="us-gaap",tag="Revenues",unit="USD",start=start,end=end,val=value,filed="2026-08-01",accn="0000000001-26-000001",form="10-Q",fy=2026,fp="Q2",frame=None)|over
class Scope45(unittest.TestCase):
    def test_adjacent_fiscal_not_calendar_label(self):
        first=fact();second=fact("2026-07-01","2026-09-30",110,fp="Q3",filed="2026-11-01")
        self.assertTrue(s.adjacent(second,first))
        self.assertFalse(s.adjacent(second|{"start":"2026-06-30"},first))
        self.assertFalse(s.adjacent(second,first|{"start":"2026-03-01"}))
    def test_growth_sign_controls(self):
        self.assertAlmostEqual(s.growth(110,100),.1)
        self.assertEqual(s.growth(0,100),-1)
        for c,p,reason in [(10,0,"zero"),(10,-10,"sign_change"),(-3,-4,"negative"),(-2,3,"sign_change")]:
            with self.assertRaisesRegex(s.Hold,reason):s.growth(c,p)
    def test_negative_margin_and_revenue(self):
        self.assertEqual(s.ratio(-10,100),-.1)
        for d in (0,-1):
            with self.assertRaisesRegex(s.Hold,"nonpositive"):s.ratio(1,d)
    def test_conflicting_cache_vintage_is_held(self):
        f=fact();obs=[]
        with self.assertRaisesRegex(s.Hold,"vintage_conflict"):s.no_conflict([f,f|{"val":101}],f,obs.append,"prior")
        self.assertEqual(len(obs),1)
        s.no_conflict([f,f|{"val":101,"filed":"2027-01-01"}],f,obs.append,"prior")
    def test_unique_original_dedup_frames_not_filings(self):
        f=fact();self.assertEqual(s.unique_original([f,f|{"frame":"CY2026Q2"}],lambda f:None,"p"),f)
        with self.assertRaisesRegex(s.Hold,"ambiguous"):s.unique_original([f,f|{"accn":"0000000001-26-000002"}],lambda f:None,"p")
        with self.assertRaisesRegex(s.Hold,"missing"):s.unique_original([],lambda f:None,"p")
    def test_explicit_null_and_denominator(self):
        r=s.row("0000000001","quarterly","eps_diluted","qoq",{"view":{"period_end":"2026-09-30"}})
        self.assertIsNone(r["value"]);self.assertFalse(r["canonical_eligible"]);self.assertEqual(len(s.SCOPE)*(len(s.QOQ)+2*len(s.MARGINS)),448)
if __name__=="__main__":unittest.main()

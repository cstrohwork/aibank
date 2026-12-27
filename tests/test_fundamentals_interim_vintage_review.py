import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_fundamentals_interim_vintage_review as v
import prepare_fundamentals_cache_vintage_review as a

def fact(**kw):
    return dict(taxonomy="us-gaap",tag="Revenues",unit="USD",start="2025-01-01",
                end="2025-03-31",filed="2025-05-01",accn="first",form="10-Q",val=10,**{})|kw
def scan(*rows):
    return v.interim_witnesses({"fields":{"revenue":rows}},"2026-12-26")

class InterimReviewTests(unittest.TestCase):
    def test_distinct_vintages_differ(self):
        self.assertEqual(len(scan(fact(),fact(filed="2026-05-01",accn="second",val=11))),1)
    def test_no_equal_or_same_accession_vintage(self):
        self.assertFalse(scan(fact(),fact(filed="2026-05-01",accn="second")))
        self.assertFalse(scan(fact(),fact(val=11)))
    def test_context_and_currency_isolation(self):
        for k in (dict(start="2025-01-02"),dict(unit="USD/shares"),dict(tag="Other"),dict(taxonomy="ifrs-full")):
            self.assertFalse(scan(fact(),fact(accn="second",val=11,**k)))
    def test_future_and_annual_excluded(self):
        self.assertFalse(scan(fact(),fact(accn="second",val=11,filed="2027-01-01")))
        self.assertFalse(scan(fact(start="2024-01-01"),fact(start="2024-01-01",accn="second",val=11)))
    def test_ytd_bridge_selected_and_wrong_cik(self):
        f,g=fact(),fact(filed="2026-05-01",accn="second",val=11)
        conflicts=scan(f,g); key=next(iter(conflicts))
        def convert(x):
            return dict(cik="issuer",metric="revenue",taxonomy=x["taxonomy"],tag=x["tag"],unit=x["unit"],
                        start_date=x["start"],end_date=x["end"],filed=x["filed"],
                        accession=x["accn"],form=x["form"],value=x["val"])
        p=convert(f); q=convert(g)
        e={"e":{"kind":"same_filing_comparative_ytd","payload":{"current":q,"prior":p}}}
        row={"cik":"issuer","input_ids":["e"]}
        self.assertEqual(len(v.row_matches(row,e,conflicts,{key:"w"})),2)
        q["cik"]="other"
        with self.assertRaisesRegex(ValueError,"cross-issuer"):
            v.row_matches(row,e,conflicts,{key:"w"})
    def test_inexact_selected_rejected(self):
        f,g=fact(),fact(filed="2026-05-01",accn="second",val=11)
        conflicts=scan(f,g); key=next(iter(conflicts))
        p=dict(cik="issuer",metric="revenue",taxonomy="us-gaap",tag="Revenues",unit="USD",
               start_date=f["start"],end_date=f["end"],filed=f["filed"],accession="fake",form="10-Q",value=10)
        with self.assertRaisesRegex(ValueError,"not in exact witness"):
            v.row_matches({"cik":"issuer","input_ids":["e"]},{"e":{"kind":"normalized_observation","payload":{"inputs":[p]}}},conflicts,{key:"w"})
if __name__=="__main__":
    unittest.main()

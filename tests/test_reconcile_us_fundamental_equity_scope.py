import copy
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import reconcile_us_fundamental_equity_scope as m

C="0000000001"; END="2026-09-30"; ACC="0000000001-26-000001"
def fact(tag,value,**updates):
    return dict(dict(taxonomy="us-gaap",tag=tag,unit="USD",end=END,accn=ACC,filed="2026-10-29",
                     form="10-Q",fy=2026,fp="Q3",frame="CY2026Q3I",val=value),**updates)
def fixture(a=100000000,l=50000000,p=40000000,t=50000000):
    fs={"assets":[fact("Assets",a)],"liabilities":[fact("Liabilities",l)],
        "equity":[fact(m.PARENT_TAG,p),fact(m.TOTAL,t)]}
    raw={"cik":C,"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{C}.json","fields":fs}
    view={"cik":C,"period_type":"quarterly","period_end":END,"as_of":m.AS_OF,
          "statements":{"balance_sheet":[{"metric":k,"observation":m.observation(m.raw_input(C,k,v[0]))} for k,v in fs.items()]}}
    return raw,view
class Scope(unittest.TestCase):
    def test_exact_total_not_parent_or_ratio(self):
        raw,v=fixture();r=m.reconcile(raw,C,"quarterly",v)
        self.assertEqual(r["consolidated_equity_candidate"]["value"],50000000)
        self.assertEqual(r["reported_parent_equity"]["value"],40000000)
        self.assertEqual(r["inclusive_equation_residual_usd"],"0")
        self.assertIsNone(r["reported_nci_value"]);self.assertIsNone(r["reported_temporary_equity_value"])
        self.assertTrue(all(x["value"] is None for x in r["dependent_ratio_holds"].values()))
        self.assertEqual(r["canonical_admitted"],0)
    def test_even_small_residual_never_invented(self):
        raw,v=fixture(t=49999999);r=m.reconcile(raw,C,"quarterly",v)
        self.assertEqual(r["reported_inclusive_equity_observation"]["value"],49999999)
        self.assertEqual(r["inclusive_equation_residual_usd"],"1")
        self.assertIsNone(r["consolidated_equity_candidate"])
        self.assertIsNone(r["reported_temporary_equity_value"])
    def test_negative_equity_not_coerced(self):
        raw,v=fixture(a=100000000,l=120000000,p=-30000000,t=-20000000)
        self.assertEqual(m.reconcile(raw,C,"quarterly",v)["consolidated_equity_candidate"]["value"],-20000000)
    def test_wrong_context_missing_or_held(self):
        for changes in ({"accn":"0000000001-26-000002"},{"unit":"EUR"},{"end":"2026-06-30"},
                        {"start":"2026-07-01"},{"frame":"wrong"},{"filed":"2027-01-01"},
                        {"form":"DEF 14A"},{"fp":"FY"},{"taxonomy":"ifrs-full"}):
            with self.subTest(changes=changes):
                raw,v=fixture();raw["fields"]["equity"][1].update(changes)
                self.assertIsNone(m.reconcile(raw,C,"quarterly",v)["consolidated_equity_candidate"])
    def test_conflicting_duplicate_and_same_day_vintage(self):
        for extra in (fact(m.TOTAL,50000001),fact(m.TOTAL,50000000,accn="0000000001-26-000002")):
            raw,v=fixture();raw["fields"]["equity"].append(extra)
            self.assertIsNone(m.reconcile(raw,C,"quarterly",v)["consolidated_equity_candidate"])
    def test_exact_duplicate_safe(self):
        raw,v=fixture();raw["fields"]["equity"].append(copy.deepcopy(raw["fields"]["equity"][1]))
        self.assertIsNotNone(m.reconcile(raw,C,"quarterly",v)["consolidated_equity_candidate"])
    def test_prior_mutations_reject(self):
        for mutate in ("value","raw","context"):
            raw,v=fixture()
            if mutate=="value":v["statements"]["balance_sheet"][0]["observation"]["value"]+=1
            elif mutate=="raw":raw["fields"]["assets"][0]["val"]+=1
            else:
                raw["fields"]["assets"][0]["accn"]="0000000001-26-000002"
                v["statements"]["balance_sheet"][0]["observation"]["inputs"][0]["accession"]="0000000001-26-000002"
            with self.assertRaises(ValueError):m.reconcile(raw,C,"quarterly",v)
    def test_component_witness_separate_never_add_or_infer(self):
        raw,v=fixture(t=49000000)
        raw["fields"]["other"]=[fact("MinorityInterest",9000000),fact("TemporaryEquityCarryingAmount",1000000)]
        r=m.reconcile(raw,C,"quarterly",v)
        self.assertEqual(len(r["nci_witnesses"]["observations"]),1)
        self.assertEqual(len(r["temporary_equity_witnesses"]["observations"]),1)
        self.assertIsNone(r["consolidated_equity_candidate"])
        self.assertIsNone(r["reported_nci_value"])
    def test_screen_not_materiality_or_rounding(self):
        raw,v=fixture(p=49999999)
        with self.assertRaisesRegex(ValueError,"not_claimed"):m.reconcile(raw,C,"quarterly",v)

if __name__=="__main__":unittest.main()

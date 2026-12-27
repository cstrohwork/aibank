import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from prepare_ownership_retained_amendment_cohort import pair,cusip_valid,header,accepted,git_hash,tree_bytes

def filing(kind,no):
    return dict(accession=str(no),cik="0000000001",portfolio_date="2026-09-30",official_filing_date=f"2026-11-0{no+1}",accepted_at=f"2026-11-0{no+1}T12:00:00-05:00",revision_no=no,revision_kind=kind,filing_holds=[])
def row(cusip,ordinal=1,quantity="1",**kw):
    return dict(cusip=cusip,ordinal=ordinal,quantity=quantity,value_usd="1",votes=["1","0","0"],unit="SH",option="",discretion="SOLE",other_manager="",source_xml_sha256="a"*64,hold_reasons=[],**{"class":"COM",**kw})
class AmendmentCohortTests(unittest.TestCase):
    def test_restated_distinguishes_events(self):
        e,h=pair(filing("ORIGINAL",0),filing("RESTATEMENT",1),[row("a"),row("b",2),row("c",3)],[row("a",quantity="2"),row("b",2),row("d",3)])
        self.assertFalse(h)
        self.assertEqual({i["cusip"]:i["event"] for i in e},{"a":"amended","b":"unchanged","c":"removed","d":"new"})
        self.assertTrue(all(i["trade_date"] is None and i["first_public_disclosure_date"] is None and not i["canonical_eligible"] for i in e))
        self.assertEqual(e[0]["changed_fields"],["quantity"])
    def test_new_holdings_not_replacement(self):
        e,h=pair(filing("ORIGINAL",0),filing("NEW HOLDINGS",1),[row("a"),row("b",2)],[row("a"),row("c",2)])
        self.assertEqual({i["cusip"]:i["event"] for i in e},{"a":"held","b":"original_not_replaced","c":"new"})
        self.assertIsNone(e[1]["source_public_day"])
    def test_cover_rejection(self):
        a,b=filing("ORIGINAL",0),filing("RESTATEMENT",1);a["filing_holds"]=["cover_value_mismatch"]
        self.assertEqual(pair(a,b,[row("a")],[row("a")]),([],["filing_level_hold"]))
    def test_duplicate_reported_security(self):
        e,h=pair(filing("ORIGINAL",0),filing("RESTATEMENT",1),[row("a"),row("a",2)],[row("a")])
        self.assertEqual(e[0]["event"],"held")
        self.assertEqual(e[0]["before_ordinals"],[1,2])
    def test_inconsistent_scope_held(self):
        e,h=pair(filing("ORIGINAL",0),filing("RESTATEMENT",1),[row("a")],[row("a",**{"class":"OTHER"})])
        self.assertEqual(e[0]["hold_reasons"],["reported_scope_changed"])
    def test_revision_gap(self):
        e,h=pair(filing("ORIGINAL",0),filing("RESTATEMENT",2),[],[])
        self.assertEqual(h,["revision_chronology_unresolved"])
    def test_source_identity_not_sentinel(self):
        self.assertTrue(cusip_valid("037833100"))
        self.assertFalse(cusip_valid("000000000"))
        self.assertTrue(cusip_valid("09247x101"))
        self.assertFalse(cusip_valid("037833101"))
    def test_duplicate_header(self):
        with self.assertRaises(ValueError):header("FILED AS OF DATE: 20261201\nFILED AS OF DATE: 20261202","FILED AS OF DATE")
    def test_strict_acceptance(self):
        self.assertEqual(accepted("<ACCEPTANCE-DATETIME>20261105164855"),"2026-11-05T16:48:55-05:00")
        with self.assertRaises(ValueError):accepted("<ACCEPTANCE-DATETIME>20261105164855x")
    def test_git_tree(self):
        self.assertEqual(git_hash("tree",tree_bytes([])),"4b825dc642cb6eb9a060e54bf8d69288fbee4904")
if __name__=="__main__":unittest.main()

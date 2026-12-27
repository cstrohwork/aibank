import unittest
from copy import deepcopy
from prepare_ownership_retained_checkpoint_0612 import pair_comparison

def meta(amended=False):
    return {"form":"13F-HR/A" if amended else "13F-HR","amendment_type":"RESTATEMENT" if amended else "",
            "amendment_number":"1" if amended else None,"reporter_id":"cik:synthetic","portfolio_date":"2025-12-31",
            "accepted_at":"2026-05-26T16:56:45-04:00" if amended else "2026-05-26T09:36:24-04:00",
            "public_filing_date":"2026-05-26","source_report_type":"13F HOLDINGS REPORT","reported_include_manager_count":0,
            "accession":"new" if amended else "old"}
def row(key,ordinal,amended=False,qty="1",value="7",holds=()):
    return {"accession":"new" if amended else "old","ordinal":ordinal,"source_sha256":"x",
            "normalized_git_blob":"y","normalized_ordinal_sha256":"z","raw_source_ordinal_xml_sha256":"q",
            "quantity":qty,"quantity_unit":"SH","value_usd":value,"security_id_candidate":key,
            "class":"COM","put_call":"","investment_discretion":"SOLE","other_managers":[],"holds":list(holds)}
class TestPair(unittest.TestCase):
    def test_same_public_day_distinct_acceptance(self):
        a,b=meta(),meta(True)
        old=[row("A",1),row("B",2),row("C",3)]
        new=[row("A",1,True),row("B",2,True,qty="2"),row("D",3,True)]
        r,h=pair_comparison(a,old,b,new)
        self.assertIsNone(h)
        self.assertEqual({x["event"] for x in r},{"unchanged","amended","new","removed"})
        for x in r:
            self.assertIsNone(x["effective_date"]);self.assertIsNone(x["trade_date"]);self.assertFalse(x["canonical_eligible"])
            self.assertEqual(x["latest_position_specific_update_candidate"],"2026-05-26")
        self.assertEqual(next(x for x in r if x["event"]=="unchanged")["latest_position_specific_acceptance_candidate"],a["accepted_at"])
        self.assertEqual(next(x for x in r if x["event"]=="amended")["latest_position_specific_acceptance_candidate"],b["accepted_at"])
    def test_non_restatement_and_reversed(self):
        a,b=meta(),meta(True)
        b["amendment_type"]="NEW HOLDINGS"
        self.assertTrue(pair_comparison(a,[],b,[])[1])
        b=meta(True); b["accepted_at"]=a["accepted_at"]
        self.assertTrue(pair_comparison(a,[],b,[])[1])
    def test_report_scope_refuse(self):
        a,b=meta(),meta(True); b["reported_include_manager_count"]=1
        self.assertTrue(pair_comparison(a,[],b,[])[1])
        b=meta(True);r=row("A",1);r["other_managers"]=["1"]
        self.assertTrue(pair_comparison(a,[r],b,[])[1])
    def test_unresolved_preserves_original_ordinals_no_removal(self):
        a,b=meta(),meta(True)
        r,h=pair_comparison(a,[row("A",1),row(None,2) ],b,[row("B",1,True)])
        self.assertIsNone(h);self.assertTrue(all(x["event"]=="held" for x in r))
        self.assertEqual(sum(len(x["before"]) for x in r),2)
        self.assertEqual(sum(len(x["after"]) for x in r),1)
    def test_repeat_and_source_hold_do_not_disappear(self):
        a,b=meta(),meta(True)
        r,h=pair_comparison(a,[row("A",1),row("A",2),row("B",3,holds=["hold"])],b,[row("A",1,True),row("B",2,True)])
        self.assertIsNone(h);self.assertTrue(all(x["event"]=="held" for x in r))
        self.assertEqual(sum(len(x["before"]) for x in r),3)
    def test_scope_change_held(self):
        a,b=meta(),meta(True);r=row("A",1,True);r["class"]="PREF"
        out,h=pair_comparison(a,[row("A",1)],b,[r]); self.assertEqual(out[0]["event"],"held")
if __name__=="__main__": unittest.main()

import unittest
import prepare_ownership_current_september_amendment_overlap_scope13 as m

def row(cusip="037833100",value=1,kind="COM"):
    return {"cusip":cusip,"class":kind,"share_type":"SH","put_call":"","value_usd":value}

class ScopeTest(unittest.TestCase):
    def test_additive_overlap_always_held_even_equal(self):
        x=m.classify([row()],[row()],"NEW HOLDINGS")[0]
        self.assertEqual(x["comparison_status"],"additive_literal_overlap_hold")
        self.assertFalse(x["canonical_eligible"]);self.assertIsNone(x["latest_position_specific_update"])
        self.assertIsNone(x["position_event"]);self.assertIsNone(x["trade_date"])
    def test_no_additive_removal(self):
        e=m.classify([row()],[row("67066G104")],"NEW HOLDINGS")
        self.assertEqual({x["comparison_status"] for x in e},{"original_literal_retained","new_literal_reported"})
    def test_restatement_comparison_not_event(self):
        e=m.classify([row()],[row(value=2)],"RESTATEMENT")[0]
        self.assertEqual(e["comparison_status"],"changed_normalized_literal")
        self.assertIsNone(e["first_public_disclosure"]);self.assertIsNone(e["position_event"])
    def test_duplicate_key_keeps_ordinals(self):
        e=m.classify([row(),row()],[row()],"NEW HOLDINGS")[0]
        self.assertEqual(e["comparison_status"],"ambiguous_literal_key")
        self.assertEqual(e["original_ordinals"],[1,2]);self.assertEqual(e["amendment_ordinals"],[1])
    def test_selected_additive_cannot_silently_drop(self):
        before={"accession":"x","source":"x","report_date":m.PERIOD,"holdings":[row()]}
        after={"accession":"y","source":"y","report_date":m.PERIOD,"holdings":[row()]}
        sel={**after,"source_filings":["x","y"],"amendment_review_required":False}
        with self.assertRaisesRegex(ValueError,"selected_literal_ordinals"):m.selected_witness(before,after,sel,"NEW HOLDINGS")
        sel["holdings"]=before["holdings"]+after["holdings"]
        self.assertEqual(m.selected_witness(before,after,sel,"NEW HOLDINGS"),2)

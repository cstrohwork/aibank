import sys
from pathlib import Path
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_october_fund_scoped_handoffs as s


def row(n,holds=(),accession="a"):
    return {"source_row":n,"accession":accession,"reporter_id":"series:a","security_id_candidate":f"cusip:{n}",
            "public_filing_date":"2026-12-23","portfolio_date":"2026-10-31","holds":list(holds),
            "trade_date":None,"separately_sourced_effective_date":None}


class Scoped(unittest.TestCase):
    def test_conflict_entire_filing(self):
        for reason in ("cusip_isin_conflict","multiple_source_isins","row_rejected:malformed","cache_quantity_mismatch","native_currency_cache_conflict","cache_rounded_source_amount"):
            r=[row(1),row(2,[reason])]
            out=s.apply_filing_gate(r,"a","exact_current_selected_snapshot",True)
            self.assertEqual(out["source_ready_before_selected_view"],0)
            self.assertEqual([x["candidate_status"] for x in r],["held","held"])
            self.assertTrue(all(x["first_public_disclosure_candidate"] is None for x in r))
    def test_missing_view_nonpromotion(self):
        r=[row(1),row(2,["canonical_cusip_unresolved_isin_only_or_missing"])]
        out=s.apply_filing_gate(r,"a","selected_current_snapshot_missing",True)
        self.assertEqual(out["source_ready_before_selected_view"],1)
        self.assertTrue(all(x["candidate_status"]=="held" and "selected_current_snapshot_missing" in x["holds"] for x in r))
    def test_clean_and_ordinary_row_hold(self):
        r=[row(1),row(2,["not_long_common_equity_number_of_shares"])]
        out=s.apply_filing_gate(r,"a","exact_current_selected_snapshot",True)
        self.assertEqual(out["source_ready_before_selected_view"],1)
        self.assertEqual(r[0]["first_public_disclosure_candidate"],"2026-12-23")
        self.assertIsNone(r[0]["trade_date"])
        self.assertEqual(r[1]["candidate_status"],"held")
    def test_mixed_or_reordered_rejected(self):
        for r in ([row(1),row(2,accession="b")],[row(2),row(1)],[row(1),row(1)]):
            with self.assertRaises(ValueError):s.apply_filing_gate(r,"a","exact_current_selected_snapshot",True)
    def test_lineage_hold(self):
        r=[row(1)]
        out=s.apply_filing_gate(r,"a","exact_current_selected_snapshot",False)
        self.assertEqual(out["source_ready_before_selected_view"],0)
        self.assertEqual(r[0]["candidate_status"],"held")
    def test_absence_not_invented(self):
        with tempfile.TemporaryDirectory() as t:
            x=Path(t); sid="S000000001"; tree={sid+"-2026-07-31.json":{}}
            self.assertEqual(s.source_snapshot(x,tree,sid,{},None)[0],"selected_current_snapshot_missing")
            (x/(sid+"-2026-10-31.json")).write_text("{}")
            with self.assertRaisesRegex(ValueError,"unexpected_unpinned"):s.source_snapshot(x,tree,sid,{},None)


if __name__=="__main__":unittest.main()

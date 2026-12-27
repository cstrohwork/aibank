import unittest
import prepare_ownership_retained_checkpoint_0500 as m
from prepare_ownership_march_raw_witness import cusip_valid,isin_valid

def row(o,c,i,k):
    return {"ordinal":o,"cusip_reported":c,"all_reported_isins":i,
            "security_id_candidate":k,"holds":[],"quantity_unit":"NS"}

class CheckpointTests(unittest.TestCase):
    def test_sentinel_nonalias(self):
        self.assertFalse(cusip_valid("000000000"))
        rows=[row(1,"000000000",["US0378331005"],"isin:US0378331005"),
              row(2,"000000000",["US5949181045"],"isin:US5949181045")]
        self.assertEqual(m.alias_groups(rows),[])
    def test_same_isin_different_selected_keys_held(self):
        rows=[row(1,"037833100",["US0378331005"],"cusip:037833100"),
              row(2,"000000000",["US0378331005"],"isin:US0378331005")]
        self.assertTrue(isin_valid("US0378331005"))
        whole,groups=m.scoped_holds(rows,"fund","series:S000000001","2026-03-31")
        self.assertEqual(whole,[])
        self.assertEqual(len(groups),1)
        for r in rows:
            self.assertIn(m.ALIAS_HOLD,r["holds"])
            self.assertFalse(r["canonical_eligible"])
    def test_no_inferred_embedded_cusip(self):
        rows=[row(1,"037833100",[],"cusip:037833100"),
              row(2,"000000000",["US0378331005"],"isin:US0378331005")]
        self.assertEqual(m.alias_groups(rows),[])
    def test_existing_hold_preserved(self):
        rows=[row(1,"037833100",["US0378331005"],"cusip:037833100"),
              row(2,"037833100",["US0378331005"],"cusip:037833100")]
        rows[0]["holds"]=["prior_hold"]
        _,groups=m.scoped_holds(rows,"fund","series:S000000001","2026-03-31")
        self.assertEqual(len(groups),1)
        self.assertIn("prior_hold",rows[0]["holds"])
        self.assertIn(m.prior.REPEAT,rows[1]["holds"])
    def test_wrong_header_filer(self):
        raw=b"FILER:\n\tCENTRAL INDEX KEY: 0000000001\n<DOCUMENT>"
        m.check_header_filer(raw,"0000000001")
        with self.assertRaises(ValueError):m.check_header_filer(raw,"0000000002")
        with self.assertRaises(ValueError):m.check_header_filer(raw.replace(b"<DOCUMENT>",b"\tCENTRAL INDEX KEY: 0000000002\n<DOCUMENT>"),"0000000001")
        with self.assertRaises(ValueError):m.check_header_filer(b"CENTRAL INDEX KEY: 0000000001\n<DOCUMENT>","0000000001")
    def test_context_restores_pins(self):
        old=m.prior.SOURCE
        with m.exact_context(): self.assertEqual(m.prior.SOURCE,m.SOURCE)
        self.assertEqual(m.prior.SOURCE,old)
    def test_reject_duplicate_ordinal(self):
        with self.assertRaises(ValueError):
            m.alias_groups([row(1,"",[],"a"),row(1,"",[],"b")])

if __name__=="__main__": unittest.main()

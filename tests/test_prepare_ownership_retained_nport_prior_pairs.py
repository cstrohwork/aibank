import sys
import unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_retained_nport_prior_pairs as p

class PriorPairs(unittest.TestCase):
    def census(self):
        rec=[]
        for i,(a,b) in enumerate(p.PAIRS.items(),1):
            common={"cache_series_id":f"S{i:09}","cache_report_date":p.pair.PERIOD}
            rec.extend([common|{"accession":a,"form":"NPORT-P"},
                        common|{"accession":b,"form":"NPORT-P/A"}])
        return rec
    def test_exact_six_pairs(self):
        self.assertEqual(len(p.select_pairs(self.census(),[])),6)
    def test_prior_overlap_rejected(self):
        a,b=next(iter(p.PAIRS.items()))
        with self.assertRaises((ValueError,AssertionError)):
            p.select_pairs(self.census(),[{"accession":"other","prior_cache_vintages":[{"accession":b}]}])
    def test_competing_vintage_rejected(self):
        c=self.census()
        c.append(c[0]|{"accession":"duplicate"})
        with self.assertRaises((ValueError,AssertionError)):
            p.select_pairs(c,[])
    def test_missing_pair_rejected(self):
        with self.assertRaises((ValueError,AssertionError)):
            p.select_pairs(self.census()[:-1],[])
    def test_preserve_prior_and_new_holds(self):
        m={"accession":"original","whole_filing_holds":["new"]}
        old_m={"accession":"original","whole_filing_holds":["old"]}
        r={"accession":"original","ordinal":1,"holds":["new"],"disposition":"held","quantity":"5"}
        old_r=r|{"holds":["old"]}
        p.keep_original(m,[r],old_m,[old_r])
        self.assertEqual(r["holds"],["new","old"])
        self.assertEqual(r["prior_0612_holds"],["old"])
        self.assertEqual(m["whole_filing_holds"],["new","old"])
    def test_prior_economics_mismatch_rejected(self):
        m={"accession":"original","whole_filing_holds":[]}
        r={"accession":"original","ordinal":1,"holds":[],"disposition":"source_witness_candidate","quantity":"5"}
        with self.assertRaises((ValueError,AssertionError)):
            p.keep_original(m,[r],deepcopy(m),[r|{"quantity":"6"}])
    def test_prior_filing_acceptance_mismatch_rejected(self):
        m={"accession":"original","whole_filing_holds":[],"accepted_at":"2026-05-26T12:01:00-04:00"}
        with self.assertRaises((ValueError,AssertionError)):
            p.keep_original(m,[],m|{"accepted_at":"2026-05-26T12:00:00-04:00"},[])
    def test_duplicate_header_reference_rejected(self):
        raw=b'<DOCUMENT><TYPE>NPORT-P/A\n<XML><edgarSubmission><headerData><submissionType>NPORT-P/A</submissionType><isConfidential>false</isConfidential><accessionNumber>prior</accessionNumber><accessionNumber>prior</accessionNumber></headerData><formData><invstOrSecs/></formData></edgarSubmission></XML></DOCUMENT>'
        with self.assertRaises((ValueError,AssertionError)):
            p.pair.primary_link(raw,"NPORT-P/A","prior")

if __name__=="__main__": unittest.main()

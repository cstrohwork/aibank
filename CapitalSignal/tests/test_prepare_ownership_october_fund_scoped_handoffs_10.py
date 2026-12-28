import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_october_fund_scoped_handoffs_10 as s

class Scope10(unittest.TestCase):
    def setUp(self):
        self.keys=[f"x{i:03}" for i in range(103)]
        self.scope={self.keys[0]:("0000355437","S000000982",1)}
        self.ledger={a:{"cik":"0000355437","form":"NPORT-P","filing_date":"2026-12-23"} for a in self.keys}
    def test_disjoint_scope_and_predecessor(self):
        self.assertFalse(set(s.SCOPE)&set(s.scope09.SCOPE))
        self.assertEqual(sum(x[2] for x in s.SCOPE.values()),2400)
        self.assertEqual(s.h.pin(Path(s.scope09.__file__).read_bytes())["git_blob"],s.SCOPE09_CODE_BLOB)
    def test_partition_exact_union_and_restores(self):
        chunks=[]
        def census(root,subset,normalized):
            self.assertEqual(set(s.h.SCOPE),set(subset))
            chunks.append(len(subset))
            return [{"accession":a} for a in sorted(subset)]
        with patch.object(s.h,"SCOPE",self.scope),patch.object(s,"ORIGINAL_CENSUS",side_effect=census):
            self.assertEqual([r["accession"] for r in s.partitioned_context(None,self.ledger,None)],self.keys)
            self.assertIs(s.h.SCOPE,self.scope)
        self.assertEqual(chunks,[100,3])
    def test_missing_fails_closed(self):
        with patch.object(s.h,"SCOPE",self.scope):
            with self.assertRaisesRegex(ValueError,"complete_partition_denominator"):
                s.partitioned_context(None,{k:v for k,v in self.ledger.items() if k!=self.keys[-1]},None)
    def test_dropped_or_duplicate_fails_closed(self):
        for bad in (lambda ss:ss[1:],lambda ss:ss[:-1]+ss[:1]):
            with patch.object(s.h,"SCOPE",self.scope),patch.object(s,"ORIGINAL_CENSUS",side_effect=lambda _,d,__: [{"accession":a} for a in bad(sorted(d))]):
                with self.assertRaisesRegex(ValueError,"context_partition_conservation"):
                    s.partitioned_context(None,self.ledger,None)
                self.assertIs(s.h.SCOPE,self.scope)
    def test_cross_partition_amendment_global_lineage(self):
        def census(_,subset,__):
            return [{"accession":a,"registrant_cik":"0000355437","portfolio_date":"2026-10-31",
                     "series_id":"S000000982" if a in (self.keys[0],self.keys[-1]) else "S000000983",
                     "form":"NPORT-P/A" if a==self.keys[-1] else "NPORT-P"} for a in sorted(subset)]
        with patch.object(s.h,"SCOPE",self.scope),patch.object(s,"ORIGINAL_CENSUS",side_effect=census):
            ctx=s.partitioned_context(None,self.ledger,None)
        self.assertEqual(s.h.verify_lineage(ctx,"S000000982",self.keys[0],"0000355437"),(False,"ambiguous_retained_same_series_portfolio_lineage"))
    def test_failure_restores_context_helper(self):
        before=s.h.context_census
        with patch.object(s,"verify_scope"),patch.object(s.p,"prepare",side_effect=ValueError("stop")):
            with self.assertRaisesRegex(ValueError,"stop"):s.prepare(None,None,None)
        self.assertIs(s.h.context_census,before)

if __name__=="__main__":unittest.main()

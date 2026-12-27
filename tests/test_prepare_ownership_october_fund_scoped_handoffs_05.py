import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_october_fund_scoped_handoffs_05 as s

class Scope05(unittest.TestCase):
    def test_disjoint_and_pins(self):
        self.assertFalse(set(s.SCOPE)&(set(s.p.SCOPE)|set(s.prior.SCOPE)|set(s.h.SCOPE)|set(s.scope04.SCOPE)))
        self.assertEqual(sum(x[2] for x in s.SCOPE.values()),1011)
        self.assertEqual(s.h.pin(Path(s.prior.__file__).read_bytes())["git_blob"],s.PRIOR_CODE_BLOB)
    def test_overlap_fails_before_read(self):
        with patch.object(s,"SCOPE",s.scope04.SCOPE):
            with self.assertRaisesRegex(ValueError,"prior_scope_overlap"):s.verify_scope(Path("/not-exists"))
    def test_pins_restored_after_failure(self):
        attrs=("MAIN","LEDGER_BLOB","LEDGER_SHA","NORMALIZED_TREE")
        before={k:getattr(s.h,k) for k in attrs};scope=s.p.SCOPE
        def error(*args):
            self.assertEqual(s.p.SCOPE,s.SCOPE)
            for k in attrs:self.assertEqual(getattr(s.h,k),getattr(s,k))
            raise ValueError("bounded failure")
        with patch.object(s,"verify_scope"),patch.object(s.p,"prepare",side_effect=error):
            with self.assertRaisesRegex(ValueError,"bounded failure"):s.prepare(None,None,None)
        self.assertIs(s.p.SCOPE,scope)
        self.assertEqual({k:getattr(s.h,k) for k in attrs},before)

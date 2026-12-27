import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_october_fund_scoped_handoffs_03 as s


class Scope03(unittest.TestCase):
    def test_predecessor_and_disjointness(self):
        self.assertEqual(s.h.pin(Path(s.predecessor.__file__).read_bytes())["git_blob"],s.PREDECESSOR_BLOB)
        self.assertFalse(set(s.SCOPE)&(set(s.predecessor.SCOPE)|set(s.h.SCOPE)))
        self.assertEqual(sum(v[2] for v in s.SCOPE.values()),1729)
        self.assertEqual({v[1] for v in s.SCOPE.values()},set(s.SELECTED_PINS))

    def test_overlap_rejected_before_read(self):
        with patch.object(s,"SCOPE",s.predecessor.SCOPE):
            with self.assertRaisesRegex(ValueError,"scope_overlap"):
                s.verify_scope(Path("/does-not-exist"))

    def test_failed_preparation_restores_predecessor(self):
        scope, main = s.predecessor.SCOPE, s.h.MAIN
        def fail(*args):
            self.assertEqual(s.predecessor.SCOPE,s.SCOPE)
            self.assertEqual(s.h.MAIN,s.MAIN)
            raise ValueError("failure")
        with patch.object(s,"verify_scope"), patch.object(s.predecessor,"prepare",side_effect=fail):
            with self.assertRaisesRegex(ValueError,"failure"):
                s.prepare(None,None,None)
        self.assertIs(s.predecessor.SCOPE,scope)
        self.assertEqual(s.h.MAIN,main)

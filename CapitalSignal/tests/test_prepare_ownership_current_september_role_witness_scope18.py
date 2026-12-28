import unittest
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope18 as m
class Scope18Test(unittest.TestCase):
    def test_no_admitted_manifest_when_evidence_missing(self):
        with self.assertRaisesRegex(ValueError,"manifest_scope"): m.hold_manifest([],[],"a"*64)
    def test_source_role_boundaries(self):
        c=m.role.classify_role
        self.assertEqual(c(source_verified=True,report_type=m.role.FULL,declarations={},raw_literals=[]),"clear_role_only")
        self.assertEqual(c(source_verified=True,report_type=m.role.FULL,declarations={},raw_literals=["0"]),m.EXPECTED_HELD[m.ZERO])
        self.assertEqual(c(source_verified=True,report_type=m.role.PARTIAL,declarations={},raw_literals=[]),"hold_partial_report_scope")
        self.assertEqual(c(source_verified=True,report_type=m.role.FULL,declarations={"1":{"cik":"0001821035","name":"Manager"}},raw_literals=[]),"hold_unresolved_filing_manager_scope")
        self.assertEqual(c(source_verified=True,report_type=m.role.FULL,declarations={},raw_literals=None),"hold_unverified_raw_role_evidence")
    def test_full_denominator(self):
        self.assertEqual(sum(v[1] for v in m.SCOPE.values()),4203)
        self.assertEqual(sum(m.SCOPE[a][1] for a in m.EXPECTED_HELD),1068)
        self.assertEqual(len(m.SCOPE),14)
    def test_manifest_must_read_exact_role_evidence_bytes(self):
        import gzip, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"evidence.gz";p.write_bytes(gzip.compress(b"{}\n",mtime=0))
            with self.assertRaisesRegex(ValueError,"manifest_evidence_byte_scope"):
                m.hold_manifest([{}]*14,[{}]*4203,p)
    def test_scope_prior_nonoverlap(self):
        self.assertFalse(set(m.SCOPE)&(set(m.s.SCOPE)|set(m.prev.SCOPE)))
        self.assertEqual(len(set(m.SCOPE)|set(m.s.SCOPE)|set(m.prev.SCOPE)),20)

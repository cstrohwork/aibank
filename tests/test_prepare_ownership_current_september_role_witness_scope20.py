import gzip, tempfile, unittest
from pathlib import Path
import prepare_ownership_current_september_role_witness_scope20 as m
class Scope20Tests(unittest.TestCase):
    def test_nonoverlap_and_conservation(self):
        self.assertEqual((len(m.ZERO),len(m.SCOPE),sum(x[1] for x in m.SCOPE.values())),(9,10,2966))
        self.assertEqual(sum(m.SCOPE[a][1] for a in m.ZERO),2409)
        self.assertFalse(set(m.SCOPE)&(set(m.s.SCOPE)|set(m.prev.SCOPE)|set(m.scope18.SCOPE)|set(m.scope19.SCOPE)|set(m.p14.SCOPE)|set(m.p15.SCOPE)|set(m.scope13.SCOPE)))
        self.assertFalse(set(m.SCOPE)&set(m.REJECTED_RAW))
    def test_manifest_fails_closed_if_bytes_differ(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'evidence.gz';p.write_bytes(gzip.compress(b'{}\n',mtime=0))
            with self.assertRaisesRegex(ValueError,'manifest_evidence_byte_scope'):
                m.hold_manifest([{}]*10,[{}]*2966,p)
    def test_missing_or_changed_ledger_cannot_clear(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'ledger.gz';p.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError,'current_ledger_pin'):
                m.current_ledger_check(p,{})
    def test_role_literal_is_not_proven_attribution(self):
        c=m.role.classify_role
        self.assertEqual(c(source_verified=True,report_type=m.role.FULL,declarations={},raw_literals=['0']),m.EXPECTED_HELD[next(iter(m.ZERO))])
        self.assertEqual(c(source_verified=True,report_type=m.role.FULL,declarations={'1':{'cik':'0001234567','name':'Manager'}},raw_literals=['1']),m.EXPECTED_HELD[m.DECLARED])
        self.assertEqual(c(source_verified=False,report_type=m.role.FULL,declarations={},raw_literals=[]),'hold_unverified_raw_role_evidence')

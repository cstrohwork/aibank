import gzip, tempfile, unittest
from collections import Counter
from pathlib import Path
import prepare_ownership_current_september_role_witness_scope21 as m

class Scope21Tests(unittest.TestCase):
    def test_nonoverlap_and_conservation(self):
        self.assertEqual((len(m.SCOPE),sum(x[1] for x in m.SCOPE.values())),(10,5656))
        self.assertFalse(set(m.SCOPE)&(set(m.scope20.SCOPE)|set(m.scope20.REJECTED_RAW)|set(m.s.SCOPE)|set(m.prev.SCOPE)|set(m.scope18.SCOPE)|set(m.scope19.SCOPE)|set(m.p14.SCOPE)|set(m.p15.SCOPE)|set(m.scope13.SCOPE)))
        self.assertFalse(set(m.REJECTED_RAW)&(set(m.SCOPE)|set(m.scope20.SCOPE)|set(m.scope20.REJECTED_RAW)))
        for a,c in m.EXPECTED_COUNTS.items():
            m.assert_role_counts(a,Counter(c))

    def test_mixed_scope_cannot_use_single_role_or_clear(self):
        a='0002044885-26-000005'
        for c in [{'hold_declared_reference_not_direct_attribution':964},
                  {'hold_declared_reference_not_direct_attribution':260,'clear_role_only':704},
                  {'hold_declared_reference_not_direct_attribution':261,'hold_unresolved_filing_manager_scope':703}]:
            with self.assertRaisesRegex(ValueError,'exact_role_disposition'):
                m.assert_role_counts(a,Counter(c))

    def test_manifest_fails_closed_if_bytes_differ(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'evidence.gz';p.write_bytes(gzip.compress(b'{}\n',mtime=0))
            with self.assertRaisesRegex(ValueError,'manifest_evidence_byte_scope'):
                m.hold_manifest([{}]*10,[{}]*5656,p)

    def test_current_ledger_wrong_pin(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'ledger.gz';p.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError,'current_ledger_pin'):
                m.current_ledger_check(p,{})

    def test_no_literal_is_not_clear_if_declarations_exist(self):
        c=m.role.classify_role
        d={'1':{'cik':'0001234567','name':'Manager'}}
        self.assertEqual(c(source_verified=True,report_type=m.role.FULL,declarations=d,raw_literals=[]),'hold_unresolved_filing_manager_scope')
        self.assertEqual(c(source_verified=True,report_type=m.role.FULL,declarations=d,raw_literals=['1']),'hold_declared_reference_not_direct_attribution')
        self.assertEqual(c(source_verified=True,report_type='13F COMBINATION REPORT',declarations=d,raw_literals=[]),'hold_partial_report_scope')

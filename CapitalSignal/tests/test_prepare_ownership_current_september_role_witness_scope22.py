import gzip, tempfile, unittest
from collections import Counter
from pathlib import Path
import prepare_ownership_current_september_role_witness_scope22 as m

class Scope22Tests(unittest.TestCase):
    def test_nonoverlap_and_conservation(self):
        self.assertEqual((len(m.SCOPE),sum(x[1] for x in m.SCOPE.values())),(19,7893))
        self.assertFalse(set(m.SCOPE)&(set(m.scope20.SCOPE)|set(m.scope20.REJECTED_RAW)|set(m.scope21.SCOPE)|set(m.scope21.REJECTED_RAW)|set(m.s.SCOPE)|set(m.prev.SCOPE)|set(m.scope18.SCOPE)|set(m.scope19.SCOPE)|set(m.p14.SCOPE)|set(m.p15.SCOPE)|set(m.scope13.SCOPE)))
        self.assertFalse(set(m.REJECTED_RAW)&(set(m.SCOPE)|set(m.scope20.SCOPE)|set(m.scope20.REJECTED_RAW)|set(m.scope21.SCOPE)|set(m.scope21.REJECTED_RAW)))
        for a,c in m.EXPECTED_COUNTS.items():
            m.assert_role_counts(a,Counter(c))

    def test_mixed_scope_cannot_use_single_role_or_clear(self):
        a='0002085853-26-001335'
        for c in [{'hold_declared_reference_not_direct_attribution':69},
                  {'hold_declared_reference_not_direct_attribution':18,'clear_role_only':51},
                  {'hold_declared_reference_not_direct_attribution':19,'hold_unresolved_filing_manager_scope':50}]:
            with self.assertRaisesRegex(ValueError,'exact_role_disposition'):
                m.assert_role_counts(a,Counter(c))

    def test_manifest_fails_closed_if_bytes_differ(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'evidence.gz';p.write_bytes(gzip.compress(b'{}\n',mtime=0))
            with self.assertRaisesRegex(ValueError,'manifest_evidence_byte_scope'):
                m.hold_manifest([{}]*18,[{}]*7829,p)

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

    def test_namespace_prescreen(self):
        raw=b"""<DOCUMENT>
<TYPE>INFORMATION TABLE
<XML><n1:informationTable xmlns:n1="http://www.sec.gov/edgar/document/thirteenf/informationtable"><n1:infoTable><n1:otherManager>1</n1:otherManager></n1:infoTable></n1:informationTable></XML>
</DOCUMENT>"""
        self.assertEqual(m.manager_element_counts(raw),(1,0))
        self.assertEqual(m.manager_element_counts(raw.replace(b'n1:',b'').replace(b'xmlns:n1=',b'xmlns=')),(1,1))
        with self.assertRaises(ValueError):m.manager_element_counts(raw.replace(b'/thirteenf/',b'/wrong/'))

    def test_clear_role_is_not_admission(self):
        a='0001628280-26-068135'
        m.assert_role_counts(a,Counter(clear_role_only=3279))
        with self.assertRaises(ValueError):m.assert_role_counts(a,Counter(clear_role_only=3278,hold_partial_report_scope=1))

    def test_quarantine_conservation(self):
        self.assertEqual(m.TUPLE_REJECT,{'0001928877-26-000010':{3,4,10,32,36,39,54}})
        self.assertEqual(sum(m.SCOPE[a][1] for a in m.TUPLE_REJECT),64)
        self.assertEqual(len(m.ZERO),7)
        self.assertEqual(sum(m.SCOPE[a][1] for a in m.ZERO),471)

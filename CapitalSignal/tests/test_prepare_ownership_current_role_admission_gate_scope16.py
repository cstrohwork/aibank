import unittest
import prepare_ownership_current_role_admission_gate_scope16 as m

class SourceRoleGateTest(unittest.TestCase):
    def check(self, literals, roles=None, report=m.FULL, verified=True):
        return m.classify_role(source_verified=verified,report_type=report,declarations={} if roles is None else roles,raw_literals=literals)
    def test_missing_cache_field_not_raw_absence(self):
        self.assertEqual(self.check(None),"hold_unverified_raw_role_evidence")
        self.assertEqual(self.check([],verified=False),"hold_unverified_raw_role_evidence")
        self.assertEqual(self.check([],verified="true"),"hold_unverified_raw_role_evidence")
    def test_zero_is_not_absence_or_valid_sequence(self):
        self.assertEqual(self.check(["0"]),"hold_zero_reference_not_valid_sequence")
        self.assertEqual(self.check([]),"clear_role_only")
    def test_declared_reference_not_direct_attribution(self):
        roles={"1":{"cik":"0000000123","name":"Manager"}}
        self.assertEqual(self.check(["1"],roles),"hold_declared_reference_not_direct_attribution")
        self.assertEqual(self.check([],roles),"hold_unresolved_filing_manager_scope")
        self.assertEqual(self.check(["1"],roles,m.PARTIAL),"hold_partial_report_scope")
        self.assertEqual(self.check([],{},m.PARTIAL),"hold_partial_report_scope")
    def test_malformed_undeclared_duplicate(self):
        roles={"1":{"cik":"0000000123","name":"Manager"}}
        self.assertEqual(self.check(["1,1"],roles),"hold_duplicate_reference")
        self.assertEqual(self.check(["2"],roles),"hold_undeclared_reference")
        for x in ("00"," 0","1;2","1,,2","","1,"):
            self.assertEqual(self.check([x],roles),"hold_malformed_reference")
        self.assertEqual(self.check(["1","2"],roles),"hold_invalid_reference_cardinality")
        self.assertEqual(self.check(["1"],{"0":{"cik":"0000000123","name":"Bad"}}),"hold_invalid_manager_declarations")
    def test_scope_join_requires_source_key_and_exact_normalized_pin(self):
        e={"accession":"0000000001-26-000001","source_row":1,"normalized_sha256":"a"*64,
           "source_verified":True,"report_type":m.FULL,"declarations":{},"raw_manager_literals":[]}
        self.assertEqual(m.role_join_disposition(e,e),"clear_role_only")
        self.assertEqual(m.role_join_disposition(e,None),"hold_missing_source_role_witness")
        for k,v in (("source_row",2),("normalized_sha256","b"*64),("accession","0000000002-26-000001")):
            self.assertEqual(m.role_join_disposition(dict(e,**{k:v}),e),"hold_source_role_key_or_pin_mismatch")
        with self.assertRaisesRegex(ValueError,"duplicate_source_role_key"):
            m.unique_evidence([e,e])
    def test_untrusted_declaration_type_fails_closed(self):
        self.assertEqual(self.check(["1"],{"1":{"cik":None,"name":"Manager"}}),"hold_invalid_manager_declarations")
    def test_receipt_and_evidence_pin_reject_mutation(self):
        import tempfile
        from pathlib import Path
        import json
        r={"accession":"0000000001-26-000001","source_row":1,"normalized_sha256":"a"*64,
           "source_verified":True,"report_type":m.FULL,"declarations":{},"raw_manager_literals":[],
           "canonical_eligible":False,"role_gate_status":"clear_role_only"}
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/"receipt.json",Path(d)/"role_evidence.jsonl.gz"
            pin=m.write_rows(b,[r])
            receipt={"status":"nonproduction_role_gate_handoff_not_canonical","policy_version":"source-role-v1",
                "output_pins":{"role_evidence":pin},"bounded_source_denominator":1,"role_decisions":{"clear_role_only":1}}
            a.write_bytes(m.stable(receipt)+b"\n");digest=m.sha(a.read_bytes())
            self.assertEqual(len(m.load_pinned_evidence(a,b,digest)),1)
            b.write_bytes(b.read_bytes()+b"x")
            with self.assertRaisesRegex(ValueError,"role_evidence_pin"):
                m.load_pinned_evidence(a,b,digest)
            with self.assertRaisesRegex(ValueError,"role_receipt_pin"):
                m.load_pinned_evidence(a,b,"0"*64)

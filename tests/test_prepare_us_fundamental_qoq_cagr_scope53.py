"""Regression-only synthetic fixtures. Actual retained-source replay is separate."""
import copy
import sys
import unittest
from decimal import Decimal
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_qoq_cagr_scope53 as m

class Scope53Tests(unittest.TestCase):
    def setUp(self):
        self.fact=dict(cik="0000000001",accession="0000000001-26-000001",form="10-Q",filed="2026-11-01",unit="USD",value=10,start_date="2026-07-01",end_date="2026-09-30")
        self.entry=dict(cik=self.fact["cik"],accession=self.fact["accession"],form="10-Q",filing_date=self.fact["filed"],status="archived",raw_file="fixture",sha256="a"*64,raw_bytes=10,archive_bytes=8,release_asset_sha256="b"*64,release_asset_url="fixture",source="fixture")
        self.ledger={self.fact["accession"]:self.entry}
        self.item=dict(kind="normalized_observation",payload=dict(unit="USD",inputs=[self.fact]))
        self.eid=m.core.sha(self.item)
        self.ev={self.eid:self.item}
        self.row=dict(cik=self.fact["cik"],period_type="quarterly",period_end="2026-09-30",calculation="margin",metric="fixture",status="available",operand_roles={"numerator":self.eid,"revenue_denominator":self.eid},input_ids=[self.eid])
    def test_exact_document_dedup_distinct_roles(self):
        docs,slots=m.packetize([self.row],self.ev,self.ledger)
        self.assertEqual((len(docs),len(slots)),(1,1))
        self.assertEqual((docs[0]["unique_raw_facts"],docs[0]["role_binding_count"]),(1,2))
        self.assertTrue(slots[0]["all_retained_pointers_present"])
        self.assertFalse(slots[0]["canonical_eligible"])
    def test_absent_ledger(self):
        d,s=m.packetize([self.row],self.ev,{})
        self.assertEqual(d[0]["archive_review"]["status"],"accession_not_listed_in_exact_retained_ledger")
        self.assertFalse(s[0]["all_retained_pointers_present"])
    def test_ledger_mismatch(self):
        self.entry["cik"]="wrong"
        self.assertEqual(m.archive_status(self.fact,self.ledger)["status"],"ledger_identity_mismatch_held")
    def test_ledger_pending(self):
        self.entry["status"]="pending"
        self.assertEqual(m.archive_status(self.fact,self.ledger)["status"],"ledger_entry_not_archived")
    def test_missing_and_invalid_pointer(self):
        self.entry["sha256"]="invalid"
        self.assertEqual(m.archive_status(self.fact,self.ledger)["status"],"archive_pointer_invalid_digest_held")
        del self.entry["raw_file"]
        self.assertEqual(m.archive_status(self.fact,self.ledger)["status"],"archive_pointer_incomplete_held")
    def test_duplicate_slot(self):
        with self.assertRaises(ValueError):m.packetize([self.row,self.row],self.ev,self.ledger)
    def test_role_not_in_inputs(self):
        self.row["input_ids"]=[]
        with self.assertRaises(ValueError):m.packetize([self.row],self.ev,self.ledger)
    def test_tampered_evidence(self):
        self.fact["value"]=1
        with self.assertRaises(ValueError):m.packetize([self.row],self.ev,self.ledger)
    def test_observed_support_and_chain(self):
        item=copy.deepcopy(self.item);item["payload"]["inputs"][0]["value"]=20
        fid=m.core.sha(item);self.ev[fid]=item
        self.row["input_ids"].append(fid)
        d,s=m.packetize([self.row],self.ev,self.ledger)
        self.assertEqual((s[0]["unique_raw_facts"],s[0]["role_bindings"]),(2,3))
        self.assertEqual(m.flatten_roles({"chain":["a","b"],"single":"c"}),[("chain",0,"a"),("chain",1,"b"),("single",0,"c")])
        with self.assertRaises(ValueError):m.flatten_roles({"chain":[]})
    def test_held_rows_never_packetized(self):
        self.row["status"]="held"
        self.assertEqual(m.packetize([self.row],self.ev,self.ledger),([],[]))
    def test_original_matches_agree(self):
        self.assertEqual(m.matched_value({"status":m.MATCH,"occurrences":[{"numeric_value":"10"},{"numeric_value":"10.00"}]}),Decimal(10))
        self.assertIsNone(m.matched_value({"status":m.MATCH,"occurrences":[{"numeric_value":"10"},{"numeric_value":"11"}]}))
        self.assertIsNone(m.matched_value({"status":"held","occurrences":[{"numeric_value":"10"}]}))
    def test_original_margin_statuses(self):
        for n in ("2","-2"):
            self.assertEqual(m.original_margin(Decimal(n),Decimal(4),float(Decimal(n)/4))[1],"retained_original_exact_context_margin_arithmetic_match")
        self.assertEqual(m.original_margin(Decimal(2),Decimal(0),0)[1],"held_original_nonpositive_or_invalid_denominator")
        self.assertEqual(m.original_margin(None,Decimal(4),0)[1],"held_original_operand_not_exact")
        self.assertEqual(m.original_margin(Decimal(2),Decimal(4),0)[1],"held_original_margin_arithmetic_conflict")
    def test_exact_evidence_hash(self):
        dst={};m.merge_evidence(dst,self.ev);m.merge_evidence(dst,copy.deepcopy(self.ev))
        self.assertEqual(len(dst),1)
        with self.assertRaises(ValueError):m.merge_evidence(dst,{self.eid:{"bad":1}})

if __name__=="__main__":unittest.main()

"""Regression tests for scope51's original-review packets; fixtures are synthetic only."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_cashflow_review_witness_scope51 as m

class PacketTests(unittest.TestCase):
    def setUp(self):
        self.cik="0000000001";self.acc="0000000001-26-000001"
        self.f=dict(cik=self.cik,metric="revenue",unit="USD",value=10,accession=self.acc,form="10-Q",filed="2026-05-01",start_date="2026-01-01",end_date="2026-03-31",taxonomy="us-gaap",tag="Revenue",fiscal_year=2026,fiscal_period="Q1",frame="")
        self.e=dict(kind="normalized_observation",payload=dict(metric="revenue",unit="USD",start_date="2026-01-01",end_date="2026-03-31",value=10,method="reported",inputs=[self.f]))
        self.ledger={self.acc:dict(accession=self.acc,cik=self.cik,form="10-Q",filing_date="2026-05-01",status="archived",raw_file="fixture",sha256="fixture",archive_bytes=123)}
    def packet(self, repeat=False, held=False):
        eid=m.core.sha(self.e);candidate=dict(status="held" if held else "cache_corroborated_pending_original_review",revenue_anchor_roles={"current":eid},raw_operand_roles={})
        rows=[dict(period_type="quarter",metric="ocf_yoy",review_candidate=candidate)]
        if repeat:rows.append(dict(period_type="ttm",metric="ocf",review_candidate=candidate))
        return m.source_review_packet(self.cik,rows,{eid:self.e},self.ledger)
    def test_dedup_exact_fact_two_bindings_and_no_auth(self):
        docs,n,b=self.packet(True)
        self.assertEqual((len(docs),n,b),(1,1,2))
        self.assertEqual(docs[0]["facts"][0]["expected_cached_input"],self.f)
        self.assertEqual(docs[0]["archive_witness"]["status"],"retained_archive_pointer_present_not_authenticated")
        self.assertFalse(docs[0]["original_filing_authenticated"])
    def test_held_excluded(self):
        self.assertEqual(self.packet(held=True),([],0,0))
    def test_bad_identity(self):
        self.f["cik"]="0000000002"
        with self.assertRaisesRegex(ValueError,"literal identity"):self.packet()
    def test_bad_native_unit(self):
        self.f["unit"]="EUR"
        with self.assertRaisesRegex(ValueError,"literal identity"):self.packet()
    def test_bad_period(self):
        self.f["start_date"]="2026-02-01"
        with self.assertRaisesRegex(ValueError,"literal identity"):self.packet()
    def test_future_filed_date(self):
        self.f["filed"]="2027-01-01"
        with self.assertRaisesRegex(ValueError,"accession/as-of"):self.packet()
    def test_absent_archive_explicit(self):
        self.ledger={}
        self.assertEqual(self.packet()[0][0]["archive_witness"]["status"],"accession_not_listed_in_exact_retained_ledger")
    def test_conflicting_archive_explicit(self):
        self.ledger[self.acc]["filing_date"]="2026-05-02"
        self.assertEqual(self.packet()[0][0]["archive_witness"]["status"],"ledger_identity_form_date_conflict")
    def test_no_archive_pointer(self):
        self.ledger[self.acc]["raw_file"]=None
        self.assertEqual(self.packet()[0][0]["archive_witness"]["status"],"retained_archive_pointer_incomplete")
    def test_rank_exact(self):
        o=[{"cik":"unscoped"} for _ in range(207)];i=0
        for a,b in m.RANK_RANGES:
            for j in range(a-1,b):o[j]={"cik":m.SCOPE[i]};i+=1
        r={"review_prioritization":{"candidate_order":o}};m.verify_rank(r)
        o[16],o[17]=o[17],o[16]
        with self.assertRaisesRegex(ValueError,"rank nonoverlap"):m.verify_rank(r)
if __name__=="__main__":unittest.main()

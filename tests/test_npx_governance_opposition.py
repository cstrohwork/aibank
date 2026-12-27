"""Regression tests for independent proposal and management voting semantics."""
import hashlib
import unittest
from test_npx_vote_classification import raw_with_split, ACC
import npx_voting as n
import npx_governance_export as exporter

def raw(*splits):
    from decimal import Decimal
    total=str(sum(Decimal(q) for _,q,_ in splits))
    data=raw_with_split(total,[(d,q) for d,q,_ in splits])
    start=data.index(b"<vote><voteRecord>")
    end=data.index(b"</vote>",start)+len(b"</vote>")
    body=b"".join((f"<voteRecord><howVoted>{d}</howVoted><sharesVoted>{q}</sharesVoted>"+
                   (f"<managementRecommendation>{m}</managementRecommendation>" if m is not None else "")+
                   "</voteRecord>").encode() for d,q,m in splits)
    return data[:start]+b"<vote>"+body+b"</vote>"+data[end:]

class OppositionTest(unittest.TestCase):
    def load(self,data):
        db=n.open_db(":memory:")
        self.addCleanup(db.close)
        n.inventory(db,[(ACC,dict(cik="1",name="Example",form="N-PX",filing_date="2026-08-20",
            source="fixture",status="archived",sha256=hashlib.sha256(data).hexdigest()))])
        n.ingest(db,ACC,data)
        return db
    def rates(self,db,view="annual_governance_proposal_opposition"):
        return db.execute(f"SELECT against_proposal_rate,against_management_rate,management_alignment_rate,management_alignment_coverage FROM {view}").fetchall()
    def test_against_proposal_can_align_with_management(self):
        db=self.load(raw(("AGAINST","75","FOR"),("FOR","25","AGAINST")))
        self.assertEqual(self.rates(db),[(.75,.25,.75,1.)])
    def test_against_management_not_inferred_from_how_voted(self):
        db=self.load(raw(("FOR","70","AGAINST"),("ABSTAIN","20","FOR"),("WITHHOLD","10","AGAINST")))
        self.assertEqual(self.rates(db),[(0.,.8,.2,1.)])
    def test_no_recommendation_and_missing_are_distinct(self):
        db=self.load(raw(("AGAINST","20","FOR"),("FOR","30","AGAINST"),("ABSTAIN","35","NONE"),("FOR","15",None)))
        self.assertEqual(self.rates(db),[(.2,.6,.4,.5)])
        self.assertEqual(db.execute("SELECT no_recommendation_shares,unknown_management_shares,management_alignment_denominator FROM annual_governance_proposal_opposition").fetchone(),(35.,15.,50.))
    def test_unavailable_and_zero_vote_are_not_zero_opposition(self):
        for data,expected in [(raw(("FOR","100","NONE")),(0.,None,None,0.)),
            (raw_with_split("0",[]),(None,None,None,None)),
            (raw(("TAKE NO ACTION","100","AGAINST")),(None,None,None,None))]:
            self.assertEqual(self.rates(self.load(data)),[expected])
    def test_frequency_is_not_binary_proposal(self):
        db=self.load(raw(("ONE YEAR","100","AGAINST")))
        self.assertEqual(self.rates(db),[(None,1.,0.,1.)])
    def test_share_weighted_not_average_and_topics_not_double_counted(self):
        a=raw(("FOR","90","FOR"),("AGAINST","10","AGAINST"))
        b=raw(("AGAINST","300","FOR"))
        row=b.split(b"<proxyTable>",1)[1].split(b"</proxyTable>",1)[0]
        db=self.load(a.replace(b"</proxyVoteTable>",b"<proxyTable>"+row+b"</proxyTable></proxyVoteTable>"))
        expected=(310/400,10/400,390/400,1.)
        self.assertEqual(self.rates(db,"annual_governance_opposition_by_investor_security"),[expected])
        self.assertEqual(self.rates(db,"annual_governance_opposition_by_investor"),[expected])
        self.assertEqual(self.rates(db,"annual_governance_opposition_by_topic"),[expected,expected])
        self.assertEqual(db.execute("SELECT signal_status,activism_risk_status FROM annual_activism_governance_signal").fetchone(),("historical_dissent_observed","not_scored"))
    def test_amendment_gate_preserves_as_filed(self):
        db=self.load(raw(("FOR","100","FOR")))
        n.inventory(db,[("0000000001-26-000002",dict(cik="1",name="Example",form="N-PX/A",filing_date="2026-08-21",source="fixture",status="discovered",sha256=None))])
        self.assertEqual(self.rates(db),[])
        self.assertEqual(self.rates(db,"as_filed_proposal_opposition"),[(0.,0.,1.,1.)])
        self.assertEqual(db.execute("SELECT count(*) FROM annual_activism_governance_signal").fetchone(),(0,))
    def test_export_scoped_and_no_risk_score(self):
        db=self.load(raw(("AGAINST","100","FOR")))
        result=exporter.export(db,"2026-06-30",["cik:0000000001"],["cusip:67066G104"])
        self.assertEqual(result["security"][0]["against_proposal_rate"],1.)
        self.assertEqual(result["activism"][0]["signal_status"],"no_dissent_in_covered_votes")
        self.assertEqual(result["activism"][0]["activism_risk_status"],"not_scored")
        self.assertEqual(len(result["proposals"]),1)
        self.assertEqual(len(result["topics"]),2)
        self.assertEqual(exporter.export(db,"2025-06-30",["cik:0000000001"],["cusip:67066G104"])["security"],[])
        with self.assertRaises(ValueError): exporter.export(db,"2026-06-30",[],[])
    def test_missing_classification_and_numeric_failure(self):
        db=self.load(raw(("FOR","60","FOR"),("AGAINST","40","AGAINST")))
        db.execute("DELETE FROM vote_split_classifications WHERE split_ordinal=2")
        self.assertEqual(self.rates(db),[(None,None,None,None)])
        with self.assertRaisesRegex(ValueError,"reconcile"):
            self.load(raw_with_split("100",[("AGAINST","50")]))
if __name__=="__main__": unittest.main()

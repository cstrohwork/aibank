"""Classification, migration, and exact-denominator regression tests."""
import hashlib
import io
import pathlib
import sqlite3
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_voting as n
import npx_reconciliation_audit as review
from test_npx_voting import filing

ACC="0000000001-26-000001"
def votes(*rows):
    return [{"howVoted":d,"sharesVoted":q} for d,q in rows]

def raw_with_split(total, splits, loan="0"):
    raw=filing()
    start=raw.index(b"<vote><voteRecord>")
    end=raw.index(b"</vote>",start)+len(b"</vote>")
    body=b"".join(f"<voteRecord><howVoted>{d}</howVoted><sharesVoted>{q}</sharesVoted><managementRecommendation>NONE</managementRecommendation></voteRecord>".encode() for d,q in splits)
    return (raw[:start]+(b"<vote>"+body+b"</vote>" if splits else b"")+raw[end:]).replace(b"<sharesVoted>100</sharesVoted>",f"<sharesVoted>{total}</sharesVoted>".encode(),1).replace(b"<sharesOnLoan>10</sharesOnLoan>",f"<sharesOnLoan>{loan}</sharesOnLoan>".encode(),1)

class ClassificationTest(unittest.TestCase):
    def db_and_load(self,raw):
        db=n.open_db(":memory:")
        self.addCleanup(db.close)
        n.inventory(db,[(ACC,{"cik":"1","name":"Example","form":"N-PX","filing_date":"2026-08-20","source":"fixture","status":"archived","sha256":hashlib.sha256(raw).hexdigest()})])
        n.ingest(db,ACC,raw)
        return db

    def test_classification_exact_types(self):
        raw=raw_with_split("75",[("FOR","60"),("AGAINST","10"),("ABSTAIN","3"),("WITHHOLD","2")],"5")
        db=self.db_and_load(raw)
        directions=dict(db.execute("SELECT classification,classified_shares FROM annual_vote_classifications WHERE evidence_kind='vote_split'"))
        self.assertEqual(directions,{"FOR":"60","AGAINST":"10","ABSTAIN":"3","WITHHOLD":"2"})
        self.assertEqual(db.execute("SELECT reconciliation_status,trusted_voted,eligible_shares,participation_rate FROM annual_vote_participation").fetchone(),("reconciled","75",None,None))
        self.assertEqual(db.execute("SELECT classification,classified_shares FROM annual_vote_classifications WHERE evidence_kind='as_filed_loaned'").fetchone(),("LOANED_NOT_RECALLED","5"))

    def test_support_and_abstention_among_cast(self):
        db=self.db_and_load(raw_with_split("75",[("FOR","60"),("AGAINST","10"),("ABSTAIN","5")]))
        self.assertEqual(db.execute("SELECT for_share_of_cast,against_share_of_cast,abstain_share_of_cast,withhold_share_of_cast FROM annual_proposal_direction_rates").fetchone(),(60/75,10/75,5/75,0))
        freq=self.db_and_load(raw_with_split("100",[("ONE YEAR","100")]))
        self.assertEqual(freq.execute("SELECT count(*) FROM annual_proposal_direction_rates").fetchone(),(0,))
    def test_explicit_no_vote_unknown_share_count(self):
        db=self.db_and_load(raw_with_split("0",[("No Vote","0")],"10"))
        self.assertEqual(db.execute("SELECT explicit_no_vote,eligible_not_voted,participation_rate FROM annual_vote_participation").fetchone(),(1,None,None))
        self.assertEqual(db.execute("SELECT classification,classified_shares FROM annual_vote_classifications WHERE evidence_kind='vote_split'").fetchone(),("NOT_VOTED",None))

    def test_zero_without_vote_detail(self):
        db=self.db_and_load(raw_with_split("0",[]))
        self.assertEqual(db.execute("SELECT reconciliation_status,trusted_voted,eligible_not_voted FROM annual_vote_participation").fetchone(),("zero_voted","0",None))
        self.assertEqual(db.execute("SELECT classification,classified_shares FROM annual_vote_classifications WHERE evidence_kind='zero_reported_voted_no_direction'").fetchone(),("NOT_VOTED",None))

    def test_no_vote_positive_amount_is_not_non_vote_shares(self):
        m=n.vote_metrics("100","0",votes(("No Vote","100")))
        self.assertEqual(m["status"],"unresolved_direction")
        self.assertEqual(m["split_classifications"],[("UNRESOLVED","100")])
        self.assertIsNone(m["trusted_voted"])
        self.assertEqual(m["unresolved_direction_shares"],"100")
    def test_missing_detail_and_ambiguous_direction(self):
        self.assertEqual(n.vote_metrics("1963","0",[])["status"],"missing_vote_detail")
        for d in ("NONE","","TAKE NO ACTION"):
            m=n.vote_metrics("10","0",votes((d,"10")))
            self.assertEqual(m["status"],"unresolved_direction")
            self.assertEqual(m["unresolved_direction_shares"],"10")
    def test_frequency_votes(self):
        for direction,expected in [("ONE YEAR","ONE_YEAR"),("1 YEAR","ONE_YEAR"),("2 YEARS","TWO_YEARS"),("THREE YEARS","THREE_YEARS")]:
            m=n.vote_metrics("1.5","0",votes((direction,"1.5")))
            self.assertEqual(m["status"],"reconciled")
            self.assertEqual(m["split_classifications"],[(expected,"1.5")])
    def test_original_exceptions_remain_numeric_mismatch(self):
        # Dec 24 source records: HC row 13420, SouthState row 63, Knott row 46.
        for total,detail in [("3926","1963"),("123408","194"),("1600","0"),("27","0"),("502","2")]:
            m=n.vote_metrics(total,"0",votes(("FOR",detail)))
            self.assertEqual(m["status"],"numeric_mismatch")
            self.assertIsNone(m["trusted_voted"])
            self.assertIsNone(m["unresolved_direction_shares"])
            self.assertEqual(m["explicit_no_vote"],0)
            with self.assertRaisesRegex(ValueError,"split shares do not reconcile"):
                n.parse(raw_with_split(total,[("FOR",detail)]))
    def test_eligibility_requires_verified_source_and_calculates(self):
        db=self.db_and_load(raw_with_split("75",[("FOR","60"),("AGAINST","10"),("ABSTAIN","5")]))
        args=(db,ACC,1,"100","2026-05-15","https://example.invalid/verified-record","a"*64,"fixture exact proposal")
        with self.assertRaisesRegex(ValueError,"verified exact-scope"):
            n.record_vote_eligibility(*args,"record_date_voting_entitlement")
        with self.assertRaisesRegex(ValueError,"source kind"):
            n.record_vote_eligibility(*args,"quarter_end_holdings",scope_verified=True)
        n.record_vote_eligibility(*args,"record_date_voting_entitlement",scope_verified=True)
        row=db.execute("SELECT eligible_shares,eligible_not_voted,participation_rate,eligible_non_vote_rate FROM annual_vote_participation").fetchone()
        self.assertEqual(row,("100","25",.75,.25))
        self.assertEqual(db.execute("SELECT participation_rate,covered_participation_rate,eligible_covered_proposals FROM annual_participation_by_security").fetchone(),(.75,.75,1))
        self.assertEqual(db.execute("SELECT participation_rate FROM annual_participation_by_investor").fetchone(),(.75,))
        self.assertEqual(db.execute("SELECT classified_shares FROM annual_vote_classifications WHERE evidence_kind='verified_eligibility_difference'").fetchone(),("25",))
        with self.assertRaises(sqlite3.IntegrityError):
            n.record_vote_eligibility(*args,"record_date_voting_entitlement",scope_verified=True)
    def test_unverified_annual_rate_unavailable_and_coverage_partial(self):
        raw=raw_with_split("75",[("FOR","75")])
        # Two distinct proposal rows in an accession, denominator verified for only one.
        row=raw.split(b"<proxyTable>",1)[1].split(b"</proxyTable>",1)[0]
        raw=raw.replace(b"</proxyVoteTable>",b"<proxyTable>"+row.replace(b"Example proposal",b"Second proposal")+b"</proxyTable></proxyVoteTable>")
        db=self.db_and_load(raw)
        n.record_vote_eligibility(db,ACC,1,"100","2026-05-15","https://example.invalid/verified-record","a"*64,"fixture", "record_date_voting_entitlement",scope_verified=True)
        self.assertEqual(db.execute("SELECT proposals,eligible_covered_proposals,covered_participation_rate,participation_rate FROM annual_participation_by_security").fetchone(),(2,1,.75,None))
    def test_bad_eligibility_and_zero_denominator(self):
        db=self.db_and_load(raw_with_split("75",[("FOR","75")]))
        with self.assertRaisesRegex(ValueError,"eligible shares"):
            n.record_vote_eligibility(db,ACC,1,"74","2026-05-15","https://example.invalid/verified-record","a"*64,"fixture","record_date_voting_entitlement",scope_verified=True)
        with self.assertRaisesRegex(ValueError,"record date"):
            n.record_vote_eligibility(db,ACC,1,"100","2026-07-15","https://example.invalid/verified-record","a"*64,"fixture","record_date_voting_entitlement",scope_verified=True)
        zero=self.db_and_load(raw_with_split("0",[]))
        n.record_vote_eligibility(zero,ACC,1,"0","2026-05-15","https://example.invalid/verified-record","a"*64,"fixture","record_date_voting_entitlement",scope_verified=True)
        self.assertEqual(zero.execute("SELECT participation_rate,eligible_not_voted FROM annual_vote_participation").fetchone(),(None,"0"))
    def test_backfill_idempotent_preserves_raw(self):
        db=self.db_and_load(raw_with_split("100",[("FOR","100")]))
        before=db.execute("SELECT * FROM proposals").fetchall()
        db.execute("DELETE FROM vote_split_classifications")
        db.execute("DELETE FROM proposal_vote_metrics")
        db.commit()
        self.assertEqual(db.execute("SELECT reconciliation_status FROM as_filed_vote_participation").fetchone(),("not_classified",))
        self.assertEqual(n.backfill_vote_metrics(db,1),1)
        self.assertEqual(n.backfill_vote_metrics(db,1),0)
        self.assertEqual(db.execute("SELECT * FROM proposals").fetchall(),before)
        self.assertEqual(db.execute("SELECT reconciliation_status FROM annual_vote_participation").fetchone(),("reconciled",))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
    def test_kdp_issuer_lookup_distinct_from_nvda(self):
        raw=raw_with_split("100",[("FOR","100")]).replace(b"NVIDIA",b"KEURIG DR PEPPER").replace(b"67066G104",b"49271V100")
        db=self.db_and_load(raw)
        self.assertEqual(db.execute("SELECT security_id,trusted_voted,eligible_shares FROM annual_vote_participation WHERE security_id='cusip:49271V100'").fetchone(),("cusip:49271V100","100",None))
    def test_read_only_audit_reports_all_statuses_and_preserves_hold(self):
        raw=raw_with_split("3926",[("FOR","1963")])
        raw=raw.replace(b"<SEC-HEADER>\n",f"<SEC-HEADER>\nACCESSION NUMBER: {ACC}\n".encode())
        result=review.audit(io.BytesIO(raw),ACC,hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["classification_counts"],{"numeric_mismatch":1})
        self.assertEqual(result["exceptions"][0]["vote_classification"]["status"],"numeric_mismatch")
        self.assertIsNone(result["exceptions"][0]["vote_classification"]["trusted_voted"])
        with self.assertRaisesRegex(ValueError,"checksum"):
            review.audit(io.BytesIO(raw),ACC,"0"*64)
    def test_read_only_audit_catches_ambiguous_directions_even_when_shares_match(self):
        raw=raw_with_split("100",[("TAKE NO ACTION","100")])
        raw=raw.replace(b"<SEC-HEADER>\n",f"<SEC-HEADER>\nACCESSION NUMBER: {ACC}\n".encode())
        result=review.audit(io.BytesIO(raw),ACC,hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["counts"],{"numeric_match":1})
        self.assertEqual(result["classification_counts"],{"unresolved_direction":1})
        self.assertEqual(len(result["exceptions"]),1)
        self.assertEqual(result["exceptions"][0]["vote_classification"]["unresolved_direction_shares"],"100")
    def test_independent_annual_amendment_gate(self):
        db=self.db_and_load(raw_with_split("100",[("FOR","100")]))
        n.inventory(db,[("0000000001-26-000002",{"cik":"1","name":"Example","form":"N-PX/A","filing_date":"2026-08-21","source":"fixture","status":"discovered","sha256":None})])
        self.assertEqual(db.execute("SELECT count(*) FROM annual_vote_participation").fetchone()[0],0)
        self.assertEqual(db.execute("SELECT count(*) FROM as_filed_vote_participation").fetchone()[0],1)
        self.assertEqual(db.execute("SELECT count(*) FROM annual_vote_classifications").fetchone()[0],0)
        self.assertGreater(db.execute("SELECT count(*) FROM as_filed_vote_classifications").fetchone()[0],0)

if __name__=="__main__": unittest.main()

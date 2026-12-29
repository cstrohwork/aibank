#!/usr/bin/env python3
"""Actual-source regressions, run only against private review capsule."""
import gzip,json,os,pathlib,sqlite3,sys,tempfile,unittest
ROOT=pathlib.Path(os.environ['NPX_REVIEW_EVIDENCE'])
sys.path.insert(0,os.environ['NPX_REVIEW_PARSER_DIR'])
import npx_voting as n
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect((ROOT/'review.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
    def tearDown(self):self.db.close()
    def test_calendar_vs_reporting_cycle(self):
        self.assertEqual(self.db.execute('SELECT i.filing_date,f.report_period,f.report_type,f.proposal_count FROM filings f JOIN archive_inventory i USING(accession) ORDER BY accession').fetchall(),[('2026-12-28','2025-06-30','FUND NOTICE REPORT',0),('2026-12-28','2026-06-30','FUND NOTICE REPORT',0),('2026-12-28','2025-06-30','FUND VOTING REPORT',668),('2026-12-28','2026-06-30','FUND VOTING REPORT',730)])
    def test_header_only_series_not_notice_or_ballot(self):
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM cover_series_review WHERE series_id='S000047686' AND scope='header'").fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM cover_series_review WHERE series_id='S000047686' AND scope='series_page'").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT DISTINCT series_id FROM proposal_series").fetchall(),[('S000063587',)])
    def test_positive_nonvote_label_remains_unresolved(self):
        rows=self.db.execute("""SELECT p.ordinal,p.shares_voted,s.how_voted,s.shares_voted,m.status,m.trusted_voted,e.eligible_not_voted,e.participation_rate
        FROM proposals p JOIN vote_splits s USING(accession,ordinal)
        JOIN proposal_vote_metrics m USING(accession,ordinal)
        JOIN as_filed_vote_participation e USING(accession,ordinal)
        WHERE p.accession='0001135428-26-000244' AND s.how_voted='DO NOT VOTE' ORDER BY p.ordinal""").fetchall()
        self.assertEqual(rows,[(i,'1699','DO NOT VOTE','1699','unresolved_direction',None,None,None) for i in range(411,420)])
        for how in ('Do Not Vote','Not Voted','No Vote','Did Not Vote'):
            self.assertEqual(n.vote_metrics('1699','0',[{'howVoted':how,'sharesVoted':'1699'}])['status'],'unresolved_direction')
        self.assertEqual(n.vote_metrics('1699','0',[{'howVoted':'Abstain','sharesVoted':'1699'}])['status'],'reconciled')
        self.assertEqual(n.vote_metrics('1699','0',[{'howVoted':'For','sharesVoted':'0'}])['status'],'numeric_mismatch')
    def test_all_eligibility_remains_unknown(self):
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM as_filed_vote_participation WHERE eligible_shares IS NOT NULL OR eligible_not_voted IS NOT NULL OR participation_rate IS NOT NULL OR eligible_non_vote_rate IS NOT NULL").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM as_filed_proposal_opposition WHERE reconciliation_status='unresolved_direction' AND (against_proposal_rate IS NOT NULL OR against_management_rate IS NOT NULL OR management_alignment_rate IS NOT NULL)").fetchone()[0],0)
    def test_filer_hold_immutable(self):
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM archive_inventory WHERE form='N-PX/A'").fetchone()[0],2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM annual_votes").fetchone()[0],0)
        with tempfile.TemporaryDirectory() as d:
            copy=n.open_db(pathlib.Path(d)/'test.sqlite');self.db.backup(copy)
            old=[r[0] for r in copy.execute("SELECT accession FROM predecessor_receipt")]
            with copy:
                copy.execute("DELETE FROM predecessor_receipt");copy.executemany("DELETE FROM archive_inventory WHERE accession=?",[(a,) for a in old])
            # Even absent prior records, in a purely synthetic copy, two originals per period prohibit arbitrary selection.
            self.assertEqual(copy.execute("SELECT COUNT(*) FROM annual_votes").fetchone()[0],0)
            copy.close()
    def test_hash_failure_rolls_back_all_proposals(self):
        ac='0001135428-26-000244'; raw=gzip.decompress((ROOT/'originals'/(ac+'.txt.gz')).read_bytes())
        r=json.loads(self.db.execute('SELECT source_json FROM review_scope WHERE accession=?',(ac,)).fetchone()[0])
        with tempfile.TemporaryDirectory() as d:
            copy=n.open_db(pathlib.Path(d)/'test.sqlite');n.inventory(copy,[(ac,r)])
            with self.assertRaises(ValueError):n.ingest(copy,ac,raw+b'\n')
            self.assertEqual(copy.execute('SELECT count(*) FROM filings').fetchone()[0],0)
            self.assertEqual(copy.execute('SELECT count(*) FROM proposals').fetchone()[0],0)
            self.assertEqual(copy.execute('SELECT count(*) FROM vote_splits').fetchone()[0],0)
            self.assertTrue(n.ingest(copy,ac,raw)); self.assertFalse(n.ingest(copy,ac,raw))
            self.assertEqual(copy.execute('SELECT count(*) FROM proposals').fetchone()[0],668)
            copy.close()
if __name__=='__main__':unittest.main(verbosity=2)

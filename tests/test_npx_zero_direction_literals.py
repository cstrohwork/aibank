"""Exact source witness regressions for conservative zero-only N-PX aliases."""
import json, pathlib, sqlite3, sys, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_voting as n
W=json.loads(pathlib.Path(__file__).with_name('npx_zero_direction_witness.json').read_text())['witnesses']
def split(label,qty):return {'howVoted':label,'sharesVoted':qty,'managementRecommendation':'NONE'}
class TestZeroDirection(unittest.TestCase):
    def test_actual_source_rows(self):
        for w in W:
            with self.subTest(w=w['accession']+':'+str(w['ordinal'])):
                f=w['fields'];m=n.vote_metrics(f['sharesVoted'],f.get('sharesOnLoan'),w['split_raw_fields'])
                self.assertEqual(m['split_classifications'],[(w['expected_candidate_classification'],'0')])
                self.assertEqual(m['status'],'zero_voted');self.assertEqual(m['trusted_voted'],'0')
                self.assertEqual(m['explicit_no_vote'],int(w['expected_candidate_classification']=='NOT_VOTED'))
    def test_positive_unknown_mixed_still_unresolved(self):
        for l in ('DO NOT VOTE','NO SHARES VOTED'):
            for parent,splits,status in (
                ('1699',[split(l,'1699')],'unresolved_direction'),
                ('1699',[split(l,'0')],'numeric_mismatch'),
                ('0',[split(l,None)],'missing_vote_detail'),
                (None,[split(l,'0')],'missing_reported_total'),
                ('2',[split(l,'0'),split('FOR','2')],'reconciled'),
                ('0',[split(l,'0'),split('FOR','1')],'numeric_mismatch')):
                m=n.vote_metrics(parent,'0',splits)
                self.assertEqual(m['status'],status)
                self.assertNotIn('NOT_VOTED',[c for c,_ in m['split_classifications']])
    def test_no_implicit_eligibility_or_opposition(self):
        db=sqlite3.connect(':memory:');db.executescript(n.SCHEMA.read_text())
        a='0001580642-26-007805';w=W[0];f=w['fields'];sp=w['split_raw_fields'][0];o=w['ordinal']
        db.execute('INSERT INTO archive_inventory VALUES(?,?,?,?,?,?,?,?)',(a,'0001420040','held source','N-PX','2026-08-20',w['source_url'],'archived',w['raw_sha256']))
        db.execute('INSERT INTO filings VALUES(?,?,?,?,?,?,?,?)',(a,'2026-06-30','FUND VOTING REPORT',None,w['raw_sha256'],'review',1,'test'))
        db.execute('INSERT INTO proposals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(a,o,f['issuerName'],f['cusip'],f['isin'],None,'cusip:'+f['cusip'],'2026-03-15',f['voteDescription'],'ISSUER','0','0',None,json.dumps(f)))
        db.execute('INSERT INTO vote_splits VALUES(?,?,?,?,?,?,?)',(a,o,1,sp['howVoted'],'0','NONE',json.dumps(sp)))
        n.write_vote_metrics(db,a,o,'0','0',[sp])
        self.assertEqual(db.execute('SELECT reconciliation_status,explicit_no_vote,trusted_voted,eligible_shares,eligible_not_voted,participation_rate,eligible_non_vote_rate FROM as_filed_vote_participation').fetchone(),('zero_voted',1,'0',None,None,None,None))
        self.assertEqual(db.execute("SELECT classification,classified_shares,evidence_kind FROM as_filed_vote_classifications WHERE classification='NOT_VOTED'").fetchall(),[('NOT_VOTED',None,'vote_split')])
        self.assertEqual(db.execute('SELECT against_proposal_rate,against_management_rate,management_alignment_rate FROM as_filed_proposal_opposition').fetchone(),(None,None,None))
        self.assertEqual(db.execute('SELECT count(*) FROM annual_votes').fetchone(),(0,))
        self.assertEqual(db.execute('SELECT count(*) FROM vote_eligibility').fetchone(),(0,))
        db.close()
    def test_abstain_remains_cast(self):
        self.assertEqual(n.vote_metrics('2','0',[split('ABSTAIN','2')])['split_classifications'],[('ABSTAIN','2')])
        self.assertEqual(n.vote_metrics('2','0',[split('ABSTAIN','2')])['trusted_voted'],'2')
    def test_iterator_support(self):
        self.assertEqual(n.vote_metrics('0','0',iter([split('No Shares Voted','0')]))['explicit_no_vote'],1)
if __name__=='__main__':unittest.main(verbosity=2)

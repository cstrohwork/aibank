"""Regression for sparse US/CA identifier diagnostics; no auto repair or admission."""
import hashlib,json, pathlib, sqlite3, sys, unittest
from xml.sax.saxutils import escape
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_voting as n
W=json.loads(pathlib.Path(__file__).with_name('npx_identifier_pair_witness.json').read_text())['witnesses']
def raw(c,i):
    tags=''.join(f'<{k}>{escape(v)}</{k}>' for k,v in {
        'issuerName':'Source issuer','voteDescription':'Elect a director','meetingDate':'06/15/2026','sharesVoted':'7','sharesOnLoan':'0',
        **({'cusip':c} if c is not None else {}),**({'isin':i} if i is not None else {})
    }.items())
    return ("""<SEC-HEADER>\nCONFORMED PERIOD OF REPORT: 20260630\n</SEC-HEADER>
<XML><edgarSubmission><periodOfReport>06/30/2026</periodOfReport>
<reportType>INSTITUTIONAL MANAGER VOTING REPORT</reportType></edgarSubmission></XML>
<XML><proxyVoteTable><proxyTable>"""+tags+"""
<vote><voteRecord><howVoted>FOR</howVoted><sharesVoted>7</sharesVoted><managementRecommendation>FOR</managementRecommendation></voteRecord></vote>
</proxyTable></proxyVoteTable></XML>""").encode()
class IdentifierTests(unittest.TestCase):
    def db(self):
        db=sqlite3.connect(':memory:');db.executescript(n.SCHEMA.read_text());return db
    def add(self,db,key,payload,form='N-PX',digest=None,cik='0000000001'):
        db.execute('INSERT INTO archive_inventory VALUES(?,?,?,?,?,?,?,?)',(key,cik,'Filer',form,'2026-08-01','https://example.invalid/'+key,'archived',digest or hashlib.sha256(payload).hexdigest()))
        db.commit()
    def test_exact_real_source_witnesses(self):
        self.assertEqual(len(W),49)
        for w in W:
            self.assertEqual(n.identifier_pair_evidence(w['cusip'],w['isin']),(w['status'],w['embedded_token']))
        self.assertEqual(sum(w['embedded_token']=='67066G104' and w['cusip'] is None for w in W),33)
        self.assertEqual(sum(w['embedded_token']=='49271V100' and w['cusip'] is None for w in W),13)
    def test_cgs_examples_and_scope(self):
        for c,i in [('023135106','US0231351067'),('008911703','CA0089117034'),('037833100','US0378331005')]:
            self.assertTrue(n.valid_isin(i));self.assertEqual(n.identifier_pair_evidence(c,i),('pair_consistent',c))
        self.assertEqual(n.identifier_pair_evidence('023135106','US0231351068'),('outside_comparison_scope',None))
        self.assertEqual(n.identifier_pair_evidence('023135106','GB0002634946'),('outside_comparison_scope',None))
        self.assertEqual(n.identifier_pair_evidence('023135106',None),('outside_comparison_scope',None))
        self.assertEqual(n.identifier_pair_evidence('023135106','USAAAAAAAAAA'),('outside_comparison_scope',None))
        self.assertEqual(n.identifier_pair_evidence('037833100','US0231351067'),('pair_discordant','023135106'))
        self.assertEqual(n.identifier_pair_evidence('37833100','US0378331005'),('reported_cusip_invalid','037833100'))
        self.assertEqual(n.identifier_pair_evidence(None,'US0378331005'),('reported_cusip_missing','037833100'))
        self.assertEqual(n.identifier_pair_evidence('88160R102','US88160R1022'),('embedded_cusip_checksum_invalid','88160R102'))
    def test_parser_preserves_original_lookup_and_metrics(self):
        db=self.db()
        p=raw('037833100','US0231351067');self.add(db,'a',p)
        self.assertTrue(n.ingest(db,'a',p))
        self.assertEqual(db.execute('SELECT cusip,isin,security_id,shares_voted FROM proposals').fetchall(),[('037833100','US0231351067','cusip:037833100','7')])
        self.assertEqual(db.execute('SELECT status,reported_cusip,reported_isin,isin_embedded_token,verified_security_id FROM as_filed_identifier_exceptions').fetchall(),[('pair_discordant','037833100','US0231351067','023135106',None)])
        self.assertEqual(db.execute('SELECT examined_rows,pair_discordant FROM filing_identifier_checks').fetchall(),[(1,1)])
        self.assertEqual(db.execute('SELECT trusted_voted,status FROM proposal_vote_metrics').fetchall(),[('7','reconciled')])
        self.assertEqual(db.execute('SELECT count(*) FROM annual_votes').fetchone(),(1,))
        self.assertEqual(db.execute('SELECT count(*) FROM annual_identifier_exceptions').fetchone(),(1,))
        # Known unparsed amendment still closes existing annual gates; no exception can admit it.
        self.add(db,'b',p,'N-PX/A')
        self.assertEqual(db.execute('SELECT count(*) FROM annual_votes').fetchone(),(0,))
        self.assertEqual(db.execute('SELECT count(*) FROM annual_identifier_exceptions').fetchone(),(0,))
    def test_missing_cusip_no_implicit_join(self):
        db=self.db();p=raw(None,'US67066G1040');self.add(db,'a',p)
        n.ingest(db,'a',p)
        self.assertEqual(db.execute('SELECT cusip,security_id FROM proposals').fetchone(),(None,None))
        self.assertEqual(db.execute('SELECT status,asin FROM (SELECT status,verified_security_id AS asin FROM as_filed_identifier_exceptions)').fetchone(),('reported_cusip_missing',None))
        self.assertEqual(db.execute("SELECT count(*) FROM proposals WHERE security_id='cusip:67066G104'").fetchone(),(0,))
        self.assertEqual(db.execute('SELECT count(*) FROM vote_eligibility').fetchone(),(0,))
    def test_coverage_backfill_idempotent_and_bounded(self):
        db=self.db();p=raw('037833100','US0378331005');self.add(db,'a',p)
        n.ingest(db,'a',p)
        self.assertEqual(db.execute('SELECT examined_rows,pair_consistent FROM filing_identifier_checks').fetchone(),(1,1))
        self.assertEqual(db.execute('SELECT count(*) FROM proposal_identifier_exceptions').fetchone(),(0,))
        db.execute('DELETE FROM filing_identifier_checks')
        db.commit()
        self.assertTrue(n.backfill_identifier_check(db,'a',1))
        self.assertFalse(n.backfill_identifier_check(db,'a',1))
        self.assertEqual(db.execute('SELECT examined_rows,pair_consistent FROM filing_identifier_checks').fetchone(),(1,1))
        with self.assertRaises(ValueError):n.backfill_identifier_check(db,'a',0)
        p=raw('037833100','US0231351067');self.add(db,'b',p,cik='0000000002');n.ingest(db,'b',p)
        db.execute("DELETE FROM filing_identifier_checks WHERE accession='b'");db.commit()
        self.assertEqual(db.execute("SELECT count(*) FROM as_filed_identifier_exceptions WHERE accession='b'").fetchone(),(0,))
        with self.assertRaises(ValueError):n.backfill_identifier_check(db,'b')
    def test_failed_ingest_rolls_back_sparse_and_receipt(self):
        db=self.db();p=raw('037833100','US0231351067');self.add(db,'a',p,digest='0'*64)
        with self.assertRaises(ValueError):n.ingest(db,'a',p)
        for t in ('filings','proposals','proposal_identifier_exceptions','filing_identifier_checks'):
            self.assertEqual(db.execute('SELECT count(*) FROM '+t).fetchone(),(0,))
if __name__=='__main__':unittest.main(verbosity=2)

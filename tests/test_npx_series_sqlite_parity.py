"""Fail closed when a reviewed group differs from retained source/database."""
import hashlib,json,pathlib,sqlite3,sys,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_series_sqlite_parity as p
import npx_series_scope_review as r
import npx_voting as v
import test_npx_series_scope_review as fixtures

class SeriesSQLiteParityTest(unittest.TestCase):
    def setup_group(self):
        fixture=fixtures.SeriesScopeTest();fixture.setUp()
        a,b=fixture.a,fixture.b;group={'cik':'cik:0000000001','calendar_roster_accessions':['a','b'],'filings':[a,b],'decision':r.scope_decision([a,b])}
        db=v.open_db(':memory:');self.addCleanup(db.close)
        state={a:dict(cik='0000000001',name='Trust',form='N-PX',filing_date='2026-07-31',source='https://www.sec.gov/'+a,status='archived',sha256='0'*64) for a in ['a','b']}
        v.inventory(db,state.items())
        for f in [a,b]:
            db.execute('INSERT INTO filings VALUES(?,?,?,?,?,?,?,?)',(f['accession'],r.PERIOD,f['report_type'],None,'0'*64,'notice' if not f['ballots'] else 'parsed',f['ballots'],'time'))
        return db,group,state
    def test_complete_roster_in_database_and_archive(self):
        db,g,state=self.setup_group()
        self.assertEqual(len(p.guard_group(db,g,set(),state)),2)
        with self.assertRaises(AssertionError):p.guard_group(db,g,{'b'},state)
        state['c']=dict(state['a'],form='N-PX/A')
        with self.assertRaises(AssertionError):p.guard_group(db,g,set(),state)
        del state['c'];db.execute("UPDATE filings SET parse_state='review' WHERE accession='b'")
        with self.assertRaises(AssertionError):p.guard_group(db,g,set(),state)
    def test_receipt_and_sql_fields_are_not_interchangeable(self):
        db,g,state=self.setup_group();replay,_,_=self.setup_group()
        self.assertEqual(p.compare_rows(db,replay,'b')[0]['filings'],1)
        db.execute("UPDATE archive_inventory SET source_url='different' WHERE accession='b'")
        with self.assertRaises(AssertionError):p.compare_rows(db,replay,'b')
    def test_explicit_source_series_and_raw_split_mutation(self):
        db,g,state=self.setup_group();f=g['filings'][1]
        series='S000000002'
        ballot=f'<proxyTable><issuerName>Issuer</issuerName><cusip>67066G104</cusip><meetingDate>06/05/2026</meetingDate><voteDescription>Election</voteDescription><sharesVoted>10</sharesVoted><sharesOnLoan>4</sharesOnLoan><voteSeries>{series}</voteSeries><vote><voteRecord><howVoted>FOR</howVoted><sharesVoted>10</sharesVoted><managementRecommendation>FOR</managementRecommendation></voteRecord></vote></proxyTable>'
        raw=f'<XML><edgarSubmission><cik>0000000001</cik><reportType>{r.FUND_VOTING}</reportType><seriesId>{series}</seriesId><idOfSeries>{series}</idOfSeries><otherIncludedManagersCount>0</otherIncludedManagersCount></edgarSubmission></XML><XML><proxyVoteTable>{ballot}</proxyVoteTable></XML>'.encode()
        f['source_series_ordinal_sha256']=hashlib.sha256((p.canon([1,[series]])+'\n').encode()).hexdigest()
        v.insert_proposal(db,'b',1,v.proposal(ET.fromstring(ballot),1))
        self.assertEqual(p.direct_xml_parity(db,'b',raw,f)['proposal_rows'],1)
        db.execute("UPDATE vote_splits SET raw_fields=? WHERE accession='b'",(json.dumps({'howVoted':'AGAINST'}),))
        with self.assertRaises(AssertionError):p.direct_xml_parity(db,'b',raw,f)

class SeriesSQLiteRollupTest(unittest.TestCase):
    def test_complete_review_only_rollup_rejects_missing_duplicate_and_admitted(self):
        import tempfile
        from npx_series_sqlite_rollup import rollup
        fixture=fixtures.SeriesScopeTest();fixture.setUp()
        a,b=fixture.a,fixture.b
        for f in (a,b):
            f.update(source_url='https://www.sec.gov/'+f['accession'],source_raw_sha256='0'*64,source_series_ordinal_sha256='1'*64)
        g={'cik':'cik:0000000001','filings':[a,b],'decision':r.scope_decision([a,b])}
        review={'groups':[g],'main_archive_sha256':'2'*64,'future_review_candidate_rows':1}
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);rp=root/'review.json';rp.write_text(json.dumps(review));paths=[];results=[]
            aggregate={}
            for f in (a,b):
                n=f['ballots'];counts={'archive_inventory':1,'filings':1,'proposals':n,'vote_splits':n,'proposal_vote_metrics':n,'vote_split_classifications':n,'vote_eligibility':0,'ingestion_errors':0}
                for k,vv in counts.items():aggregate[k]=aggregate.get(k,0)+vv
                results.append(dict(accession=f['accession'],source_url=f['source_url'],source_sha256=f['source_raw_sha256'],table_counts=counts,table_row_sha256={k:'3'*64 for k in counts},annual_rows=0,metric_statuses={'reconciled':n},issuer_rows={'NVDA':n},independent_xml_counts={'proposal_rows':n,'split_rows':n}))
            receipt=dict(partition=1,review_sha256=hashlib.sha256(rp.read_bytes()).hexdigest(),annual_rows_added=0,current_archive_sha256='2'*64,gzip_sha256='4'*64,database_sha256='5'*64,manifest_sha256='6'*64,gzip_bytes=1,database_bytes=2,groups=[{'cik':g['cik'],'filings':results,'review_candidate_rows':1}],exact_table_counts=aggregate,review_candidate_rows=1)
            pp=root/'part.json';pp.write_text(json.dumps(receipt))
            rr=rollup(rp,[pp]);self.assertEqual(rr['candidate_proposal_rows'],1);self.assertFalse(any(f['canonical_admission'] for f in rr['review_allowlist']))
            for pathlist in ([],[pp,pp]):
                with self.assertRaises(AssertionError):rollup(rp,pathlist)
            receipt['annual_rows_added']=1;pp.write_text(json.dumps(receipt))
            with self.assertRaises(AssertionError):rollup(rp,[pp])

if __name__=='__main__':unittest.main()

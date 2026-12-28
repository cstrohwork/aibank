"""Full-restatement review guards and exact no-admission cycle checks."""
import pathlib,sys,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_series_restatement_review as r
import npx_adopted_sqlite_parity as ad
import npx_voting as v
class SeriesRestatementTests(unittest.TestCase):
    def setUp(self):
        s='S000000001'
        self.o=dict(accession='a',cik='0000000001',file_number='811-1',reporting_person='Trust',registrant_type='RMIC',report_type='FUND VOTING REPORT',reporting_lei=None,crd=None,form='N-PX',period='2026-06-30',year_or_quarter='YEAR',report_calendar_year='2026',accepted_at_as_filed='20260801000000',amendment_type=None,amendment_header=dict(is_amendment=None,amendment_no=None,amendment_type=None),conf_denied_expired=None,confidential_treatment='N',other_included_managers=0,row_manager_references=[],manager_scope_inconsistent=False,notice_other_persons=False,scope_error=None,cover_series={s:dict(include_all_classes=True,class_ids=[],series_name='Fund',series_lei=None)},source_vote_series={},missing_row_series=2,unknown_row_series=2,duplicate_exact_series_ballot_rows=0,ballots=2,explanatory_choice='N')
        self.a=dict(self.o,accession='b',form='N-PX/A',accepted_at_as_filed='20260802000000',amendment_type='RESTATEMENT',amendment_header=dict(is_amendment='Y',amendment_no='1',amendment_type='RESTATEMENT'),note_original_accessions=['a'],note_series_only_claim=True,note_series_ids=[s],explanatory_choice='Y',source_vote_series={s:2},missing_row_series=0,unknown_row_series=0)
    def test_equal_non_series_fields_not_class_scope(self):
        decision=r.decide(self.o,self.a,{'non_series_ordinal_exact':True},set())
        self.assertTrue(decision['future_review_eligible']);self.assertEqual(decision['annual_rows_added'],0)
        scope={'S000000001':dict(include_all_classes=False,class_ids=['C000000001'],series_name='Fund',series_lei=None)}
        d=r.decide(self.o,dict(self.a,cover_series=scope),{'non_series_ordinal_exact':True},set())
        self.assertEqual(d['reasons'],['cover_series_scope_not_exact']);self.assertEqual(d['candidate_restatement_rows'],0)
    def test_other_source_change_and_amendment_conflicts(self):
        for change in (dict(duplicate_exact_series_ballot_rows=1),dict(note_original_accessions=['c']),dict(period='2025-06-30'),dict(note_series_ids=[]),dict(row_manager_references=['8']),dict(amendment_type='NEW PROXY'),dict(accepted_at_as_filed='20260701000000')):
            self.assertFalse(r.decide(self.o,dict(self.a,**change),{'non_series_ordinal_exact':True},set())['future_review_eligible'],change)
        self.assertFalse(r.decide(self.o,self.a,{'non_series_ordinal_exact':False},set())['future_review_eligible'])
        self.assertFalse(r.decide(self.o,self.a,{'non_series_ordinal_exact':True},{'a'})['future_review_eligible'])
    def test_structural_does_not_skip_vote_amount_or_manager(self):
        x=ET.fromstring('<proxyTable><sharesVoted>10</sharesVoted><vote><voteRecord><otherManager>1</otherManager></voteRecord></vote></proxyTable>')
        y=ET.fromstring('<proxyTable><sharesVoted>10</sharesVoted><vote><voteRecord><otherManager>1</otherManager></voteRecord></vote><voteSeries>S000000001</voteSeries></proxyTable>')
        self.assertEqual(r.structural(x,True),r.structural(y,True))
        y.find('sharesVoted').text='11';self.assertNotEqual(r.structural(x,True),r.structural(y,True))
        y.find('sharesVoted').text='10';y.find('.//otherManager').text='2';self.assertNotEqual(r.structural(x,True),r.structural(y,True))
    def test_adoption_calendar_preserves_three_reporting_cycles(self):
        db=v.open_db(':memory:');self.addCleanup(db.close)
        rows=[];state={}
        for year in (2024,2025,2026):
            a=str(year);state[a]={'cik':'0000000001','name':'Trust','form':'N-PX','filing_date':'2026-08-01','source':'https://www.sec.gov/'+a,'status':'archived','sha256':'0'*64}
            rows.append(dict(accession=a,reporting_investor_id='cik:0000000001',form='N-PX',report_period=f'{year}-06-30',parse_state='notice',as_filed_proposals=0,annual_proposals=0))
            v.inventory(db,[(a,state[a])]);db.execute('INSERT INTO filings VALUES(?,?,?,?,?,?,?,?)',(a,rows[-1]['report_period'],'FUND NOTICE REPORT',None,'0'*64,'notice',0,'time'))
        self.assertEqual(len(ad.guard_calendar(db,'0000000001',rows,state,{})),3)
        db.execute("UPDATE filings SET report_period='2026-06-30' WHERE accession='2024'")
        with self.assertRaises(AssertionError):ad.guard_calendar(db,'0000000001',rows,state,{})
if __name__=='__main__':unittest.main()

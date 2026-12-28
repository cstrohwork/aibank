import unittest
import npx_isolated_gap_hold_review as r
class ExactGapScope(unittest.TestCase):
    def setUp(self):
        self.source={'accession':r.A,'sha256':r.RAW,'gzip_sha256':r.GZIP,'raw_bytes':133183,'archive_bytes':9278,'cik':'0001975417','form':'N-PX','source':'source','filing_date':'2026-04-22'}
        self.held={'accession':r.A,'source_raw_sha256':r.RAW,'reporting_investor_id':'cik:0001975417','form':'N-PX','source_url':'source','filing_date':'2026-04-22','source_error':'quantity mismatch','parse_state':None,'annual_proposals':None,'as_filed_proposals':None,'report_period':None}
    def test_exact_scope(self):
        r.check_scope({},self.source,self.held)
    def test_double_count(self):
        with self.assertRaises(ValueError):r.check_scope({r.A:self.source},self.source,self.held)
    def test_source_identity_or_size_change(self):
        for field,val in [('sha256','wrong'),('raw_bytes',133184),('accession','other'),('gzip_sha256','wrong'),('archive_bytes',0)]:
            with self.subTest(field=field),self.assertRaises(ValueError):r.check_scope({},dict(self.source,**{field:val}),self.held)
    def test_ledger_hold_and_identity(self):
        for field,val in [('parse_state','parsed'),('annual_proposals',1),('as_filed_proposals',1),('report_period','2026-06-30'),('source_error',None),('source_raw_sha256','wrong'),('reporting_investor_id','cik:0000000001')]:
            with self.subTest(field=field),self.assertRaises(ValueError):r.check_scope({},self.source,dict(self.held,**{field:val}))

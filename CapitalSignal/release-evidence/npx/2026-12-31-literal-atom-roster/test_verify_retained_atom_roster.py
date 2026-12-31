import gzip,io,json,pathlib,tarfile,tempfile,unittest
import verify_retained_atom_roster as v
A='0000000001-26-000002'
def raw(filed='20261231',cik='0000000001',cycle='20260630'):
    return (f'<SEC-DOCUMENT>\n<SEC-HEADER>\n<ACCEPTANCE-DATETIME>20261230215900\nACCESSION NUMBER: {A}\nCONFORMED SUBMISSION TYPE: N-PX/A\nFILED AS OF DATE: {filed}\nCENTRAL INDEX KEY: {cik}\nCONFORMED PERIOD OF REPORT: {cycle}\n</SEC-HEADER>\n<XML>payload</XML>').encode()
def row_for(b):
    g=gzip.compress(b,mtime=0)
    return g,dict(accession=A,form='N-PX/A',cik='0000000001',filing_date='2026-12-31',raw_bytes=len(b),archive_bytes=len(g),sha256=v.sha(b),raw_file='history/raw/2026/0000000001/'+A+'.txt.gz',source='https://www.sec.gov/Archives/edgar/data/1/'+A+'.txt')
class Test(unittest.TestCase):
    def check(self,b):
        g,r=row_for(b);return v.raw_header(g,r)
    def test_literal_vs_acceptance(self):
        x=self.check(raw());self.assertTrue(x['raw_date_identity_and_cycle_match']);self.assertEqual(x['literal_filed_date'],'2026-12-31');self.assertEqual(x['acceptance_datetime_literal'],['20261230215900'])
    def test_date_mismatch_held(self):
        x=self.check(raw('20270101'));self.assertFalse(x['raw_date_identity_and_cycle_match']);self.assertIn('literal_filed_date_conflicts_archive',x['reasons'])
    def test_identity_conflict(self):
        self.assertIn('literal_central_index_key_conflict',self.check(raw(cik='0000000002'))['reasons'])
    def test_invalid_literal(self):
        self.assertIn('literal_filed_date_unproven',self.check(raw('20260231'))['reasons'])
    def test_bad_cycle(self):
        self.assertIn('literal_reporting_cycle_unproven',self.check(raw(cycle='20260631'))['reasons'])
    def test_duplicate_date(self):
        b=raw().replace(b'FILED AS OF DATE: 20261231',b'FILED AS OF DATE: 20261231\nFILED AS OF DATE: 20270101')
        self.assertIn('literal_filed_date_unproven',self.check(b)['reasons'])
    def fixture_cover(self,period='06/30/2026',report='INSTITUTIONAL MANAGER VOTING REPORT'):
        return (f'<DOCUMENT>\n<TYPE>N-PX/A\n<XML><edgarSubmission xmlns="http://www.sec.gov/edgar/npx">'
                f'<headerData><submissionType>N-PX/A</submissionType><filerInfo><registrantType>IM</registrantType><filer><issuerCredentials><cik>0000000001</cik></issuerCredentials></filer><periodOfReport>{period}</periodOfReport></filerInfo></headerData>'
                f'<formData><coverPage><reportCalendarYear>2026</reportCalendarYear><amendmentInfo><isAmendment>Y</isAmendment><amendmentNo>1</amendmentNo><amendmentType>NEW PROXY</amendmentType></amendmentInfo><reportInfo><reportType>{report}</reportType></reportInfo></coverPage></formData>'
                f'</edgarSubmission></XML></DOCUMENT>').encode()
    def test_cover_literal_period_and_type(self):
        _,r=row_for(raw());c=v.cover_summary(self.fixture_cover(),r,'2026-06-30')
        self.assertEqual(c['state'],'metadata_exact');self.assertTrue(c['default_june30_2026_period_literal'])
        self.assertFalse(c['notice_only_report_literal']);self.assertEqual(c['fields']['amendment_type'],['NEW PROXY'])
    def test_cover_period_conflict(self):
        _,r=row_for(raw());c=v.cover_summary(self.fixture_cover('09/30/2026'),r,'2026-06-30')
        self.assertEqual(c['state'],'held');self.assertFalse(c['default_june30_2026_period_literal'])
    def test_notice_not_voting_report(self):
        _,r=row_for(raw());c=v.cover_summary(self.fixture_cover('09/30/2026','INSTITUTIONAL MANAGER NOTICE REPORT'),r,'2026-09-30')
        self.assertTrue(c['notice_only_report_literal']);self.assertFalse(c['default_june30_2026_period_literal'])
    def test_bad_raw_pin(self):
        g,r=row_for(raw());r['sha256']='f'*64
        with self.assertRaisesRegex(ValueError,'digest'):v.raw_header(g,r)
    def make_tar(self,base,duplicate=False,alter_manifest=False):
        g,r=row_for(raw());p=base/'x.tar'
        rec=dict(accession=A,member=r['raw_file'],sha256=r['sha256'],source=r['source'])
        if alter_manifest:rec['sha256']='f'*64
        with tarfile.open(p,'w') as t:
            for name,data in [('MANIFEST.json',v.packed([rec])),(r['raw_file'],g)]+([(r['raw_file'],g)] if duplicate else []):
                info=tarfile.TarInfo(name);info.size=len(data);t.addfile(info,io.BytesIO(data))
        d=v.sha(p.read_bytes());r.update(release_asset_sha256=d,release_asset_url='fixture');a=dict(size=p.stat().st_size,digest='sha256:'+d,id=1,browser_download_url='fixture')
        return p,a,r
    def test_asset_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p,a,r=self.make_tar(pathlib.Path(d));self.assertTrue(v.read_asset(p,a,[r])[A]['raw_date_identity_and_cycle_match'])
    def test_duplicate_member_denied(self):
        with tempfile.TemporaryDirectory() as d:
            p,a,r=self.make_tar(pathlib.Path(d),duplicate=True)
            with self.assertRaisesRegex(ValueError,'ambiguous'):v.read_asset(p,a,[r])
    def test_manifest_mismatch_denied(self):
        with tempfile.TemporaryDirectory() as d:
            p,a,r=self.make_tar(pathlib.Path(d),alter_manifest=True)
            with self.assertRaisesRegex(ValueError,'manifest identity'):v.read_asset(p,a,[r])
    def test_asset_digest_denied(self):
        with tempfile.TemporaryDirectory() as d:
            p,a,r=self.make_tar(pathlib.Path(d));a['digest']='sha256:'+'f'*64
            with self.assertRaisesRegex(ValueError,'provider digest'):v.read_asset(p,a,[r])
if __name__=='__main__':unittest.main()

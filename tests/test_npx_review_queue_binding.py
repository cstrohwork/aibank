"""Fail closed against altered scope/roster/lineage, without any canonical writes."""
import copy, json, pathlib, sys, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_review_queue_binding as b

class QueueBindingTests(unittest.TestCase):
    def setUp(self):
        path=pathlib.Path(__file__).resolve().parents[1]/'CapitalSignal/validation/2026-12-28-npx-review-queue-binding.json'
        self.bound=json.loads(path.read_bytes())
        self.group=next(g for g in self.bound['groups'] if g['scope_mode']==b.ALL)
        self.entry=next(f for f in self.group['entries'] if f['disposition']=='review_only')

    def test_exact_actual_review_bound(self):
        b.require_exact(self.bound,copy.deepcopy(self.bound))
        self.assertEqual((self.bound['review_groups'],self.bound['current_entries'],self.bound['current_rows'],self.bound['historical_held_entries'],self.bound['historical_held_rows']),(9,16,16490,2,13363))
        for g in self.bound['groups']:
            self.assertEqual(g['roster_sha256'],b.digest(g['complete_roster']))
            for f in g['entries']:
                self.assertIs(f['canonical_admission'],False)
                self.assertIsNone(f['eligible_share_denominator'])
                self.assertIsNone(f['class_level_vote_allocation'])
                self.assertTrue(f['cover_series'])
                self.assertRegex(f['source_series_ordinal_sha256'],r'^[0-9a-f]{64}$')
                if g['scope_mode']==b.ALL:
                    self.assertTrue(all(s['class_ids'] is None for s in f['cover_series'].values()))

    def test_missing_or_changed_queue_metadata_rejected(self):
        for key in ('report_type','scope_mode','cover_series','source_series_ordinal_sha256','amendment_header','source_raw_sha256','raw_table_digests','eligible_share_denominator'):
            changed=copy.deepcopy(self.bound)
            target=next(f for g in changed['groups'] for f in g['entries'] if f['accession']==self.entry['accession'])
            target.pop(key,None)
            if key=='source_raw_sha256':target.pop('raw_sha256')
            with self.subTest(key=key),self.assertRaises(ValueError):b.require_exact(self.bound,changed)
        for key,value in [('canonical_admission',True),('canonical_admission',0),('eligible_share_denominator',0),('class_level_vote_allocation',{}),('source_series_ordinal_sha256','0'*64),('amendment_header',{'is_amendment':'Y'}),('report_type','FUND NOTICE REPORT')]:
            changed=copy.deepcopy(self.bound);target=next(f for g in changed['groups'] for f in g['entries'] if f['accession']==self.entry['accession']);target[key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):b.require_exact(self.bound,changed)

    def test_fabricated_class_and_rehashed_roster_rejected(self):
        changed=copy.deepcopy(self.bound);group=next(g for g in changed['groups'] if g['cik']==self.group['cik']);entry=next(f for f in group['entries'] if f['accession']==self.entry['accession'])
        next(iter(entry['cover_series'].values()))['class_ids']=['C000000001']
        with self.assertRaises(ValueError):b.require_exact(self.bound,changed)
        changed=copy.deepcopy(self.bound);group=next(g for g in changed['groups'] if g['cik']==self.group['cik']);group['complete_roster'].append(['new-amendment','N-PX/A','archived','2026-06-30','parsed','RESTATEMENT',1,0]);group['roster_sha256']=b.digest(group['complete_roster'])
        with self.assertRaises(ValueError):b.require_exact(self.bound,changed)

    def test_fresh_roster_and_pins_guard(self):
        path=pathlib.Path(__file__).resolve().parents[1]/'CapitalSignal/validation/2026-12-28-npx-cross-cycle-all-series-review.json'
        g=next(x for x in json.loads(path.read_bytes())['groups'] if x['cik']==self.group['cik']);fs=g['filings'];cik=g['cik']
        archive={f['accession']:{'cik':f['cik'],'sha256':f['source_raw_sha256'],'source':f['source_url'],'form':f['form'],'filing_date':f['filing_date'],'release_asset_sha256':f['source_asset_sha256'],'status':'archived'} for f in fs}
        ledger=[{'accession':f['accession'],'source_raw_sha256':f['source_raw_sha256'],'source_url':f['source_url'],'form':f['form'],'report_period':f['period'],'report_type':f['report_type'],'amendment_type':f['amendment_type'],'as_filed_proposals':f['ballots'],'annual_proposals':0,'source_error':None,'archive_status':'archived'} for f in fs]
        roster=self.group['complete_roster']
        self.assertEqual(b.guard_roster(cik,fs,roster,ledger,archive,{}),roster)
        for changed,gap in [(dict(archive,extra={'cik':cik[4:],'form':'N-PX/A'}),{}),(archive,{'extra':{'cik':cik[4:],'form':'N-PX/A'}}),(dict(archive,**{fs[0]['accession']:dict(archive[fs[0]['accession']],sha256='0'*64)}),{})]:
            with self.assertRaises(AssertionError):b.guard_roster(cik,fs,roster,ledger,changed,gap)
        with self.assertRaises(AssertionError):b.guard_roster(cik,fs,roster[:-1],ledger,archive,{})
        with self.assertRaises(AssertionError):b.guard_roster(cik,fs,roster,[dict(ledger[0],annual_proposals=1)]+ledger[1:],archive,{})

if __name__=='__main__':unittest.main()

"""Synthetic immutable pins; generation uses exact Recovery draft when available."""
import copy, gzip, pathlib, sys, tempfile, unittest
import audit_npx_reconciliation_receipts as a
A='0000000003-26-000001'
def master(date='2026-12-31',form='N-PX/A'):
    return dict(accession=A,cik='0000000003',form=form,filing_date=date)
def atom(date='2027-01-01',provisional=True):
    return dict(master(date),discovery_source=a.ATOM,filing_date_provisional=provisional)
def entry(r):return {'quarter_file':a.quarter(r['filing_date']),'row':r}
def receipt(m,o):
    ev=sorted([entry(m),entry(o)],key=lambda v:(v['quarter_file'],a.packed(v['row'])))
    return a.sha(a.packed(ev)),{'accession':A,'master':m,'evidence':ev}
class Test(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.cache=pathlib.Path(self.tmp.name)
        self.manifest={'schema':'npx-cutoff-input-v1','main_commit':'1'*40,'pins':{p:self.pin({} if p==a.ARCH else []) for p in ({a.ARCH}|a.PARTS)}}
        self.b={'schema':'npx-receipt-tree-binding-v1','main_commit':'1'*40,'catalogue_tree':'2'*40,'path':a.RECEIPT,'state':'absent'}
    def tearDown(self):self.tmp.cleanup()
    def pin(self,obj):
        data=gzip.compress(a.packed(obj),mtime=0);g=a.git(data);(self.cache/(g+'.gz')).write_bytes(data)
        return {'git_blob':g,'sha256':a.sha(data),'compressed_bytes':len(data)}
    def set_receipts(self,*recs):
        self.b.update(state='present',pin=self.pin(dict(recs)))
    def source(self,p,obj):self.manifest['pins'][p]=self.pin(obj)
    def run_audit(self):return a.audit(self.manifest,self.b,self.cache)
    def row(self):return self.run_audit()['review_accessions'][A]
    def test_absent_unknown(self):
        out=self.run_audit();self.assertIsNone(out['receipt_count']);self.assertFalse(out['calendar_close_accepted'])
    def test_corroborated_master(self):
        m=master();self.set_receipts(receipt(m,atom()));self.source('catalogue/2026Q4.json.gz',[m])
        row=self.row();self.assertEqual(row['receipts'][0]['exact_current_master_count'],1);self.assertIn('provisional_or_legacy_atom_requires_raw_date_review',row['reasons']);self.assertFalse(row['canonical_admission'])
    def test_archive_conflict(self):
        m=master();self.set_receipts(receipt(m,atom()));self.source('catalogue/2026Q4.json.gz',[m]);self.source(a.ARCH,{A:dict(atom(),sha256='f'*64,raw_file='prior literal path')})
        row=self.row();self.assertIn('retained_archive_raw_identity_date_review',row['reasons']);self.assertEqual(row['current_observations'][0]['row']['raw_file'],'prior literal path')
    def test_receipt_only(self):
        self.set_receipts(receipt(master(),atom()));self.assertIn('receipt_only_unknown',self.row()['reasons'])
    def test_stale_master(self):
        m=master();self.set_receipts(receipt(m,atom()));self.source('catalogue/2026Q4.json.gz',[dict(m,source='changed')]);self.assertIn('current_exact_master_missing_or_duplicate',self.row()['reasons'])
    def test_reverse_boundary(self):
        m=master('2027-01-01');self.set_receipts(receipt(m,atom('2026-12-31')));self.source(a.ADJ,[m]);self.assertEqual(self.row()['receipts'][0]['exact_current_master_count'],1)
    def test_reverse_missing_adjacent(self):
        self.set_receipts(receipt(master('2027-01-01'),atom('2026-12-31')));self.assertIn('master_quarter_not_supplied_unknown',self.row()['reasons'])
    def test_multiple_conflict(self):
        self.set_receipts(receipt(master(),atom()),receipt(master('2027-01-01'),atom('2026-12-31')))
        self.assertIn('multiple_receipt_master_conflict',self.row()['reasons'])
    def test_literal_conflict(self):
        self.set_receipts(receipt(master(),atom(provisional=False)));self.assertIn('historical_literal_date_conflict',self.row()['reasons'])
    def test_form_conflict(self):
        m=master('2026-12-31','13F-HR');self.set_receipts(receipt(m,atom()));row=self.row();self.assertIn('non_target_master_hold',row['reasons']);self.assertIn('historical_source_identity_conflict',row['reasons'])
    def test_receipt_digest(self):
        _,r=receipt(master(),atom());self.set_receipts(('f'*64,r))
        with self.assertRaisesRegex(ValueError,'digest'):self.run_audit()
    def test_pin_mismatch(self):
        self.set_receipts(receipt(master(),atom()));self.b['pin']['sha256']='f'*64
        with self.assertRaisesRegex(ValueError,'pin mismatch'):self.run_audit()
    def test_wrong_commit(self):
        self.b['main_commit']='3'*40
        with self.assertRaisesRegex(ValueError,'same-commit'):self.run_audit()
    def test_actual_recovery_receipt(self):
        import os
        p=os.environ.get('NPX_RECOVERY_SOURCE')
        if not p:self.skipTest('exact readback source not supplied')
        sys.path.insert(0,p);import sec_history as h
        m,o=master(),atom()
        hist=self.cache/'history';q4=hist/'catalogue/2026Q4.json.gz';q1=hist/'catalogue/2027Q1.json.gz'
        h.save(q4,[m]);h.save(q1,[o]);rows,err=h.reconcile_npx_catalogue_quarters(hist,[m,o],{A:[(q4,m),(q1,o)]})
        self.assertEqual((rows,err),([m],[]))
        path=hist/a.RECEIPT;data=path.read_bytes();blob=a.git(data);(self.cache/(blob+'.gz')).write_bytes(data)
        self.b.update(state='present',pin={'git_blob':blob,'sha256':a.sha(data),'compressed_bytes':len(data)})
        self.source('catalogue/2026Q4.json.gz',[m]);self.source(a.ADJ,[])
        self.assertEqual(self.row()['receipts'][0]['exact_current_master_count'],1)
if __name__=='__main__':unittest.main()

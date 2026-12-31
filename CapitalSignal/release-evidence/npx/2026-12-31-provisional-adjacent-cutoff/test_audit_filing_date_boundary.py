import gzip,json,pathlib,tempfile,unittest
import audit_filing_date_boundary as a
A='0000000003-26-000002'; B='0000000004-27-000001'
Q4='catalogue/2026Q4.json.gz'
def row(acc=A,date='2026-12-31',**kw):
    return dict(accession=acc,cik='3',form='N-PX/A',filing_date=date,source='fixture only',**kw)
def atom(acc=A,date='2027-01-02',**kw):
    return row(acc,date,discovery_source=a.ATOM,**kw)
class Dates(unittest.TestCase):
    def test_forward_and_reverse_and_dedup_no_mutation(self):
        one=atom(filing_date_provisional=True,filing_date_source='atom_fallback_unverified')
        two=atom(B,'2026-12-31',filing_date_provisional=True)
        inp={a.PATS[0]:{A:one,B:two},Q4:[row(),two],a.ADJ:[one,row(B,'2027-01-02')]}
        before=a.packed(inp)
        v=a.scan(inp)
        self.assertEqual(set(v),{A,B})
        for acc in (A,B):
            self.assertIn('filing_date_conflict_hold',v[acc]['reasons'])
            self.assertIn('multiple_catalogue_quarters_same_accession',v[acc]['reasons'])
            self.assertFalse(v[acc]['canonical_admission'])
        self.assertEqual(a.packed(inp),before)
        self.assertEqual(v,a.scan(inp))
    def test_2027_fallback_only_not_filtered(self):
        v=a.scan({a.ADJ:[atom(filing_date_provisional=True)]})
        self.assertIn('may_be_calendar_2026_even_with_2027_fallback',v[A]['reasons'])
        self.assertFalse(v[A]['non_atom_tagged_catalogue_metadata_present'])
    def test_legacy_atom_also_flagged(self):
        self.assertIn(A,a.scan({a.PATS[0]:{A:atom()}}))
    def test_literal_provenance_does_not_invent_conflict(self):
        v=a.scan({a.ADJ:[atom(filing_date_provisional=False,filing_date_source='atom_summary_filed')]})
        self.assertEqual(v,{})
    def test_nontagged_metadata_not_literal_proof(self):
        v=a.scan({a.PATS[0]:{A:atom(date='2026-12-31')},Q4:[row()]})
        self.assertTrue(v[A]['non_atom_tagged_catalogue_metadata_present'])
        self.assertFalse(v[A]['literal_raw_date_verified_by_this_tool'])
    def test_explicit_2026_adjacent_even_without_atom(self):
        v=a.scan({a.ADJ:[row()]})
        self.assertIn('calendar_2026_in_adjacent_source',v[A]['reasons'])
    def test_duplicate_same_quarter(self):
        self.assertIn('duplicate_within_catalogue',a.scan({Q4:[row(),row()]})[A]['reasons'])
    def test_non_target_and_pin_rejection(self):
        r=row();r['form']='13F-HR';self.assertEqual(a.scan({Q4:[r]}),{})
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d);b=gzip.compress(b'[]');p={'compressed_bytes':len(b),'git_blob':a.git(b),'sha256':a.sha(b)}
            (path/(p['git_blob']+'.gz')).write_bytes(b)
            self.assertEqual(a.read_obj(path,p),[])
            p['sha256']='0'*64
            with self.assertRaises(ValueError):a.read_obj(path,p)
    def test_absent_adjacent_unknown_and_bad_pin_set(self):
        with tempfile.TemporaryDirectory() as d:
            cache=pathlib.Path(d);pins={}
            for key in a.PATS:
                b=gzip.compress(b'{}' if key==a.PATS[0] else b'[]')
                p={'compressed_bytes':len(b),'git_blob':a.git(b),'sha256':a.sha(b)}
                (cache/(p['git_blob']+'.gz')).write_bytes(b);pins[key]=p
            m={'schema':'npx-cutoff-input-v1','main_commit':'a'*40,'pins':pins}
            out=a.review(m,cache)
            self.assertEqual(out['adjacent_input'],'not_supplied_unknown_not_zero')
            self.assertFalse(out['calendar_close_accepted'])
            del pins[a.PATS[1]]
            with self.assertRaises(ValueError):a.review(m,cache)
if __name__=='__main__':unittest.main()

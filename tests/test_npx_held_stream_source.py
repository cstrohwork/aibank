import gzip,hashlib,io,pathlib,tarfile,tempfile,unittest,xml.etree.ElementTree as ET
import npx_held_stream_source as s
import test_npx_held_row_review as fixture_module
import npx_held_row_review as r

class StreamSourceTest(unittest.TestCase):
    def read(self,raw,rec,limit=100_000):
        packed=gzip.compress(raw)
        record=dict(rec,raw_file='file.gz',raw_bytes=len(raw),archive_bytes=len(packed))
        tmp=io.BytesIO()
        with tarfile.open(fileobj=tmp,mode='w') as t:
            item=tarfile.TarInfo('file.gz');item.size=len(packed);t.addfile(item,io.BytesIO(packed))
        tmp.seek(0)
        with tarfile.open(fileobj=tmp,mode='r:') as t,tempfile.TemporaryDirectory() as d:
            with s.verified_original(t,record,limit,d) as spool:
                witness={}
                with s.document_stream(spool,r.validate_identity,record,witness) as (cover,rows):
                    observed=[(ET.tostring(x),r.row_review(x,i)) for i,x in enumerate(rows,1)]
                return cover,observed,witness
    def test_exact_hc_scope_does_not_relax_general_limit(self):
        record={'accession':s.HC_ACCESSION,'sha256':s.HC_RAW_SHA,'raw_bytes':s.HC_RAW_BYTES,'release_asset_sha256':s.HC_ASSET_SHA}
        self.assertTrue(s.original_bound_allowed(record,s.HC_RAW_BYTES))
        for k in record:
            wrong=record.copy();wrong[k]=1 if k=='raw_bytes' else 'other'
            self.assertFalse(s.original_bound_allowed(wrong,s.HC_RAW_BYTES))
        self.assertFalse(s.original_bound_allowed(record,s.HC_RAW_BYTES+1))
        self.assertFalse(s.original_bound_allowed(record,s.MAX_STREAM_ORIGINAL))
    def test_specific_large_pin_requires_explicit_singleton_and_all_identity_fields(self):
        for a,(sha,n,asset) in s.EXACT_HELD_PINS.items():
            rec={'accession':a,'sha256':sha,'raw_bytes':n,'release_asset_sha256':asset}
            self.assertTrue(s.original_bound_allowed(rec,n,a))
            self.assertFalse(s.original_bound_allowed(rec,n))
            self.assertFalse(s.original_bound_allowed(rec,n+1,a))
            self.assertFalse(s.original_bound_allowed(rec,n,'other'))
            for k in rec:
                bad=rec.copy();bad[k]=1 if k=='raw_bytes' else 'other'
                self.assertFalse(s.original_bound_allowed(bad,n,a))
        self.assertFalse(s.original_bound_allowed({'raw_bytes':1},60_000_000,'other'))
    def test_exact_small_tree_parity(self):
        raw,rec=fixture_module.HeldReviewTest().fixture()
        raw=raw.replace(b'</proxyVoteTable>',ET.tostring(fixture_module.HeldReviewTest().node('10'))+b'</proxyVoteTable>')
        rec['sha256']=hashlib.sha256(raw).hexdigest()
        witness={}
        cover,rows=r.source_rows(raw,rec,witness)
        self.assertEqual(self.read(raw,rec),(cover,[(ET.tostring(x),r.row_review(x,i)) for i,x in enumerate(rows,1)],witness))
    def test_size_and_hash_fail_closed(self):
        raw,rec=fixture_module.HeldReviewTest().fixture()
        with self.assertRaisesRegex(ValueError,'bound'):self.read(raw,rec,len(raw)-1)
        with self.assertRaisesRegex(ValueError,'hash/length'):self.read(raw,dict(rec,sha256='x'))
    def test_truncated_unsafe_and_late_invalid_xml(self):
        raw,rec=fixture_module.HeldReviewTest().fixture()
        for bad in (raw[:-6],raw.replace(b'<proxyVoteTable>',b'<!DOCTYPE x><proxyVoteTable>'),raw.replace(b'</proxyVoteTable>',b'<late></proxyVoteTable>')):
            with self.assertRaises((ValueError,ET.ParseError)):
                self.read(bad,dict(rec,sha256=hashlib.sha256(bad).hexdigest()))
if __name__=='__main__':unittest.main()

class ExactHeldPinParityTest(unittest.TestCase):
    def test_independent_exact_roster_and_bounds(self):
        import npx_held_row_review_readback as independent
        self.assertEqual(s.EXACT_HELD_PINS, independent.EXACT_HELD_PINS)
        self.assertEqual(s.MAX_STREAM_ORIGINAL, 25_000_000)
        # The largest recovered held original remains below the existing fixed
        # oversized-singleton ceiling; no generic relaxation.
        self.assertIn('0001438934-26-001930', s.EXACT_HELD_PINS)
        self.assertEqual(s.EXACT_HELD_PINS['0001438934-26-001930'][1], 189708444)
        for raw_hash, size, tar_hash in s.EXACT_HELD_PINS.values():
            self.assertEqual(len(raw_hash), 64)
            self.assertEqual(len(tar_hash), 64)
            self.assertGreater(size, 25_000_000)
            self.assertLessEqual(size, 190_000_000)

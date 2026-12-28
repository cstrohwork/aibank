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

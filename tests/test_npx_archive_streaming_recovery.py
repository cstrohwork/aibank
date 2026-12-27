import gzip,hashlib,io,pathlib,sys,tarfile,tempfile,time,unittest
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_partitioned_candidate as p

URL="https://github.com/cstrohwork/aibank/releases/download/test/asset.tar"
class Response(io.BytesIO):
    def __init__(self,data,expected=None):
        super().__init__(data)
        self.headers={"Content-Length":str(len(data) if expected is None else expected)}

class ArchiveStreamTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        self.data=b"archive evidence"*100
        self.digest=hashlib.sha256(self.data).hexdigest()
    def test_stream_exact_and_reuse(self):
        cache=p.ReleaseArchiveCache(self.root)
        self.addCleanup(cache.close)
        with patch.object(p.sec_history,"open_sec",return_value=Response(self.data)) as call:
            path=cache.get(URL,self.digest)
            self.assertEqual(path.read_bytes(),self.data)
            self.assertEqual(cache.get(URL,self.digest),path)
            self.assertEqual(call.call_count,1)
    def test_bad_digest_length_and_cap(self):
        target=self.root/"bad.tar"
        with patch.object(p.sec_history,"open_sec",return_value=Response(self.data)):
            with self.assertRaisesRegex(ValueError,"checksum mismatch"):p.download_archive_asset(URL,"0"*64,target)
            self.assertFalse(target.exists())
        with patch.object(p.sec_history,"open_sec",return_value=Response(self.data,len(self.data)+1)):
            with self.assertRaisesRegex(ValueError,"length mismatch"):p.download_archive_asset(URL,self.digest,target)
            self.assertFalse(target.exists())
        with patch.object(p.sec_history,"open_sec",return_value=Response(self.data)):
            with self.assertRaisesRegex(ValueError,"bounded disk download limit"):p.download_archive_asset(URL,self.digest,target,max_bytes=len(self.data)-1)
            self.assertFalse(target.exists())
    def test_prefetch_extracts_exact_member_from_streamed_tar(self):
        path=self.root/"source.tar"
        archive_data=gzip.compress(b"source record")
        member_name="history/raw/source.txt.gz"
        with tarfile.open(path,"w") as archive:
            member=tarfile.TarInfo(member_name);member.size=len(archive_data)
            archive.addfile(member,io.BytesIO(archive_data))
        accession="0000000001-26-000001"
        entries={accession:dict(status="archived",raw_file=member_name,release_asset_url=URL,
            release_asset_sha256=self.digest,filing_date="2026-08-01")}
        report=p.stage_originals(self.root,entries,set(),self.root/"cache",10000,time.monotonic()+3,
                                 SimpleNamespace(get=lambda *a,**k:path))
        self.assertEqual(report["cached_originals"],1)
        self.assertEqual(pathlib.Path(entries[accession]["raw_file"]).read_bytes(),archive_data)
        self.assertFalse(report["failed_archive_assets"])

    def test_restrict_source_and_preserve_numeric_holds(self):
        with self.assertRaisesRegex(ValueError,"unapproved"):p.download_archive_asset("https://example.com/asset.tar",self.digest,self.root/"bad")
        self.assertTrue(p.retryable_error("archive prefetch failed: Response exceeds configured byte limit; requires larger archive storage",1))
        self.assertFalse(p.retryable_error("split shares do not reconcile with proposal shares",1))
        self.assertFalse(p.retryable_error("archive prefetch failed: archive release checksum mismatch",1))
        self.assertFalse(p.retryable_error("archive prefetch failed: Response exceeds configured byte limit; requires larger archive storage",3))
if __name__=="__main__":unittest.main()

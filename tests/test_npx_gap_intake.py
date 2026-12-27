import gzip
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_gap_intake as g

class GapIntakeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)
        self.a="0000000001-26-000001"
        self.b="0000000001-26-000002"
        self.c="0000000001-26-000003"
        def entry(a,status="discovered"):
            return dict(cik="0000000001",name="Filer 1",form="N-PX",filing_date="2026-04-03",status=status,
                        source=f"https://www.sec.gov/Archives/edgar/data/1/{a}.txt")
        self.entries={self.a:entry(self.a),self.b:entry(self.b,"archived"),self.c:entry(self.c)}
        self.entries[self.b]["sha256"]="b"*64
        self.calls=[]
    def raw(self,accession,form="N-PX"):
        return (f"<SEC-DOCUMENT>{accession}.txt\n<SEC-HEADER>header\nACCESSION NUMBER: {accession}\n"
                f"CONFORMED SUBMISSION TYPE: {form}\nFILED AS OF DATE: 20260403\n"
                "FILER:\n\tCENTRAL INDEX KEY: 0000000001\n</SEC-HEADER>\n</SEC-DOCUMENT>\n").encode()
    def download(self,url,path,*args,**kwargs):
        a=url.split("/")[-1][:-4]
        self.calls.append(a)
        raw=self.raw(a)
        path.write_bytes(gzip.compress(raw))
        return dict(sha256=hashlib.sha256(raw).hexdigest(),raw_bytes=len(raw),archive_bytes=path.stat().st_size)
    def capture(self,latest=lambda:"pin",max_files=50):
        with patch.object(g.sec_history,"archive_submission",side_effect=self.download):
            return g.acquire(self.entries,self.root/"gap","pin",latest,300,max_files,100000)
    def test_only_missing_originals_and_reuse_retained_bundle(self):
        r=self.capture()
        self.assertEqual(self.calls,[self.a,self.c])
        self.assertEqual(r["remaining_missing"],0)
        overlay=dict(self.entries)
        self.assertEqual(g.apply_overlay(overlay,self.root/"gap"),2)
        self.assertEqual(overlay[self.b],self.entries[self.b])
        self.assertEqual(overlay[self.a]["sha256"],hashlib.sha256(self.raw(self.a)).hexdigest())
        g.pack(self.root/"gap",self.root/"gap.tar",r)
        g.restore(self.root/"gap.tar",self.root/"restored")
        self.assertEqual(g.apply_overlay(dict(self.entries),self.root/"restored"),2)
        self.capture()
        self.assertEqual(self.calls,[self.a,self.c])
    def test_stale_pin_and_shared_duplicate_protection(self):
        r=self.capture(lambda:"new-pin")
        self.assertEqual(self.calls,[])
        self.assertIn("main advanced",r["deferred_reason"])
        self.assertEqual(r["remaining_missing"],2)
    def test_shared_digest_conflict_fails_closed(self):
        r=self.capture(max_files=1)
        self.entries[self.a].update(status="archived",sha256="0"*64)
        with self.assertRaisesRegex(ValueError,"digest conflict"):
            g.apply_overlay(self.entries,self.root/"gap")
        self.entries[self.a]["sha256"]=r["captured"][self.a]["sha256"]
        self.assertEqual(g.apply_overlay(self.entries,self.root/"gap"),0)
    def test_bad_sec_identity_and_modified_gzip_are_never_admitted(self):
        self.capture(max_files=1)
        path=self.root/"gap"/(self.a+".txt.gz")
        path.write_bytes(gzip.compress(self.raw(self.a,"N-PX/A")))
        with self.assertRaisesRegex(ValueError,"conflicts with catalogue"):
            g.apply_overlay(dict(self.entries),self.root/"gap")
    def test_http_access_hold_stops_acquisition(self):
        with patch.object(g.sec_history,"archive_submission",side_effect=urllib.error.HTTPError("https://www.sec.gov",403,"denied",None,None)) as mocked:
            r=g.acquire(self.entries,self.root/"gap","pin",lambda:"pin",300,50,100000)
        self.assertEqual(mocked.call_count,1)
        self.assertEqual(r["retained_captures"],0)
        self.assertEqual(r["remaining_missing"],2)
        self.assertIn("access",r["deferred_reason"])

if __name__=="__main__": unittest.main()

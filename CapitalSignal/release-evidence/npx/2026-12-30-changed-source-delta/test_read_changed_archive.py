import contextlib
import gzip
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import read_changed_archive as runner
from calendar_cutoff_ledger import ARCH, PARTS, git_blob, sha, packed

A = "0000000001-26-000001"
B = "0000000001-26-000002"


def row(a, q, archived=False):
    date = {1:"2026-02-01",2:"2026-05-01",3:"2026-08-01",4:"2026-11-01"}[q]
    r = {"accession":a,"cik":"1","form":"N-PX","filing_date":date}
    if archived:
        r.update(status="archived",sha256="d"*64,raw_bytes=10)
    return r


class TestRunner(unittest.TestCase):
    def run_fixture(self, mode):
        blobs, calls = {}, []
        def pin(obj):
            b = gzip.compress(packed(obj),mtime=0)
            h = git_blob(b)
            blobs[h]=b
            return {"git_blob":h,"compressed_bytes":len(b),"sha256":sha(b)}
        pins = {}
        for q,p in zip((3,1,2,4),PARTS):
            acc = f"0000000001-26-{q+10:06}"
            pins[p] = pin([row(acc,q)])
        old = {"schema":"npx-cutoff-input-v1","main_commit":"a"*40,
               "observed_utc":"2026-12-30T17:00:00Z",
               "source_review_url":"https://github.com/cstrohwork/aibank/issues/52",
               "pins":{**pins,ARCH:pin({A:row(A,3,True)})}}
        new = dict(old,main_commit="b"*40,observed_utc="2026-12-30T18:00:00Z",
                   pins={**pins,ARCH:pin({A:row(A,3,True),B:row(B,4,True)})})
        if mode == "unchanged":
            new["pins"][ARCH]=old["pins"][ARCH]
        if mode == "changed_catalogue":
            new["pins"][PARTS[0]]=pin([])
        def fetch(commit,path,p):
            calls.append((commit,path,p["git_blob"]))
            return blobs[p["git_blob"]]
        with tempfile.TemporaryDirectory() as d:
            start=os.getcwd()
            try:
                os.chdir(d)
                Path("old.json").write_text(json.dumps(old))
                Path("new.json").write_text(json.dumps(new))
                stdout=io.StringIO()
                with patch.object(runner,"get_blob",side_effect=fetch),contextlib.redirect_stdout(stdout):
                    if mode != "normal":
                        with self.assertRaises(ValueError):
                            runner.main("old.json","new.json")
                        self.assertEqual(calls,[])
                        return
                    runner.main("old.json","new.json")
                report=json.loads(stdout.getvalue().split("NPX_CHANGED_ARCHIVE_RECEIPT ")[1])
                self.assertEqual([x[1] for x in calls],list(PARTS)+[ARCH,ARCH])
                self.assertEqual(report["unique_path_blob_reads"],6)
                self.assertEqual(report["changed_accession_keys"],[B])
                self.assertEqual(report["complete_delta"][B]["reasons"],["newly_observed"])
                self.assertFalse(report["release_admission_authorized"])
                self.assertFalse(report["calendar_close_accepted"])
            finally:
                os.chdir(start)

    def test_exact_changed_read(self):
        self.run_fixture("normal")
    def test_unchanged_no_network(self):
        self.run_fixture("unchanged")
    def test_catalogue_changed_no_network(self):
        self.run_fixture("changed_catalogue")

if __name__ == "__main__":
    unittest.main()

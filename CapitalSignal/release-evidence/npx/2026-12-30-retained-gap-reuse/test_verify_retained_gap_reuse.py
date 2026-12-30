"""Bounded synthetic failure cases; real data replay is separate receipt."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest
import verify_retained_gap_reuse as v

ROW={"accession":"0000000001-26-000002","cik":"0000000001","form":"N-PX","filing_date":"2026-04-22"}
RAW=b"""<SEC-HEADER>
ACCESSION NUMBER:\t0000000001-26-000002
CONFORMED SUBMISSION TYPE:\tN-PX
CONFORMED PERIOD OF REPORT:\t20250630
FILED AS OF DATE:\t20260422
CENTRAL INDEX KEY:\t0000000001
</SEC-HEADER>
"""

class Gates(unittest.TestCase):
    def test_exact_header_preserves_reporting_vs_filing(self):
        self.assertEqual(v.literal_header(RAW,ROW),"20250630")
    def test_accession_mismatch_refused(self):
        with self.assertRaises(ValueError):v.literal_header(RAW.replace(b"0000000001-26-000002",b"0000000001-26-000003"),ROW)
    def test_amendment_mismatch_refused(self):
        with self.assertRaises(ValueError):v.literal_header(RAW.replace(b"N-PX",b"N-PX/A"),ROW)
    def test_cik_duplicate_and_date_mismatch_refused(self):
        for raw in (RAW.replace(b"</SEC-HEADER>",b"CENTRAL INDEX KEY: 0000000001\n</SEC-HEADER>"),
                    RAW.replace(b"20260422",b"20260423")):
            with self.assertRaises(ValueError):v.literal_header(raw,ROW)
    def test_large_gzip_refused(self):
        self.assertEqual(v.ungzip(gzip.compress(b"abc"),3),b"abc")
        with self.assertRaises(ValueError):v.ungzip(gzip.compress(b"abcd"),3)
    def test_exact_pins_require_both_digest_and_git_blob(self):
        b=b"test"
        pin={"bytes":len(b),"sha256":v.sha(b),"git_blob":v.git_blob(b)}
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"file";f.write_bytes(b)
            self.assertEqual(v.pinned(f,pin,10),b)
            for diff in ({"sha256":"0"*64},{"git_blob":"0"*40},{"bytes":3},{"bytes":11}):
                with self.assertRaises(ValueError):v.pinned(f,{**pin,**diff},10)
    def test_duplicate_json_object_rejected(self):
        with self.assertRaises(ValueError):v.decode(b'{"x":1,"x":2}')
    def test_roster_canonical_digest_bound_to_all_keys(self):
        a=["0000000001-26-000002","0000000001-26-000003"]
        self.assertNotEqual(v.sha(v.packed(a)),v.sha(v.packed(a[1:])))
        self.assertEqual(v.packed(a),json.dumps(a,separators=(",",":")).encode())

if __name__=="__main__":unittest.main()

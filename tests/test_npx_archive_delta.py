import copy
import gzip
import json
import pathlib
import sqlite3
import tempfile
import unittest

import npx_archive_delta as d

def source(n,cik="0001234567",date="2026-12-28",form="N-PX"):
    key=f"0000000001-26-{n:06}"
    sha=f"{n:064x}"
    return {"accession":key,"cik":cik,"form":form,"filing_date":date,"sha256":sha,
        "status":"archived","source":f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{key}.txt",
        "raw_bytes":11,"release_asset_sha256":"a"*64,
        "release_asset_url":"https://github.com/cstrohwork/aibank/releases/download/sec-history-raw-2026-12-29/sec-"+("a"*24)+".tar"}

def ledger(r,annual=8):
    return dict(zip(("accession","reporting_investor_id","form","filing_date","source_url","source_raw_sha256"),d.source_tuple(r)),parse_state="parsed",source_error=None,as_filed_proposals=8,annual_proposals=annual)

class ArchiveDelta(unittest.TestCase):
    def setUp(self):
        self.one=source(1,date="2026-08-28")
        self.two=source(2)
        self.old={self.one["accession"]:self.one}
        self.new={**self.old,self.two["accession"]:self.two}
        self.rows=[ledger(self.one)]
    def test_new_unknown_and_affected_positive_annual_fail_closed(self):
        r=d.reconcile(self.old,self.new,self.rows)
        p=r["new_archive_only"][0]
        self.assertEqual(r["current_known_inventory"],2)
        self.assertEqual(r["current_unloaded_inventory"],1)
        self.assertEqual(r["new_annual_admissions"],0)
        for field in ("report_period","report_type","parse_state","source_error","as_filed_proposals","annual_proposals","eligible_shares","non_voted_shares"):
            self.assertIsNone(p[field])
        self.assertFalse(p["annual_admission"])
        self.assertEqual(r["retained_candidate"]["annual_gated_proposals"],8)
        self.assertTrue(r["affected_filers"]["cik:0001234567"]["requires_recompute_filer_wide_gate_before_promotion"])
        self.assertEqual(r["affected_filers"]["cik:0001234567"]["prior_annual_gated_proposals"],8)
        self.assertEqual(r["current_known_quarter_form"]["Q4"]["N-PX"],1)
    def test_unchanged_no_new_pending(self):
        r=d.reconcile(self.old,self.old,self.rows)
        self.assertEqual(r["current_known_inventory"],1)
        self.assertFalse(r["new_archive_only"])
        self.assertFalse(r["affected_filers"])
    def test_shared_overlap_exact_only(self):
        r=d.reconcile(self.old,self.new,self.rows+[ledger(self.two,0)])
        self.assertEqual(r["current_known_inventory"],2)
        self.assertEqual(r["new_shared_previously_isolated_overlap"],[self.two["accession"]])
        self.assertFalse(r["new_archive_only"])
        rows=self.rows+[dict(ledger(self.two),source_raw_sha256="f"*64)]
        with self.assertRaisesRegex(ValueError,"shared/isolated source tuple conflict"):
            d.reconcile(self.old,self.new,rows)
    def test_previous_change_removal_and_tuple_mismatch_fail(self):
        changed=copy.deepcopy(self.new)
        changed[self.one["accession"]]["raw_bytes"]=22
        with self.assertRaisesRegex(ValueError,"prior archive lineage differs"):
            d.reconcile(self.old,changed,self.rows)
        with self.assertRaisesRegex(ValueError,"prior archive lineage differs"):
            d.reconcile(self.old,{self.two["accession"]:self.two},self.rows)
        with self.assertRaisesRegex(ValueError,"predecessor source tuple mismatch"):
            d.reconcile(self.old,self.new,[dict(self.rows[0],form="N-PX/A")])
    def test_duplicate_ledger_json_and_invalid_date_rejected(self):
        with self.assertRaisesRegex(ValueError,"duplicate retained ledger"):
            d.reconcile(self.old,self.new,self.rows*2)
        with self.assertRaisesRegex(ValueError,"duplicate JSON key"):
            json.loads('{"x":1,"x":2}',object_pairs_hook=d.unique_pairs)
        bad=copy.deepcopy(self.new)
        bad[self.two["accession"]]["filing_date"]="2026-02-30"
        with self.assertRaisesRegex(ValueError,"invalid N-PX filing date"):
            d.reconcile(self.old,bad,self.rows)
    def test_asset_pin_and_ledger_source_mismatch(self):
        bad=copy.deepcopy(self.new)
        bad[self.two["accession"]]["release_asset_sha256"]="b"*64
        with self.assertRaisesRegex(ValueError,"retained asset URL/digest mismatch"):
            d.reconcile(self.old,bad,self.rows)
    def test_noncalendar_excluded_and_amended_separately(self):
        other=source(3,date="2025-12-31")
        amendment=source(4,form="N-PX/A")
        r=d.reconcile(self.old,{**self.new,other["accession"]:other,amendment["accession"]:amendment},self.rows)
        self.assertEqual(r["current_shared"],3)
        self.assertEqual(r["current_shared_quarter_form"]["Q4"]["N-PX/A"],1)
    def test_actual_sql_roundtrip_and_nonadmission_constraint(self):
        r=d.reconcile(self.old,self.new,self.rows)
        r.update(previous_archive={},current_archive={},ledger_sha256="x",main_commit="y")
        with tempfile.TemporaryDirectory() as td:
            path=pathlib.Path(td)/"db.sqlite"
            rec=d.write_sql(path,r)
            self.assertEqual(rec["rows"],1)
            with sqlite3.connect(path) as conn:
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("UPDATE pending_archive_only SET annual_admission=1")
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("UPDATE pending_archive_only SET annual_proposals=0")
            with self.assertRaises(FileExistsError):
                d.write_sql(path,r)
    def test_exact_git_pin(self):
        with tempfile.TemporaryDirectory() as td:
            path=pathlib.Path(td)/"archive.gz"
            raw=gzip.compress(json.dumps(self.old).encode(),mtime=0)
            path.write_bytes(raw)
            self.assertEqual(d.exact_archive(path,d.git_blob(raw))[0],self.old)
            with self.assertRaisesRegex(ValueError,"archive Git pin mismatch"):
                d.exact_archive(path,"0"*40)

if __name__=="__main__": unittest.main()

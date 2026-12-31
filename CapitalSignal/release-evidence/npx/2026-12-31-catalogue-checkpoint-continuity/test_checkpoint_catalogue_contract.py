import datetime as dt
import json
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import yaml
import sec_history as writer
from checkpoint_catalogue_contract import propose, blob, BASE_BLOB, PATH
from reconcile_checkpoint import reconcile

HERE=Path(__file__).parent
SRC=(HERE/"sec-history.yml").read_text()
BASE=Path("CapitalSignal/data/history")
CAT=BASE/"catalogue/2026Q4.json.gz"
META=BASE/"catalogue/2026Q4.meta.json"
ARCH=BASE/"archive_state.json.gz"
STATS=BASE/"status.json"
A="0000000001-26-000001"
B="0000000002-26-000002"
MASTER_OLD=f"1|Fixture A|N-PX|2026-10-01|edgar/data/1/{A}.txt\n".encode()
MASTER_NEW=MASTER_OLD+f"2|Fixture B|N-PX|2026-12-30|edgar/data/2/{B}.txt\n".encode()

def child(src,name):
    return next(x for x in yaml.safe_load(src)["jobs"]["backfill"]["steps"] if x.get("name")==name)

def stage_command(src):
    s=child(src,"Persist acquired SEC evidence before derived rebuild")["run"]
    return shlex.split(next(l.strip() for l in s.splitlines() if l.strip().startswith("git add ")))[1:]

def git(root,*args):
    return subprocess.run(["git","-C",str(root),*args],check=True,capture_output=True).stdout

class CheckpointContract(unittest.TestCase):
    def test_workflow_change_is_minimal(self):
        self.assertEqual(blob(SRC.encode()),BASE_BLOB)
        new=propose(SRC)
        before=yaml.safe_load(SRC)
        after=yaml.safe_load(new)
        old_upload=child(SRC,"Retain a recoverable checkpoint before publication")
        new_upload=child(new,"Retain a recoverable checkpoint before publication")
        self.assertNotIn(PATH,old_upload["with"]["path"].splitlines())
        self.assertIn(PATH,new_upload["with"]["path"].splitlines())
        self.assertEqual(set(stage_command(new))-set(stage_command(SRC)),{PATH})
        self.assertEqual(set(stage_command(SRC))-set(stage_command(new)),set())
        for k in ("concurrency","permissions",True):
            self.assertEqual(before[k],after[k])
        with self.assertRaises(ValueError):propose(SRC+"\n# drift")
    def test_actual_writer_fixture_checkpoint_loss_and_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); data=root/"CapitalSignal/data"
            git(root,"init","-q");git(root,"config","user.name","fixture");git(root,"config","user.email","fixture@example.invalid")
            rows=writer.parse_master(MASTER_OLD,"2026-10-01")
            writer.save(root/CAT,rows);writer.save(root/META,{"source":"fixture","fetched_date":"2026-12-29","filings":1})
            state={A:{"status":"archived","sha256":"a"*64,"raw_bytes":1}}
            writer.save(root/ARCH,state);writer.save(root/STATS,{"fixture":"old"})
            writer.save(root/BASE/"normalized/fixture.json",{"fixture":True})
            git(root,"add",str(BASE));git(root,"commit","-qm","fixture baseline")
            old_cat=git(root,"show",f"HEAD:{CAT}")
            old_archive=(root/ARCH).read_bytes()
            with patch.object(writer,"fetch",return_value=MASTER_NEW),patch.object(writer,"current_feed_rows",return_value=[]):
                actual,errors=writer.catalogue(data,"2026-10-01",dt.date(2026,12,30))
            self.assertEqual(errors,[])
            metrics=writer.investor_filing_period(actual,state,"2026-10-01","2026-12-30")
            self.assertEqual(metrics["by_form"]["N-PX"]["discovered"],2)
            self.assertEqual(metrics["by_form"]["N-PX"]["archived"],1)
            self.assertEqual(metrics["by_form"]["N-PX"]["pending"],1)
            writer.save(root/STATS,metrics)
            fresh_cat=(root/CAT).read_bytes();fresh_meta=(root/META).read_bytes()
            self.assertNotEqual(fresh_cat,old_cat)
            git(root,*stage_command(SRC))
            self.assertEqual(git(root,"show",f":{CAT}"),old_cat)
            self.assertEqual(json.loads(git(root,"show",f":{STATS}"))["by_form"]["N-PX"]["discovered"],2)
            git(root,*stage_command(propose(SRC)))
            self.assertEqual(git(root,"show",f":{CAT}"),fresh_cat)
            self.assertEqual(git(root,"show",f":{META}"),fresh_meta)
            self.assertEqual(git(root,"show",f":{ARCH}"),old_archive)
            self.assertEqual([x["accession"] for x in writer.load(root/CAT,[])],[A,B])
            self.assertEqual(git(root,"diff","--cached","--name-only").decode().splitlines(),[str(CAT),str(META),str(STATS)])

class ReconcileContract(unittest.TestCase):
    def make(self,d=2,a=1,p=1):
        status=json.dumps({"investor_filings":{"current_quarter_start":"2026-10-01","as_of_date":"2026-12-30","current_quarter":{"by_form":{
            "N-PX":{"discovered":d,"archived":a,"pending":p,"failed":0,"deferred":0},"N-PX/A":{"discovered":0,"archived":0,"pending":0,"failed":0,"deferred":0}}}},"checked_at":"fixture"}).encode()
        s={"known":1,"not_source_pinned":0,"identity_clean_known_by_quarter_form":{"Q4":{"N-PX":1,"N-PX/A":0}},"identity_clean_pinned_by_quarter_form":{"Q4":{"N-PX":1,"N-PX/A":0}}}
        l={"schema":"npx-calendar-cutoff-ledger-v1","current_summary":s,"current_manifest":{"main_commit":"fixture","other_metadata_pins":{"status.json":blob(status)}},"current_full_ledger":{A:{"source_pin_in_archive_metadata":True}},"current_inputs":{},"prior_inputs":{},"prior_physical_receipt_crosscheck":True,"changed_accession_count":0,"changes_sha256":"fixture"}
        return l,status
    def test_status_delta_held_not_exact_accession(self):
        l,s=self.make();x=reconcile(l,s)
        f=x["q4_status_vs_retained_identity"]["N-PX"]
        self.assertEqual(f["unresolved_discovery_delta"],1)
        self.assertIsNone(f["exact_accessions_from_aggregate_delta"])
        self.assertFalse(x["calendar_close_accepted"])
        self.assertFalse(x["canonical_admission"])
    def test_status_blob_mismatch_and_arithmetic_fail_closed(self):
        l,s=self.make();self.assertRaises(ValueError,reconcile,l,s+b" ")
        l,s=self.make(2,1,0);self.assertRaises(ValueError,reconcile,l,s)
    def test_equal_counts_not_identity_proof(self):
        l,s=self.make(1,1,0)
        x=reconcile(l,s)["q4_status_vs_retained_identity"]["N-PX"]
        self.assertEqual(x["source_status"],"roster_comparison_equal_not_proof_of_identity")

if __name__=="__main__":unittest.main()

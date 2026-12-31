"""Fixture tests, including the real exact #466 restore implementation (local copy)."""
import gzip,json,os,pathlib,tempfile,unittest
from unittest import mock
from failed_checkpoint_catalogue_audit import audit,sha,pinned
import sec_history
import sec_worker_control

Q4="catalogue/2026Q4.json.gz"
Q1="catalogue/2027Q1.json.gz"
A="0000000001-26-000001"
B="0000000002-26-000002"
C="0000000003-26-000003"
def row(acc,form="N-PX",date="2026-12-31",**kw):
    cik=acc[:10]
    return dict(accession=acc,cik=cik,form=form,filing_date=date,
        source=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}.txt",
        discovery_source="sec_latest_filings_atom",**kw)
def ledger_rec(r,pinned=True,catalogue=True):
    i={k:r[k] for k in ("cik","form","filing_date")}
    i["source_ref"]={"source":r["source"]}
    return {"catalogue":[i] if catalogue else [],"archive":[i] if pinned else [],
            "source_pin_in_archive_metadata":pinned,"conflicts":[],"status":"fixture"}
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=pathlib.Path(self.temp.name)
        self.root=self.base/"checkpoint"
        (self.root/"catalogue").mkdir(parents=True)
        self.ledger=json.dumps({"schema":"npx-calendar-cutoff-ledger-v1","current_summary":{"known":2},
               "current_full_ledger":{A:ledger_rec(row(A)),B:ledger_rec(row(B),False)},
               "current_manifest":{"main_commit":"fixture"}}).encode()
    def manifest(self, files):
        pins={}
        for k,rows in files.items():
            sec_history.save(self.root/k,rows)
            pins[k]=sha((self.root/k).read_bytes())
        return {"schema":"npx-failed-checkpoint-audit-input-v1","source":{"kind":"fixture"},
                "ledger_sha256":sha(self.ledger),"catalogue_sha256":pins}
    def test_real_restore_discards_metadata_before_audit_handoff(self):
        m=self.manifest({Q4:[row(A),row(C,"N-PX/A")]})
        sec_history.save(self.root/"archive_state.json.gz",{})
        sec_history.save(self.root/"status.json",{"checked_at":"2026-12-31T20:00:00Z"})
        shared=self.base/"main"
        sec_history.save(shared/"history"/Q4,[row(A)])
        before=(shared/"history"/Q4).read_bytes()
        extracted=[]
        def download(*args):
            dst=pathlib.Path(args[-1]); extracted.append(dst)
            import shutil
            shutil.copytree(self.root,dst,dirs_exist_ok=True)
        def api(path):
            if path.endswith("/artifacts"):
                return {"artifacts":[{"name":"sec-history-checkpoint","expired":False}]}
            return {"workflow_runs":[{"id":123,"status":"completed","conclusion":"failure"}]}
        with mock.patch.object(sec_worker_control,"gh",side_effect=download),mock.patch.object(sec_worker_control,"api",side_effect=api),mock.patch.dict(os.environ,{"GITHUB_REPOSITORY":"fixture/repo"}):
            sec_worker_control.restore(root=shared)
        self.assertFalse(extracted[0].exists())
        self.assertEqual((shared/"history"/Q4).read_bytes(),before)
        self.assertFalse((shared/"history/status.json").exists())
        self.assertFalse((shared/"history/archive_state.json.gz").exists())
        out=audit(self.root,m,self.ledger)
        self.assertEqual(out["dispositions"],{"known_pinned_identity_no_duplicate_acquisition":1,
             "new_checkpoint_identity_verify_with_shared_writer":1})
        self.assertEqual(out["review_items"][C]["observations"][0]["identity"][1],"N-PX/A")
        self.assertFalse(out["canonical_admission"])
    def test_gap_and_known_conflict(self):
        m=self.manifest({Q4:[row(A,"N-PX/A"),row(B),row(C)]})
        o=audit(self.root,m,self.ledger)
        self.assertEqual(o["dispositions"],{"retained_identity_conflict_hold":1,"known_unpinned_source_gap_shared_writer":1,"new_checkpoint_identity_verify_with_shared_writer":1})
        self.assertFalse(o["all_four_calendar_inputs_present"])
    def test_wrong_quarter_and_conflicting_duplicate(self):
        m=self.manifest({Q4:[row(C)],Q1:[row(C,"N-PX/A")]})
        o=audit(self.root,m,self.ledger)
        self.assertEqual(o["dispositions"],{"checkpoint_identity_or_quarter_conflict_hold":1})
        self.assertEqual(len(o["review_items"][C]["observations"]),2)
    def test_adjacent_date_exclusion(self):
        m=self.manifest({Q1:[row(C,date="2027-01-01")]})
        o=audit(self.root,m,self.ledger)
        self.assertEqual(o["dispositions"],{"outside_calendar_review_only":1})
    def test_source_link_conflict(self):
        r=row(C);r["source"]="https://example.invalid"
        self.assertEqual(audit(self.root,self.manifest({Q4:[r]}),self.ledger)["dispositions"],{"checkpoint_source_link_conflict_hold":1})
    def test_digest_wrong_or_tampered_ledger(self):
        m=self.manifest({Q4:[row(C)]})
        with self.assertRaisesRegex(ValueError,"ledger digest"):
            audit(self.root,m,self.ledger+b" ")
        (self.root/Q4).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError,"input digest"):
            audit(self.root,m,self.ledger)
    def test_symlink_and_untrusted_paths(self):
        m=self.manifest({Q4:[row(C)]})
        p=self.root/Q4; target=p.with_suffix(".copy");p.rename(target);p.symlink_to(target)
        with self.assertRaisesRegex(ValueError,"non-symlink"):
            audit(self.root,m,self.ledger)
        m["catalogue_sha256"]["../invalid.gz"]="a"*64
        with self.assertRaisesRegex(ValueError,"unsupported"):
            audit(self.root,m,self.ledger)
    def test_missing_artifact_pins(self):
        m=self.manifest({Q4:[row(C)]});m["source"]={"kind":"failed_checkpoint"}
        with self.assertRaisesRegex(ValueError,"source identifiers"):
            audit(self.root,m,self.ledger)
    def test_bound_enforced_without_assert(self):
        p=self.base/"bound";p.write_bytes(b"too big")
        with self.assertRaisesRegex(ValueError,"exceeds bound"):
            pinned(p,sha(b"too big"),3)
if __name__=="__main__":
    unittest.main()

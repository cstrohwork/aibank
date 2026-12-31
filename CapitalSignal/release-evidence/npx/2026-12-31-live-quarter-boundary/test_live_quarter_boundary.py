"""Regression using exact current shared writer in temporary directories, no SEC network."""
import datetime as dt
import gzip
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch
import audit_adjacent_quarter as audit
from quarter_catalogue_patch import propose,blob,BASE_BLOB

HERE=Path(__file__).resolve().parent
SRC=Path(os.environ.get("NPX_WRITER_SRC",HERE.parent/"source/sec_history.py")).read_text()
A="0000000001-26-000001"; B="0000000002-26-000002"; C="0000000003-26-000003"; D="0000000004-27-000001"; E="0000000005-27-000002"
def row(acc,date,form="N-PX"):
    return {"accession":acc,"cik":str(int(acc[:10])),"form":form,"filing_date":date,
            "source":"https://www.sec.gov/Archives/edgar/data/"+str(int(acc[:10]))+"/"+acc+".txt","name":"synthetic"}
def module(source,name):
    w=types.ModuleType(name);w.__file__=str(HERE.parent/"source/sec_history.py")
    exec(compile(source,w.__file__,"exec"),w.__dict__)
    return w
def build(w,root,live=None):
    cat=root/"history/catalogue";cat.mkdir(parents=True)
    prior=[row(A,"2026-12-30")]
    master=[row(D,"2027-01-02")]
    w.save(cat/"2026Q4.json.gz",prior)
    w.save(cat/"2026Q4.meta.json",{"fetched_date":"2026-12-31","filings":1,"source":"fixture"})
    w.save(cat/"2027Q1.json.gz",master)
    w.save(cat/"2027Q1.meta.json",{"fetched_date":"2027-01-02","filings":1,"source":"fixture"})
    live=live if live is not None else [row(B,"2026-12-31"),row(C,"2026-12-31","N-PX/A"),row(E,"2027-01-02")]
    with patch.object(w,"fetch",side_effect=AssertionError("unexpected SEC request")),patch.object(w,"current_feed_rows",return_value=live) as feed:
        got,err=w.catalogue(root,"2026-10-01",dt.date(2027,1,2))
    return got,err,cat,feed.call_args

class ExactWriter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old=module(SRC,"fixture_writer_old");cls.new=module(propose(SRC),"fixture_writer_new")
    def test_actual_original_misroutes_both_late_filing_types(self):
        self.assertEqual(blob(SRC.encode()),BASE_BLOB)
        with tempfile.TemporaryDirectory() as d:
            got,err,cat,call=build(self.old,Path(d))
            self.assertEqual(err,[])
            self.assertEqual({x["accession"] for x in got},{A,B,C,D,E})
            self.assertEqual({x["accession"] for x in self.old.load(cat/"2026Q4.json.gz")},{A})
            self.assertEqual({x["accession"] for x in self.old.load(cat/"2027Q1.json.gz")},{B,C,D,E})
            self.assertEqual(call.args[1],{A,D})
    def test_patch_retains_literal_quarter_and_original_row_values(self):
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            old,oe,oc,old_call=build(self.old,Path(a))
            new,ne,nc,new_call=build(self.new,Path(b))
            self.assertEqual(oe,[]);self.assertEqual(ne,[]);self.assertEqual(old,new)
            self.assertEqual(old_call,new_call)
            self.assertEqual(self.new.load(nc/"2026Q4.json.gz"),[row(A,"2026-12-30"),row(B,"2026-12-31"),row(C,"2026-12-31","N-PX/A")])
            self.assertEqual(self.new.load(nc/"2027Q1.json.gz"),[row(D,"2027-01-02"),row(E,"2027-01-02")])
            for f in ("2026Q4.meta.json","2027Q1.meta.json"):
                self.assertEqual((oc/f).read_bytes(),(nc/f).read_bytes())
            before={f.name:f.read_bytes() for f in nc.iterdir()}
            with patch.object(self.new,"fetch",side_effect=AssertionError("unexpected SEC request")),patch.object(self.new,"current_feed_rows",return_value=[]) as f:
                again,errors=self.new.catalogue(Path(b),"2026-10-01",dt.date(2027,1,2))
            self.assertEqual(errors,[]);self.assertEqual({x["accession"] for x in again},{A,B,C,D,E});self.assertEqual(f.call_args.args[1],{A,B,C,D,E})
            self.assertEqual(before,{f.name:f.read_bytes() for f in nc.iterdir()})
    def test_invalid_date_fails_reader_without_partial_catalogue_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            got,err,cat,_=build(self.new,Path(d),[row(B,"2026-12-31"),row(C,"2026-12-32")])
            self.assertEqual(len(err),1)
            self.assertEqual({x["accession"] for x in got},{A,D})
            self.assertEqual({x["accession"] for x in self.new.load(cat/"2026Q4.json.gz")},{A})
            self.assertEqual({x["accession"] for x in self.new.load(cat/"2027Q1.json.gz")},{D})
    def test_source_drift_rejected(self):
        with self.assertRaises(ValueError):propose(SRC+"\n# drift")

class AdjacentAudit(unittest.TestCase):
    def inputs(self):
        prior=row(A,"2026-12-30");m={A:{"archive":[prior],"catalogue":[prior],"status":"catalogue_and_archive_pinned","source_pin_in_archive_metadata":True}}
        ledger={"schema":"npx-calendar-cutoff-ledger-v1","current_manifest":{"main_commit":"a"*40,"observed_utc":"2027-01-02T02:00:00Z"},"current_full_ledger":m,"current_summary":{"known":len(m),"full_ledger_sha256":audit.sha(audit.packed(m))},"calendar_close_accepted":False}
        l=audit.packed(ledger)
        x=gzip.compress(audit.packed([prior,row(B,"2026-12-31"),row(C,"2026-12-31","N-PX/A"),row(D,"2027-01-02"),row(C,"2026-12-31","N-PX")]),mtime=0)
        p={"path":audit.PATH,"main_commit":"a"*40,"observed_utc":"2027-01-02T02:01:00Z","git_blob":audit.git(x),"sha256":audit.sha(x),"compressed_bytes":len(x)}
        return l,x,p
    def test_new_and_duplicate_preserved_as_hold_not_admission(self):
        l,x,p=self.inputs();r=audit.review(l,audit.sha(l),x,p)
        self.assertEqual(r["calendar_2026_distinct_adjacent_target_accessions"],3)
        self.assertEqual(r["calendar_2026_additional_exact_identity_holds"],2)
        self.assertEqual(r["already_observed_distinct"],1)
        self.assertEqual(r["other_filing_year_target_rows"],{"2027":1})
        self.assertIn("existing_archive_metadata_pin_preserved",r["adjacent_review_roster"][A]["hold_reasons"])
        self.assertIn("identity_disagreement_hold",r["adjacent_review_roster"][C]["hold_reasons"])
        self.assertFalse(r["calendar_close_accepted"]);self.assertFalse(r["canonical_admission"])
    def test_exact_bytes_commit_drift_and_ledger_digest_rejection(self):
        l,x,p=self.inputs()
        for change in ("main_commit","git_blob","sha256","compressed_bytes","observed_utc"):
            bad=dict(p);bad[change]={"main_commit":"b"*40,"git_blob":"b"*40,"sha256":"b"*64,"compressed_bytes":len(x)+1,"observed_utc":"2026-12-31T00:00:00Z"}[change]
            with self.subTest(change=change),self.assertRaises(ValueError):audit.review(l,audit.sha(l),x,bad)
        with self.assertRaises(ValueError):audit.review(l,audit.sha(l),x+b" ",p)
        v=json.loads(l);v["current_full_ledger"][A]["status"]="tampered";lr=audit.packed(v)
        with self.assertRaises(ValueError):audit.review(lr,audit.sha(lr),x,p)
    def test_actual_retained_ledger_with_synthetic_adjacent_duplicate(self):
        pth=os.getenv("NPX_TEST_ACTUAL_LEDGER")
        if not pth:self.skipTest("optional actual prior physical source receipt")
        l=Path(pth).read_bytes();o=json.loads(l)
        acc,rec=next((k,v) for k,v in o["current_full_ledger"].items() if v["source_pin_in_archive_metadata"] and v["catalogue"])
        ref=rec["catalogue"][0]; fixture={"accession":acc,"cik":ref["cik"],"filing_date":ref["filing_date"],"form":ref["form"]}
        x=gzip.compress(audit.packed([fixture]),mtime=0)
        p={"path":audit.PATH,"main_commit":o["current_manifest"]["main_commit"],"observed_utc":o["current_manifest"]["observed_utc"],"git_blob":audit.git(x),"sha256":audit.sha(x),"compressed_bytes":len(x)}
        r=audit.review(l,audit.sha(l),x,p)
        self.assertEqual(r["base_observed_known"],12310);self.assertEqual(r["already_observed_distinct"],1);self.assertEqual(r["calendar_2026_additional_exact_identity_holds"],0)
        self.assertFalse(r["observed_at_or_after_calendar_end"]);self.assertFalse(r["calendar_close_accepted"])

if __name__=="__main__":unittest.main()

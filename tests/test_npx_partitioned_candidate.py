import gzip
import hashlib
import pathlib
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_partitioned_candidate as p
import npx_voting as n
from test_npx_voting import filing

class PartitionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)
        self.original=filing()
        self.a="0000000001-26-000001"
        self.b="0000000002-26-000001"
        self.c="0000000001-26-000002"
        def entry(cik,form="N-PX",status="archived"):
            return dict(cik=str(cik).zfill(10),name=f"Filer {cik}",form=form,filing_date="2026-08-20",
                        source="https://www.sec.gov/Archives/example",status=status,
                        sha256=hashlib.sha256(self.original).hexdigest() if status=="archived" else None,
                        raw_file="original.gz")
        self.entries={self.a:entry(1),self.b:entry(2),self.c:entry(1,"N-PX/A","discovered")}
        (self.root/"original.gz").write_bytes(gzip.compress(self.original))
        self.baseline=self.root/"baseline.sqlite"
        db=n.open_db(self.baseline)
        n.inventory(db,self.entries.items())
        n.ingest(db,self.a,self.original)
        # Baseline older schema had not classified rows; derived migration must be safe.
        db.execute("DELETE FROM vote_split_classifications")
        db.execute("DELETE FROM proposal_vote_metrics")
        db.commit();db.close()
        self.group={a:r for a,r in self.entries.items() if p.partition(r["cik"])==1}

    def test_seed_preserves_prior_exact_rows_and_filer_gate(self):
        db,counts=p.seed_shard(self.root/"p01.sqlite",self.baseline,self.group,1)
        self.addCleanup(db.close)
        self.assertEqual(counts["proposals"],1)
        self.assertEqual(db.execute("SELECT accession FROM filings").fetchall(),[(self.a,)])
        self.assertEqual(db.execute("SELECT count(*) FROM annual_votes").fetchone(),(0,))
        self.assertEqual(db.execute("SELECT count(*) FROM proposal_vote_metrics").fetchone(),(1,))
        self.assertEqual(db.execute("SELECT count(*) FROM archive_inventory").fetchone(),(2,))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_other_partition_new_ingestion_checkpoint_resume(self):
        path=self.root/"p02.sqlite"
        group={self.b:self.entries[self.b]}
        db,counts=p.seed_shard(path,self.baseline,group,2)
        import time
        progress=p.process(db,group,self.root,time.monotonic()+10,10,False)
        # Mock only the disk boundary if executor has a smaller free-space budget.
        self.assertEqual(progress["new_filings"],1)
        result,compressed,manifest=p.checkpoint(db,path,group,2,"test","archive",p.sha(self.baseline),counts,progress)
        self.assertEqual(result["unattempted_archived"],0)
        self.assertEqual(result["proposals"],1)
        path.unlink()
        recovered,restored=p.recover_shard(path,compressed,result,group,2,p.sha(self.baseline))
        self.addCleanup(recovered.close)
        self.assertEqual(restored,counts)
        self.assertEqual(recovered.execute("SELECT count(*) FROM annual_governance_proposal_opposition").fetchone(),(1,))
        self.assertEqual(p.queue(recovered,group),[])

    def test_checkpoint_reader_artifact_preserves_source_gate_and_checksum(self):
        path=self.root/"p02.sqlite"
        group={self.b:self.entries[self.b]}
        db,counts=p.seed_shard(path,self.baseline,group,2)
        import time, json
        progress=p.process(db,group,self.root,time.monotonic()+10,10,False)
        checkpoint,_,manifest=p.checkpoint(db,path,group,2,"test","archive",p.sha(self.baseline),counts,progress)
        receipt,compressed,metadata=p.build_reader_artifact(path,manifest,self.root)
        self.assertEqual(receipt["rows"]["proposal"],checkpoint["annual_votes"])
        self.assertEqual(receipt["source_database_sha256"],checkpoint["database_sha256"])
        self.assertEqual(p.sha(compressed),receipt["gzip_sha256"])
        with gzip.open(compressed,"rb") as source:
            self.assertEqual(hashlib.sha256(source.read()).hexdigest(),receipt["read_database_sha256"])
        self.assertEqual(json.loads(metadata.read_text()),receipt)

    def test_prior_identity_checksum_and_missing_fail_closed(self):
        db=sqlite3.connect(self.baseline)
        self.addCleanup(db.close)
        altered={a:dict(r) for a,r in self.entries.items()}
        altered[self.a]["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"digest changed"):
            p.validate_prior(db,altered)
        altered=dict(self.entries);altered.pop(self.a)
        with self.assertRaisesRegex(ValueError,"prior accession absent"):
            p.validate_prior(db,altered)

    def test_filer_partition_is_stable_and_no_duplicate_assignment(self):
        self.assertEqual(p.partition("cik:0000000001"),p.partition("1"))
        self.assertNotEqual(p.partition("0000000001"),p.partition("0000000002"))
        self.assertEqual(p.partition("65"),p.partition("1"))
        self.assertEqual(p.inventory_fingerprint(self.group),p.inventory_fingerprint(dict(reversed(list(self.group.items())))))

    def test_reviewed_date_repair_exact_error_digest_and_baseline_gate(self):
        import json,time,re
        first=re.search(rb"<proxyTable>.*?</proxyTable>",self.original,re.S).group()
        raw=self.original.replace(first,first.replace(b"06/15/2026",b"14/10/2025")+first.replace(b"06/15/2026",b"05/06/2026"))
        (self.root/"original.gz").write_bytes(gzip.compress(raw))
        target="0000000003-26-000001"
        record=dict(self.entries[self.b],cik="0000000003",sha256=hashlib.sha256(raw).hexdigest())
        group={target:record}
        db,_=p.seed_shard(self.root/"p03.sqlite",self.baseline,group,3)
        self.addCleanup(db.close)
        error="proposal 1 lacks issuer, description or valid date"
        with db:db.execute("INSERT INTO ingestion_errors VALUES(?,?,?,1)",(target,"today",error))
        vals=[[1,"NVIDIA","67066G104","14/10/2025","2025-10-14"],
              [2,"NVIDIA","67066G104","05/06/2026","2026-06-05"]]
        digest=hashlib.sha256("".join(json.dumps(v,separators=(",",":"))+"\n" for v in vals).encode()).hexdigest()
        witnesses=[dict(ordinal=v[0],issuer=v[1],cusip=v[2],raw=v[3],normalized=v[4],
                         evidence_url="https://www.sec.gov/Archives/edgar/data/example") for v in vals]
        review={"accession":target,"repair_kind":"source_reviewed_meeting_dates",
                "source_raw_sha256":record["sha256"],"source_url":record["source"],"expected_error":error,
                "source_ordinal":1,"expected_proposals":2,"date_policy":"homogeneous_day_first",
                "report_start":"2025-07-01","report_period":"2026-06-30","date_patterns":{"day_first":1,"ambiguous":1},
                "date_vector_sha256":digest,"witnesses":witnesses}
        manifest=self.root/"repairs.json";manifest.write_text(json.dumps({"schema":2,"repairs":[review]}))
        reviewed=p.load_reviewed_repairs(manifest,group,{self.a})
        with self.assertRaisesRegex(ValueError,"baseline"):
            p.load_reviewed_repairs(manifest,group,{target})
        self.assertEqual(p.queue(db,group,True),[])
        self.assertFalse(p.reviewed_retry(target,dict(record,sha256="0"*64),error,1,reviewed))
        self.assertFalse(p.reviewed_retry(target,record,"split shares do not reconcile",1,reviewed))
        self.assertEqual(len(p.queue(db,group,False,reviewed)),1)
        progress=p.process(db,group,self.root,time.monotonic()+10,10,False,reviewed=reviewed)
        self.assertEqual(progress["new_filings"],1)
        self.assertEqual(progress["reviewed_repairs_admitted"][0]["previous_error"],error)
        self.assertEqual(db.execute("SELECT meeting_date FROM proposals ORDER BY ordinal").fetchall(),[("2025-10-14",),("2026-06-05",)])
        # Do not admit the same mixed date source without complete individual evidence.
        import io
        for bad in (dict(review,date_vector_sha256="0"*64),dict(review,date_policy="explicit_mixed",witnesses=witnesses[:1]),
                    dict(review,witnesses=[dict(witnesses[0],issuer="Wrong issuer"),witnesses[1]])):
            with self.assertRaises(ValueError):
                n.parse_stream(io.BytesIO(raw),lambda i,row:None,bad)
        self.assertEqual(json.loads(db.execute("SELECT raw_fields FROM proposals WHERE ordinal=2").fetchone()[0])["meetingDate"],"05/06/2026")
        self.assertEqual(db.execute("SELECT count(*) FROM ingestion_errors").fetchone(),(0,))

    def test_prior_source_reconciliation_error_not_retried_by_default(self):
        group={self.b:self.entries[self.b]}
        db,_=p.seed_shard(self.root/"p02.sqlite",self.baseline,group,2)
        self.addCleanup(db.close)
        with db: db.execute("INSERT INTO ingestion_errors VALUES(?,?,?,1)",(self.b,"today","split shares do not reconcile"))
        self.assertEqual(p.queue(db,group),[])
        self.assertEqual(p.queue(db,group,retry_errors=True),[])

if __name__=="__main__": unittest.main()

import hashlib,json,pathlib,sqlite3,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_voting as n
import npx_partitioned_candidate as p
import npx_governance_read_model as read
from test_npx_governance_opposition import raw

class ReadModelTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        self.source=self.root/"source";self.source.mkdir()
        self.dest=self.root/"read";self.dest.mkdir()
        for cik,direction,alignment in [(1,"AGAINST","FOR"),(2,"FOR","AGAINST"),(3,"FOR","FOR")]:
            a=f"000000000{cik}-26-000001"
            data=raw((direction,"100",alignment))
            record=dict(cik=str(cik).zfill(10),name=f"Filer {cik}",form="N-PX",filing_date="2026-08-20",source=f"https://www.sec.gov/Archives/{a}",status="archived",sha256=hashlib.sha256(data).hexdigest(),raw_file="unused")
            entries={a:record}
            if cik==3: entries["0000000003-26-000002"]=dict(record,form="N-PX/A",status="discovered",sha256=None)
            path=self.source/f"npx-p{cik:02d}.sqlite"
            db=n.open_db(path);n.inventory(db,entries.items());n.ingest(db,a,data)
            _,_,manifest=p.checkpoint(db,path,entries,cik,"source","archive","b"*64,{},{"new_filings":1})
            read.build(path,manifest,self.dest/f"npx-read-p{cik:02d}.sqlite")
        self.models=read.validate_models(self.dest)
    def test_federated_pagination_opposition_and_partial_coverage(self):
        q=read.query(self.models,"security","2026-06-30",security="cusip:67066G104",limit=1)
        self.assertEqual(q["total_observed_rows"],2)
        self.assertEqual(q["next_offset"],1)
        self.assertFalse(q["processing_coverage_complete"])
        self.assertEqual(q["partitions_available"],3)
        self.assertEqual(q["coverage"]["annual_gate_excluded_proposals"],1)
        self.assertEqual(q["rows"][0]["against_proposal_rate"],1.)
        self.assertEqual(q["rows"][0]["against_management_rate"],0.)
        q2=read.query(self.models,"security","2026-06-30",security="cusip:67066G104",limit=1,offset=1)
        self.assertEqual(q2["rows"][0]["against_management_rate"],1.)
        self.assertIsNone(q2["next_offset"])
    def test_proposal_source_and_unknown_participation(self):
        q=read.query(self.models,"proposals","2026-06-30",security="cusip:67066G104",topic="COMPENSATION")
        self.assertEqual(q["total_observed_rows"],2)
        self.assertTrue(q["rows"][0]["source_url"].startswith("https://www.sec.gov/"))
        self.assertEqual(len(q["rows"][0]["source_raw_sha256"]),64)
        self.assertIsNone(q["rows"][0]["participation_rate"])
        self.assertIsNone(q["rows"][0]["eligible_not_voted"])
    def test_investor_routing_and_hold(self):
        q=read.query(self.models,"investor","2026-06-30",investor="cik:0000000001")
        self.assertEqual(q["partitions_required"],1);self.assertEqual(q["partitions_available"],1)
        self.assertEqual(q["total_observed_rows"],1)
        held=read.query(self.models,"investor","2026-06-30",investor="cik:0000000003")
        self.assertEqual(held["total_observed_rows"],0)
        self.assertFalse(held["processing_coverage_complete"])
        unknown=read.query(self.models,"investor","2026-06-30",investor="cik:0000000004")
        self.assertEqual(unknown["partitions_available"],0)
        self.assertFalse(unknown["processing_coverage_complete"])
    def test_filing_ledger_preserves_unknown_reporting_period_and_amendment_hold(self):
        j=read.query(self.models,"filings","2026-06-30",investor="cik:0000000003")
        self.assertEqual(j["total_observed_rows"],2)
        rows={r["form"]:r for r in j["rows"]}
        self.assertEqual(rows["N-PX"]["disposition"],"amendment_review")
        self.assertEqual(rows["N-PX"]["as_filed_proposals"],1)
        self.assertEqual(rows["N-PX"]["annual_proposals"],0)
        self.assertEqual(rows["N-PX/A"]["disposition"],"unarchived")
        self.assertIsNone(rows["N-PX/A"]["report_period"])
        self.assertIsNone(rows["N-PX/A"]["as_filed_proposals"])
        with self.assertRaises(ValueError):read.query(self.models,"filings","2026-06-30",security="cusip:67066G104")
    def test_as_filed_directory_includes_held_investor_and_literal_prefix(self):
        j=read.search_directory(self.models,"investor","Filer")
        self.assertEqual([r["id"] for r in j["rows"]],["cik:0000000001","cik:0000000002","cik:0000000003"])
        self.assertEqual(j["partitions_available"],3)
        self.assertEqual(read.search_directory(self.models,"investor","Filer%")["rows"],[])
        self.assertEqual(read.search_directory(self.models,"topic","COM")["rows"][0]["id"],"COMPENSATION")
        old={k:(f,dict(m,schema_version=1)) for k,(f,m) in self.models.items()}
        with self.assertRaisesRegex(ValueError,"older"):read.search_directory(old,"investor","Filer")
        with self.assertRaisesRegex(ValueError,"older"):read.query(old,"filings","2026-06-30",investor="cik:0000000001")
    def test_topics_classifications_and_activism(self):
        q=read.query(self.models,"topic","2026-06-30",topic="COMPENSATION")
        self.assertEqual(q["total_observed_rows"],2)
        q=read.query(self.models,"classifications","2026-06-30",investor="cik:0000000001")
        self.assertIn("AGAINST",[r["classification"] for r in q["rows"]]);self.assertIn("LOANED_NOT_RECALLED",[r["classification"] for r in q["rows"]])
        q=read.query(self.models,"activism","2026-06-30",security="cusip:67066G104")
        self.assertEqual([r["signal_status"] for r in q["rows"]],["no_dissent_in_covered_votes","historical_dissent_observed"])
        self.assertTrue(all(r["activism_risk_status"]=="not_scored" for r in q["rows"]))
    def test_hash_and_period_gate(self):
        with self.assertRaises(ValueError): read.query(self.models,"security","2026-06-30")
        with self.assertRaises(ValueError): read.query(self.models,"proposals","2026-99-30",security="cusip:67066G104")
        bad=self.dest/"npx-read-p01.sqlite"
        with bad.open("ab") as f:f.write(b"bad")
        with self.assertRaisesRegex(ValueError,"digest mismatch"): read.validate_models(self.dest)
    def test_snapshot_mismatch(self):
        path=self.dest/"npx-read-p02.json"
        j=json.loads(path.read_text());j["archive_commit"]="other";path.write_text(json.dumps(j))
        with self.assertRaisesRegex(ValueError,"mixed"): read.validate_models(self.dest)
    def test_source_digest_and_output_guard(self):
        path=self.source/"npx-p01.sqlite"
        with path.open("ab") as f:f.write(b"bad")
        with self.assertRaisesRegex(ValueError,"SHA-256"): read.build(path,self.source/"npx-p01.json",self.dest/"new.sqlite")
if __name__=="__main__":unittest.main()

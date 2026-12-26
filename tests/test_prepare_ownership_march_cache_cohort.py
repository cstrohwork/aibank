"""Offline regression fixtures only; no upstream calls or write to any database."""
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from prepare_ownership_march_cache_cohort import prepare, digest, git_sha, valid_cusip, valid_isin, valid_lei

A="0001410368-26-000001"
B="0001410368-26-000002"

class PrepareTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.inputs=self.root/"input"
        self.inputs.mkdir()
        self.pins=self.root/"pins.json"
        self.prior=self.root/"prior.json"
        self.output=self.root/"stage"
        self.records=[]
        self.prior.write_text(json.dumps({"test_receipt":{"zip_sha256":"a"*64,"member_sha256":"b"*64,"accessions":[]}}))
    def tearDown(self):
        self.tmp.cleanup()
    def doc(self,a=A):
        return {"accession":a,"form":"NPORT-P","report_date":"2026-03-31","filing_date":"2026-05-27",
            "registrant_cik":"0000813900","series_id":"S000000123","fund_id":"S000000123",
            "identity_basis":"sec_series_id","fund_name":"Fixture","registrant_name":"Fixture registrant",
            "source":f"https://www.sec.gov/Archives/edgar/data/813900/{a}.txt",
            "position_coverage":"parsed_supported_positions","reported_position_count":1,
            "holdings":[{"cusip":"037833100","isin":"US0378331005","issuer":"Apple Inc","asset_category":"EC",
                "balance":"10.000","balance_units":"NS","currency_code":"USD","reported_value_usd":-0.25,
                "reported_percentage":"0.0"}]}
    def add(self,doc):
        accession=doc["accession"]
        b=gzip.compress(json.dumps(doc).encode(),mtime=0)
        (self.inputs/(accession+".json.gz")).write_bytes(b)
        self.records.append({"path":f"CapitalSignal/data/history/normalized/funds/{accession}.json.gz","sha":git_sha(b)})
    def run_stage(self,**kw):
        self.pins.write_text(json.dumps({"source_revision":"c"*40,"paths":self.records}))
        args={"expected_pins_sha256":digest(self.pins.read_bytes()),"expected_prior_sha256":digest(self.prior.read_bytes())}
        args.update(kw)
        return prepare(self.pins,self.prior,self.inputs,self.output,**args)
    def rows(self):
        return [json.loads(line) for line in gzip.decompress((self.output/"fund_holdings_cache_rows.jsonl.gz").read_bytes()).splitlines()]
    def test_real_contract_checks_and_no_inferred_dates(self):
        self.assertTrue(valid_cusip("037833100") and valid_isin("US0378331005") and valid_lei("254900W7OB91O6L72G95"))
        self.assertFalse(valid_cusip("000000000") or valid_isin("US0378331004"))
        self.add(self.doc()); r=self.run_stage(); row=self.rows()[0]
        self.assertEqual((r["fund_rows"],r["normalized_candidate_rows"],r["canonical_eligible_rows"]),(1,1,0))
        self.assertEqual(row["value_usd"],"-0.25")
        self.assertEqual(row["quantity"],"10.000")
        self.assertEqual(row["reported_percentage"],"0.0")
        for f in ("accepted_at","verified_portfolio_date","official_public_filing_date","first_public_disclosure_date",
                  "latest_position_specific_update_date","effective_date","trade_date","position_change_classification","canonical_issuer_id"):
            self.assertIsNone(row[f])
        self.assertEqual(row["revision_reported"],"original")
        self.assertFalse(row["canonical_eligible"])
    def test_distinct_repeated_lines_are_held_not_dropped(self):
        d=self.doc(); d["holdings"].append(dict(d["holdings"][0],balance="4")); d["reported_position_count"]=2
        self.add(d); r=self.run_stage()
        self.assertEqual((r["fund_rows"],r["normalized_candidate_rows"],r["normalized_rejected_rows"]),(2,0,2))
        self.assertEqual([x["source_row"] for x in self.rows()],[1,2])
        self.assertNotEqual(*[x["quantity"] for x in self.rows()])
        self.assertEqual(r["nonexclusive_rejection_reasons"]["multiple_source_lines_same_fund_cusip"],2)
    def test_competing_originals_distinct_accessions_held(self):
        self.add(self.doc(A)); self.add(self.doc(B))
        r=self.run_stage()
        self.assertEqual(r["competing_original_accessions"],[A,B]);self.assertEqual(r["normalized_candidate_rows"],0)
        self.assertEqual(len(self.rows()),2)
    def test_prior_accession_holds_not_disappears(self):
        d=json.loads(self.prior.read_text());d["test_receipt"]["accessions"]=[A];self.prior.write_text(json.dumps(d))
        self.add(self.doc());r=self.run_stage();self.assertEqual(r["prior_accession_overlap"],[A])
        self.assertEqual(r["normalized_rejected_rows"],1);self.assertEqual(len(self.rows()),1)
    def test_identity_and_numeric_rejections(self):
        d=self.doc(); d["fund_id"]="S000000001";d["holdings"][0]["cusip"]="000000000";d["holdings"][0]["reported_value_usd"]="1e30"
        self.add(d);r=self.run_stage();self.assertEqual(r["normalized_rejected_rows"],1)
        self.assertEqual(set(self.rows()[0]["row_holds"]),{"invalid_or_missing_cusip","unverified_fund_identity","unsupported_numeric_representation"})
    def test_hash_pin_and_tamper(self):
        self.add(self.doc())
        with self.assertRaisesRegex(ValueError,"cohort pin mismatch"):self.run_stage(expected_pins_sha256="e"*64)
        with self.assertRaisesRegex(ValueError,"prior accession pin mismatch"):self.run_stage(expected_prior_sha256="e"*64)
        (self.inputs/(A+".json.gz")).write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError,"cache blob pin mismatch"):self.run_stage()
        self.assertFalse(self.output.exists())
    def test_bounds_and_count_mismatch(self):
        self.add(self.doc());self.add(self.doc(B))
        with self.assertRaisesRegex(ValueError,"filing bound"):self.run_stage(max_filings=1)
        with self.assertRaisesRegex(ValueError,"row bound"):self.run_stage(max_rows=1)
        self.records.clear();d=self.doc();d["reported_position_count"]=2;self.add(d)
        with self.assertRaisesRegex(ValueError,"row count"):self.run_stage()
        self.assertFalse(self.output.exists())
    def test_idempotent_and_conflicting_output(self):
        self.add(self.doc());r=self.run_stage();self.assertEqual(r,self.run_stage())
        path=self.output/"receipt.json";path.write_bytes(b"tamper")
        with self.assertRaisesRegex(ValueError,"existing private handoff differs"):self.run_stage()
        self.assertEqual(path.read_bytes(),b"tamper")
    def test_same_valid_reported_isin_on_different_cusip(self):
        d=self.doc();d["holdings"][0]["cusip"]="67066G104";self.add(d);r=self.run_stage()
        self.assertEqual(r["nonexclusive_rejection_reasons"]["reported_isin_cusip_disagreement"],1)
    def test_date_and_source_mismatch(self):
        d=self.doc();d["source"]="https://www.sec.gov/Archives/edgar/data/1234/"+A+".txt";self.add(d)
        with self.assertRaisesRegex(ValueError,"source URL disagreement"):self.run_stage()
        self.records.clear();d=self.doc();d["report_date"]="2026-03-30";self.add(d)
        with self.assertRaisesRegex(ValueError,"invalid portfolio"):self.run_stage()

if __name__=="__main__":
    unittest.main()

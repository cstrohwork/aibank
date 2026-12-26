import hashlib
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from prepare_ownership_retained_fund_shard import (
    accession_digest, cohort, duplicate_originals, partition, verify_tree, scope_variant,
)

class TestRetainedFundShard(unittest.TestCase):
    def test_partition_count_and_row_bounds(self):
        keys=["a","b","c","d","e"]
        self.assertEqual(partition(keys,dict(zip(keys,[0,2,2,1,5])),max_rows=5,max_files=2),
                         [["a","b"],["c","d"],["e"]])
        self.assertEqual(partition(["a","b"],{"a":5,"b":1},max_rows=5),[["a"],["b"]])
        with self.assertRaisesRegex(ValueError,"single_filing_row_bound"):
            partition(["a"],{"a":6},max_rows=5)
    def test_exact_source_selection(self):
        a="0000000001-26-000001";b="0000000002-26-000002"
        r={"accession":a,"form":"NPORT-P","status":"archived","release_asset_sha256":"p",
           "normalized_files":[f"history/normalized/funds/{a}.json.gz"]}
        mixed={a:r,b:dict(r,accession=b,form="13F-HR")}
        self.assertEqual(cohort(mixed,{a:{"status":"deferred"}},"p"),{a:r})
        self.assertEqual(cohort(mixed,{},"p"),{a:r})
        with self.assertRaisesRegex(ValueError,"prior_archived_overlap"):
            cohort(mixed,{a:{"status":"archived"}},"p")
        with self.assertRaisesRegex(ValueError,"source_normalized_pointer"):
            cohort({a:dict(r,normalized_files=[])},{},"p")
        with self.assertRaisesRegex(ValueError,"source_accession_key"):
            cohort({b:r},{},"p")
    def test_tree_digest_and_mutation(self):
        e={"path":"file.json.gz","mode":"100644","type":"blob","sha":"1"*40}
        b=b"100644 file.json.gz\x00"+bytes.fromhex(e["sha"])
        pin=hashlib.sha1(f"tree {len(b)}\0".encode()+b).hexdigest()
        doc={"sha":pin,"truncated":False,"tree":[e]}
        self.assertEqual(verify_tree(doc,pin),{e["path"]:e})
        with self.assertRaisesRegex(ValueError,"tree_content_pin"):
            verify_tree(dict(doc,tree=[dict(e,sha="2"*40)]),pin)
        with self.assertRaisesRegex(ValueError,"tree_pin_or_truncated"):
            verify_tree(dict(doc,truncated=True),pin)
        with self.assertRaisesRegex(ValueError,"tree_duplicate_path"):
            verify_tree(dict(doc,tree=[e,e]),pin)
    def test_competing_originals_scope(self):
        r={"disposition":"source_witness_only","reporter_id":"series:S000000001","portfolio_date":"2026-03-31"}
        res=duplicate_originals({"a":r,"b":r,"c":dict(r,portfolio_date="2026-06-30"),
                                 "d":dict(r,reporter_id="series:S000000002"),"e":{"disposition":"held"}})
        self.assertEqual(len(res),1)
        self.assertEqual(res[0]["accessions"],["a","b"])
        self.assertEqual(res[0]["disposition"],"hold_competing_originals_no_selection")
    def test_same_lei_punctuation_variant_is_narrow(self):
        lei="549300DLEPB2S2JE2L46"
        self.assertTrue(scope_variant("Keyco Fund Inc","KEYCO FUND, INC.",lei,lei,"","Keyco Fund, Inc."))
        self.assertFalse(scope_variant("Keyco Fund Inc","Other fund",lei,lei,"","Keyco Fund Inc"))
        self.assertFalse(scope_variant("Keyco Fund Inc","Keyco Fund Inc",lei,lei,"S000000001","Keyco Fund Inc"))
        self.assertFalse(scope_variant("Keyco Fund Inc","Keyco Fund Inc",lei,"0"*20,"","Keyco Fund Inc"))
    def test_accession_digest_sorted_and_delimited(self):
        self.assertEqual(accession_digest(["b","a"]),hashlib.sha256(b"a\nb\n").hexdigest())
        self.assertNotEqual(accession_digest(["ab","c"]),accession_digest(["a","bc"]))

if __name__=="__main__":unittest.main()

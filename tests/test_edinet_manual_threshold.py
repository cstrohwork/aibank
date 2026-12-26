import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from stage_edinet_manual_threshold import StageError, check, stage_facts

FIXTURE=Path(__file__).resolve().parents[1]/"CapitalSignal/data/international/staging/edinet-manual-facts-2026-12-23.json"

def rows(b,n): return [json.loads(x) for x in (b/n).read_text().splitlines()]

class EdinetManualTests(unittest.TestCase):
    def setUp(self):
        self.facts=json.loads(FIXTURE.read_text())
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def test_three_report_vintages_and_instrument_semantics(self):
        bundles=stage_facts(self.facts,self.root)
        p={r["source_record_id"]:r for b in bundles for r in rows(b,"positions.jsonl")}
        self.assertEqual(set(p),{"S100WWO6","S100ZNRA","S100ZOBS"})
        self.assertEqual(p["S100WWO6"]["reported_threshold_share_equivalent_count"],"412265")
        self.assertEqual(p["S100ZNRA"]["reported_threshold_share_equivalent_count"],"1246841")
        self.assertEqual(p["S100ZNRA"]["reported_warrant_equivalents"],"623400")
        self.assertEqual(p["S100ZNRA"]["reported_convertible_equivalents"],"623441")
        self.assertEqual(p["S100ZNRA"]["reported_acquisition_funds"],"500879000")
        self.assertEqual(p["S100ZOBS"]["reported_threshold_share_equivalent_count"],"0")
        self.assertEqual(p["S100ZNRA"]["original_public_filing_date"],"2025-10-30")
        self.assertEqual(p["S100ZNRA"]["latest_position_specific_disclosure_date"],"2026-12-21")
        self.assertEqual(p["S100ZNRA"]["reported_threshold_position_date"],"2026-12-14")
        self.assertIsNone(p["S100ZOBS"]["original_public_filing_date"])
        self.assertNotEqual(p["S100ZNRA"]["holder_observation_id"],p["S100ZOBS"]["holder_observation_id"])
        for r in p.values():
            for k in ("shares","voting_rights","market_value","portfolio_as_of_date","trade_date",
                      "latest_position_specific_amendment_date","ultimate_parent_id","reported_isin"):
                self.assertIsNone(r[k])
            self.assertTrue(r["aggregation_eligibility"].startswith("withheld"))
        self.assertEqual(sum(len(rows(b,"quarantine.jsonl")) for b in bundles),4)

    def test_repeat_and_fresh_replay(self):
        def payloads(root): return {str(p.relative_to(root)):p.read_bytes() for p in root.rglob("*") if p.is_file()}
        a=self.root/"a"; b=self.root/"b"
        stage_facts(self.facts,a)
        before=payloads(a)
        stage_facts(self.facts,a)
        stage_facts(list(reversed(self.facts)),b)
        self.assertEqual(before,payloads(a))
        self.assertEqual(before,payloads(b))
        self.assertEqual(len(before),21)
        for path in before:
            self.assertFalse(path.endswith(".pdf"))
        corrupted=next(a.rglob("positions.jsonl"))
        corrupted.write_text("{}\n")
        with self.assertRaises(StageError): stage_facts(self.facts,a)

    def test_later_initial_preserves_prior_vintage(self):
        change=self.facts[1]
        a=stage_facts([change],self.root)[0]
        before=rows(a,"positions.jsonl")[0]
        self.assertIsNone(before["original_public_filing_date"])
        b=next(b for b in stage_facts(self.facts,self.root)
               if rows(b,"positions.jsonl")[0]["source_record_id"]==change["document_id"])
        after=rows(b,"positions.jsonl")[0]
        self.assertNotEqual(a,b)
        self.assertEqual(before["position_id"],after["position_id"])
        self.assertEqual(after["original_public_filing_date"],"2025-10-30")
        self.assertEqual(before,rows(a,"positions.jsonl")[0])

    def test_invalid_numbers_dates_or_mixed_holder_fail_closed(self):
        for key,value in [("reported_total",999),("reported_pct","5.00"),("joint_holder_count",2),
                          ("filing_date","2025-01-01"),("explicit_zero_stock",True),
                          ("partnership_name",None),("warrant_equivalents",None),("source_url","https://example.com")]:
            f=copy.deepcopy(self.facts[1]);f[key]=value
            with self.subTest(key=key),self.assertRaises(StageError): check(f)

    def test_unexpected_field_and_duplicate_batch_fail_closed(self):
        f=copy.deepcopy(self.facts[0]);f["contact_name"]="unwanted"
        with self.assertRaises(StageError): check(f)
        with self.assertRaises(StageError): stage_facts([self.facts[0]]*2,self.root)

if __name__=="__main__": unittest.main()

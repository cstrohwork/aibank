import collections,json,os,tempfile,unittest
from pathlib import Path
import prepare_us_fundamental_statement_russell_only_489_548 as m

class RussellOnlyStatementTests(unittest.TestCase):
    def test_scope_nonoverlap_and_tree_reconstruction(self):
        base=Path(__file__).resolve().parents[1]/"in"
        if not (base/"scope36.json").exists():self.skipTest("exact retained input not supplied")
        scope=m.scope_input(base/"scope36.json")
        prior,_,pool=m.verified_scope(base,scope)
        self.assertEqual((len(prior),len(pool),len(scope["selection"])),(1891,958,240))
        self.assertFalse(prior.intersection(x["cik"] for x in scope["selection"]))
        self.assertTrue(all("Russell3000_proxy" in x["memberships"] and "S&P1500_proxy" not in x["memberships"] for x in pool))
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"scope.json";scope["selection"].reverse();f.write_text(json.dumps(scope))
            with self.assertRaisesRegex(ValueError,"scope_pin"):m.scope_input(f)
    def test_prior_receipt_immutable(self):
        base=Path(__file__).resolve().parents[1]/"in"
        if not (base/"scope36.json").exists():self.skipTest("exact retained input not supplied")
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d);(dest/m.LAST_RECEIPT).write_bytes((base/m.LAST_RECEIPT).read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"last_receipt_pin"):m.verified_scope(dest,m.scope_input(base/"scope36.json"))
    def test_restrict_scope(self):
        for n in (0,1,239,241):
            with self.assertRaisesRegex(ValueError,"scope_bound"):m.partitions(list(range(n)))
        self.assertEqual(sum(m.partitions(list(range(240))),[]),list(range(240)))
    def test_explicit_proxy_and_mapping_filters(self):
        a={"cik":"0001","ticker":"A","name":"A INC","currency":"USD","weight_pct":1,"universe_memberships":["Russell3000_proxy"],"mapping_status":"unique_sec_ticker_match_current"}
        l={"securities":[dict(cik="0001",ticker="A",mapping_status="unique_sec_exchange_ticker_match_current")]}
        for mod in ({"currency":"CAD"},{"universe_memberships":["Russell3000_proxy","S&P1500_proxy"]},{"mapping_status":"ambiguous"},{"name":"A PLC"}):
            self.assertEqual(m.scope_pool({"securities":[dict(a,**mod)]},l,{"0001":{}},{},set()),[])
        self.assertEqual(len(m.scope_pool({"securities":[a,a]},l,{"0001":{}},{},set())),1)
        self.assertEqual(m.scope_pool({"securities":[a]},l,{"0001":{}},{},{"0001"}),[])
    def test_actual_output_and_exact_counts(self):
        out=Path(os.environ.get("CS_RUSSELL_489_548_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        receipt=out/"2026-12-28-us-current-statement-russell-only-489-548-receipt.json"
        if not receipt.exists():self.skipTest("actual supplied output unavailable")
        j=json.loads(receipt.read_bytes())
        self.assertEqual(j["counts"],{"candidate":8747,"review_hold":1448,"source_hold":7325})
        self.assertEqual(len(j["cohorts"]),60)
        self.assertEqual(collections.Counter(x["status"] for x in j["source_screen"]),{"domestic_form_candidate":219,"held_foreign_or_mixed_filing_forms":12,"held_listed_legal_name_domicile_review":6,"held_missing_domestic_annual_or_interim_form":3})
        seen=set();counts=collections.Counter();inputs=0
        for item in j["cohorts"]:
            path=out/item["path"];pin=m.w.pin(path)
            self.assertEqual(pin["sha256"],item["sha256"]);self.assertEqual(pin["git_blob"],item["git_blob"])
            c=json.loads(path.read_bytes())
            self.assertEqual(set(c["issuers"]),set(item["ciks"]));self.assertFalse(seen.intersection(c["issuers"]))
            seen.update(c["issuers"])
            for cik,issuer in c["issuers"].items():
                self.assertEqual(len(issuer["periods"]),2)
                for pv in issuer["periods"].values():
                    rows={r["metric"]:r for t in pv["view"]["statements"].values() for r in t}
                    self.assertEqual(len(rows),40);self.assertEqual(len(pv["dispositions"]),40)
                    for d in pv["dispositions"]:
                        obs=rows[d["metric"]]["observation"];counts[d["disposition"]]+=1
                        self.assertEqual(obs is not None,d["disposition"]=="candidate")
                        if obs is None:self.assertTrue(d["reason"]);continue
                        self.assertTrue(obs["inputs"]);inputs+=len(obs["inputs"])
                        for v in obs["inputs"]:
                            self.assertEqual(v["cik"],cik);self.assertTrue(v["accession"] and v["filed"] and v["unit"])
                            self.assertLessEqual(v["filed"],m.ASOF)
        self.assertEqual(len(seen),219);self.assertEqual(counts,j["counts"]);self.assertEqual(inputs,8747)
        self.assertEqual(seen,{x["cik"] for x in j["source_screen"] if x["status"]=="domestic_form_candidate"})
        self.assertTrue(all(x["canonical_admitted"]==0 for x in j["source_screen"]))
        self.assertEqual(j["canonical_admitted"],0);self.assertIsNone(j["denominator"]["approved_us_eligible_denominator"])

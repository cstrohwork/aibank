import collections, json, os, unittest
from pathlib import Path
import prepare_us_fundamental_ttm_bridge_200_289 as m

class ExpandedTTMTests(unittest.TestCase):
    def test_source_scope_and_overlap_reject(self):
        root=Path(os.environ.get("CS227_TTM_WORKSPACE","."))
        paths=[root/f"fund{i}/out"/name for i,name in [
            (23,"2026-12-28-us-current-statement-outside-prior-200-239-receipt.json"),
            (24,"2026-12-28-us-current-statement-outside-prior-240-289-receipt.json"),
            (29,m.PREV[0][0]),(30,m.PREV[1][0]),(27,m.YOY[0][0]),(28,m.YOY[1][0])]]
        if not all(p.exists() for p in paths):self.skipTest("exact source receipts not supplied")
        r=[json.loads(p.read_bytes()) for p in paths]
        new,old,remain=m.select(r[:2],r[2:4],r[4:])
        self.assertEqual((len(new),len(old),len(remain)),(356,308,337))
        self.assertEqual(m.roster_sha(new|old),m.COMBINED_SHA)
        r[2]["cohorts"][0]["ciks"][0]=next(iter(new))
        with self.assertRaises(ValueError):m.select(r[:2],r[2:4],r[4:])
    def test_actual_all_rows_and_lineage(self):
        d=Path(os.environ.get("CS227_TTM_EXPANDED_DIR",str(Path(__file__).resolve().parents[1]/"validation")))
        p=d/"2026-12-28-us-ttm-bridge-200-289-receipt.json"
        if not p.exists():self.skipTest("actual artifact not supplied")
        j=json.loads(p.read_bytes());ids=set();seen=set();statuses=collections.Counter();changed=0;ev=0
        self.assertEqual(len(j["cohorts"]),90)
        for pin in j["cohorts"]:
            path=d/pin["path"]
            self.assertEqual(m.core.pin(path),{k:pin[k] for k in ("bytes","sha256","git_blob")})
            x=json.loads(path.read_bytes());self.assertEqual(x["source_revision"],pin["source_revision"]); self.assertIn(x["source_revision"],{q[3] for q in m.SOURCE});ev+=len(x["evidence"]);self.assertEqual(len(x["rows"]),9*len(pin["ciks"]))
            self.assertFalse(ids.intersection(pin["ciks"]));ids.update(pin["ciks"])
            for r in x["rows"]:
                key=(r["cik"],r["metric"]);self.assertNotIn(key,seen);seen.add(key)
                self.assertIn(r["cik"],pin["ciks"]); self.assertEqual(r["formula_version"],m.bridge.VERSION)
                statuses[r["status"]]+=1
                self.assertEqual(r["as_of"],m.bridge.ASOF)
                self.assertEqual(r["currency"],"USD")
                o=[x["evidence"][i]["payload"] for i in r["input_ids"]]
                if r["status"]!="available":
                    self.assertIsNone(r["value"])
                    if r["status"]=="prior_comparative_value_changed":
                        self.assertNotEqual(o[2]["value"],o[3]["value"]);changed+=1
                        self.assertEqual(o[2]["inputs"][0]["accession"],o[1]["inputs"][0]["accession"])
                    continue
                self.assertNotEqual(r["metric"],"eps_diluted")
                self.assertEqual(r["unit"],"USD")
                def part(z):
                    self.assertEqual(len(z),4)
                    a,c,p,o=z
                    self.assertEqual(p["value"],o["value"])
                    self.assertEqual(c["inputs"][0]["accession"],p["inputs"][0]["accession"])
                    self.assertEqual(len({q["inputs"][0]["tag"] for q in z}),1)
                    self.assertTrue(all(q["unit"]=="USD" for q in z))
                    self.assertEqual((p["start_date"],p["end_date"]),(o["start_date"],o["end_date"]))
                    self.assertEqual(a["start_date"],p["start_date"])
                    self.assertEqual(c["end_date"],r["end_date"])
                    self.assertEqual((m.core.day(p["end_date"])+m.bridge.DAY).isoformat(),r["start_date"])
                    return a["value"]+c["value"]-p["value"]
                value=part(o[:4])
                if r["metric"]=="free_cash_flow":value-=part(o[4:8])
                self.assertEqual(r["value"],value)
        self.assertEqual(len(ids),356)
        self.assertEqual(m.roster_sha(ids),m.ROSTER_SHA)
        self.assertEqual(len(seen),3204);self.assertEqual(statuses,j["status_counts"])
        self.assertEqual((statuses["available"],sum(statuses.values())-statuses["available"],changed,ev),(1616,1588,57,6407))
        self.assertEqual(j["canonical_admitted"],0)
        self.assertEqual(j["remaining_narrow_yoy_issuers"],337)
        self.assertEqual(j["combined_bounded_ttm_issuers"],664)
        self.assertEqual(j["combined_bounded_ttm_status_counts"]["available"],2941)

import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_currentgate_scope89 as g


class CurrentGate(unittest.TestCase):
    def test_source_policy(self):
        ref = ["accession","2026-01-02","10-K","us-gaap"]
        self.assertIsNone(g.cause("reported",[ref]))
        self.assertEqual(g.cause("scope_aligned_cumulative_difference",[ref]),"scope_or_table_bridge")
        self.assertEqual(g.cause("reported",[ref,ref[:2]+["DEF 14A","us-gaap"]]),"unsupported_form")
        self.assertEqual(g.cause("reported",[ref[:3]+["filed_table"]]),"scope_or_table_bridge")

    def test_prevent_shared_operand(self):
        batch = g.pilot.pinned("metric-source-refresh-01")
        row = next(r for r in batch["rows"] if r["value"] is not None and len(r["input_ids"])==2)
        entry = dict(key=g.pilot.key(row),sha256=g.sha(g.encode(row)),decision="pilot_sql_match_for_review",
                     review_status="pilot_sql_match_for_review",review_value=row["value"],additional_hold_ids=[])
        with self.assertRaisesRegex(ValueError,"unsafe numeric"):
            g.partition(batch,dict(ledger=[entry]),{row["input_ids"][1]})
        entry["additional_hold_ids"] = row["input_ids"][:1]
        with self.assertRaisesRegex(ValueError,"unsafe numeric"):
            g.partition(batch,dict(ledger=[entry]),set())

    def test_key_cannot_resurrect(self):
        batch = g.pilot.pinned("metric-source-refresh-01")
        row = next(r for r in batch["rows"] if r["value"] is None)
        entry = dict(key=g.pilot.key(row),sha256=g.sha(g.encode(row)),decision="preserve_null",
                     review_status="preserve_null",review_value=0,additional_hold_ids=[])
        with self.assertRaisesRegex(ValueError,"unsafe numeric"):
            g.partition(batch,dict(ledger=[entry]),set())

    @unittest.skipUnless(all(os.getenv(k) for k in ("SCOPE83_SELECTOR","SCOPE87_MANIFEST",
                         "SCOPE88_PROJECTION","SCOPE89_CACHE")),"private pilot and current cache")
    def test_full_pack(self):
        args = [Path(os.environ[k]) for k in ("SCOPE83_SELECTOR","SCOPE87_MANIFEST",
                "SCOPE88_PROJECTION","SCOPE89_CACHE")]
        files = g.build(*args)
        receipt = g.pilot.ROOT/"validation/2026-12-30-us-currentgate-scope89.json"
        self.assertEqual(files["receipt.json"],receipt.read_bytes())
        values = json.loads(files["metrics.json"])
        excluded = json.loads(files["exclusions.json"])
        operands = json.loads(files["operands.json"])
        self.assertEqual(len(values),298)
        self.assertEqual(len(excluded),310)
        expected = {g.pilot.key(x) for x in g.pilot.pinned("metric-source-refresh-01")["rows"]}
        self.assertEqual(expected,{g.pilot.key(x) for x in values}|{tuple(x["key"]) for x in excluded})
        self.assertTrue(all(x["value"] is None and x["reason"] for x in excluded))
        self.assertEqual({k for x in values for k in x["input_ids"]},set(operands))
        self.assertFalse({i for x in excluded for i in x["blocked"]+x["extra"]}&set(operands))
        self.assertEqual(sum(bool(x["blocked"]) for x in excluded),51)
        self.assertEqual(sum(x["key"][4]=="point_in_time_valuation" for x in excluded),52)
        control = json.loads(files["native_holds.json"])
        keys = {tuple(x["key"]) for x in control["history"]}
        self.assertEqual(len(keys),30)
        self.assertEqual(len(control["aliases"]),20)
        for key,path,pin in control["aliases"]:
            self.assertIn(tuple(key),keys)
            self.assertIn(path[0],("summary","normalized"))
            self.assertEqual(len(pin),64)
        for x in control["proxy_comparisons"]:
            self.assertTrue(all(r["value"]==x["proxy"][7] and r["form"]=="10-K" for r in x["annual"]))
        self.assertEqual(sum(len(x["annual"]) for x in control["proxy_comparisons"]),24)

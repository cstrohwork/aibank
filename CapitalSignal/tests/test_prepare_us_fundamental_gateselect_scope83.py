import json
import os
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_gateselect_scope83 as g


class SelectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = g.ROOT/"validation/2026-12-30-us-gateselect-scope83.json"
        cls.data = json.loads(cls.receipt.read_bytes())
        batch = g.read(g.ROOT/g.INPUT,g.PIN)[0]
        cls.rows = []
        for issuer, result in zip(batch["issuers"],cls.data["issuers"],strict=True):
            for m,d,r in zip(issuer["metrics"],issuer["decisions"],result["decisions"],strict=True):
                cls.rows.append((m,d,result["numeric_operands"],r))

    def test_exact_classification(self):
        for m,d,points,r in self.rows:
            self.assertEqual(g.classify(m,d,points),r["status"])
            self.assertEqual(m["operand_ids"],r["operand_ids"])
            self.assertEqual(r["output_sha256"],d["output_sha256"])
        self.assertEqual(self.data["counts"],dict(preserve_null=113,quarterly_match=55,
                                                  nine_month_raw_only=48))
        self.assertEqual(self.data["sql_status"],"not_run")

    def test_no_ytd_selection(self):
        points=[p for i in self.data["issuers"] for p in i["numeric_operands"].values()]
        self.assertEqual(sum(bool(p["selection"]) for p in points),50)
        self.assertEqual(sum(p["period_type"]=="ytd" and not p["selection"] for p in points),50)

    def test_missing_cutoff(self):
        m,d,points,_=next(row for row in self.rows if row[-1]["status"]=="quarterly_match")
        changed=deepcopy(points)
        del changed[m["operand_ids"][0]]["selection"][g.CUTOFF]
        self.assertEqual(g.classify(m,d,changed),"quarterly_hold")

    def test_null_leak(self):
        m,d,p,_=next(row for row in self.rows if row[-1]["status"]=="preserve_null")
        with self.assertRaises(ValueError):
            g.classify(dict(m,value="0"),d,p)

    def test_history_fail_closed(self):
        native=Mock()
        point=dict(cik="1",metric="revenue",end_date="2026-09-30",value=100)
        for value,status in [([],"not_selected"),([dict(point,value=101)],"different_source_or_value")]:
            native.history.return_value=value
            self.assertEqual(g.resolve(native,None,point,g.FILED),status)
        def ambiguous(*args):
            args[-1].add(point["end_date"])
            return [point]
        native.history.side_effect=ambiguous
        self.assertEqual(g.resolve(native,None,point,g.FILED),"ambiguous_or_held")

    def test_competitor_drift(self):
        db=Mock()
        db.execute.side_effect=[[("X","url","t","source")],[("cache",)],
                                [dict(value=5,tag="a"),dict(value=9,tag="b")]]
        cache=dict(cik="1",entity_name="X",source_url="url",retrieved_at="t",source_sha256="source")
        with self.assertRaisesRegex(ValueError,"fact drift"):
            g.compare(db,cache,"cache",g.identities([dict(value=5,tag="a")]))

    def test_numeric_guard(self):
        self.assertEqual(g.identities([dict(value=1)]),g.identities([dict(value=1.0)]))
        for v in (2**53+1,True,float("nan")):
            with self.assertRaises(ValueError):
                g.identities([dict(value=v)])

    def test_seal_required(self):
        with self.assertRaisesRegex(ValueError,"incomplete seal"):
            g.build(None,None,trusted="abc")
        with self.assertRaisesRegex(ValueError,"selector or catalog"):
            g.load(self.receipt)

    @unittest.skipUnless(os.getenv("SCOPE83_SELECTOR") and os.getenv("SCOPE83_CACHE"),
                         "requires external pinned #420 and current cache")
    def test_selector_replay(self):
        x=g.build(Path(os.environ["SCOPE83_SELECTOR"]),Path(os.environ["SCOPE83_CACHE"]))
        self.assertEqual(g.encode(x),self.receipt.read_bytes())

from collections import Counter
from copy import deepcopy
import gzip
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_raw_clock_scope98 as c


class Negative(unittest.TestCase):
    def test_missing_effectiveness(self):
        self.assertIsNone(c.submission_date(b"<SEC-HEADER>TEST</SEC-HEADER>",None))

    def test_non_table(self):
        with self.assertRaises(ValueError):
            list(c.rows(b"<a/>"))

    def test_repeated_identity(self):
        x = dict(fields=["037833100","APPLE","COM",9,1,"SH",""],role="SOLE",
                 votes=["1","0","0"],manager="")
        row = ["cusip:037833100","APPLE","cik:0000000001","Firm","1","9"]
        self.assertEqual(c.classify(x,{"manager":"Firm"},{"037833100":2},row),["duplicate_security"])
        self.assertIn("votes",c.classify(dict(x,votes=["0","0","0"]),{"manager":"Firm"},
                                        {"037833100":1},row))


@unittest.skipUnless(os.getenv("ROOT98"),"requires retained inputs")
class Retained(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyarrow as pa
        import pyarrow.compute as pc
        import pyarrow.parquet as pq
        root = Path(os.environ["ROOT98"])
        cls.folder = Path(os.environ["OUT98"])
        cls.targets = c.packet(cls.folder)
        keys = {x[k] for x,_,_ in cls.targets.values() for k in ("reporter_id","security_id")}
        data = c.pinned(root/"scope91/out/successor-ordered.jsonl.gz",c.ORDER)
        cls.orders = {x["identity"]:x for x in map(json.loads,gzip.decompress(data).splitlines())
                      if x["identity"] in keys}
        cls.obs = {k:(True,[[],[],[]]) for k in keys}
        groups = json.loads(gzip.decompress(c.pinned(root/"scope87/out/filings.json.gz",c.base.TRANSPORT)))
        f = pq.ParquetFile(root/"scope96/ownership-firm.parquet")
        selected = pa.array(sorted(keys))
        for b in f.iter_batches(32768,use_threads=False):
            mask = pc.or_(pc.is_in(b.column(1),selected),pc.is_in(b.column(3),selected))
            for row in zip(*(x.to_pylist() for x in b.filter(mask).columns[1:]),strict=True):
                for k in (row[0],row[2]):
                    if k in keys:
                        cls.obs[k][1][groups[row[6]]["part"]].append(row+(None,)*5)
        for k,(_,parts) in cls.obs.items():
            for part in parts:
                part.sort(key=lambda r:(r[0 if k.startswith("cik:") else 2],r[6],r[7]))

    def test_market_axes(self):
        self.assertEqual(c.verify_routes(self.targets,self.orders,self.obs),133)
        self.assertEqual(sum(len(p) for _,parts in self.obs.values() for p in parts),7660)

    def test_permission_or_missing(self):
        k = next(iter(self.obs))
        for value in (False,1,None):
            with self.assertRaises(ValueError):
                c.verify_routes(self.targets,self.orders,{**self.obs,k:(value,self.obs[k][1])})
        with self.assertRaises(ValueError):
            c.verify_routes(self.targets,self.orders,{k:self.obs[k]})

    def test_existing_clock(self):
        obs = deepcopy(self.obs)
        x,_,part = next(iter(self.targets.values()))
        group = obs[x["security_id"]][1][part]
        i = next(i for i,r in enumerate(group) if r[6]==x["accession"] and r[7]==x["source_row"])
        group[i] = group[i][:12]+(x["filing_date"],None,None,None)
        with self.assertRaisesRegex(ValueError,"existing clock"):
            c.verify_routes(self.targets,self.orders,obs)

    def test_displaced_or_omitted(self):
        obs = deepcopy(self.obs)
        x,_,part = next(iter(self.targets.values()))
        group = obs[x["reporter_id"]][1][part]
        group.reverse()
        with self.assertRaisesRegex(ValueError,"ordered seal"):
            c.verify_routes(self.targets,self.orders,obs)
        group.pop()
        with self.assertRaisesRegex(ValueError,"ordered seal"):
            c.verify_routes(self.targets,self.orders,obs)

    def test_full_source_denominator(self):
        reports = json.loads((self.folder/"reports.json").read_bytes())
        self.assertEqual(len(reports),647)
        self.assertEqual(sum(r["table_rows"] for r in reports.values()),348328)
        self.assertEqual(sum(r["submission_effective"] is None for r in reports.values()),2)
        for clock,_,_ in self.targets.values():
            self.assertNotIn(clock["security_id"],{"cusip:137143103","cusip:38747R710"})
            self.assertEqual(clock["filing_date"],clock["position_first_public_filed_on"])
            self.assertIsNone(clock["position_latest_public_update_on"])

from collections import Counter
from hashlib import sha256
from pathlib import Path
import gzip
import json
import os
import unittest

from scripts import prepare_ownership_firm_paired_scope84 as p


class References(unittest.TestCase):
    def test_role_ids(self):
        self.assertEqual(p.manager_ids("04, 10"),(4,10))
        self.assertEqual(p.manager_ids("0"),())
        for raw in ("0,1","1,01","a","2,,4"):
            with self.assertRaises(ValueError):
                p.manager_ids(raw)


@unittest.skipUnless(os.getenv("PAIRED84") and os.getenv("TRANSPORT68"),"private replay")
class Actual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ["PAIRED84"])
        cls.pin = "b753fad89a130d3b9ca75a2ae26bc6d7e69d4c9c7059ac3601e53333d6acc1b3"
        cls.meta = json.loads((cls.folder/"receipt.json").read_bytes())
        cls.reports = json.loads((cls.folder/"reports.json").read_bytes())
        cls.events = list(cls.read("events"))
        cls.routes = dict(cls.read("routes"))
        cls.identity = "cusip:037833100"
        cls.groups = [[],[],[]]
        root = Path(os.environ["TRANSPORT68"])
        meta = json.loads((root/"receipt.json").read_bytes())
        for i,part in enumerate(meta["parts"]):
            for chunk in part["chunks"]:
                with gzip.open(root/chunk["file"]) as stream:
                    cls.groups[i].extend(json.loads(x)[:11] for x in stream if x.startswith(b'["cusip:037833100"'))

    @classmethod
    def read(cls,name):
        with gzip.open(cls.folder/(name+".jsonl.gz")) as rows:
            yield from map(json.loads,rows)

    def test_seals(self):
        self.assertEqual(sha256((self.folder/"receipt.json").read_bytes()).hexdigest(),self.pin)
        for name,pin in self.meta["files"].items():
            self.assertEqual(sha256((self.folder/name).read_bytes()).hexdigest(),pin)
        self.assertEqual(sum(1 for _ in self.read("lines")),50580)

    def test_boundaries(self):
        r = self.reports
        self.assertEqual(len(r),22)
        self.assertEqual(sum(x["catalogued"] for x in r.values()),20)
        self.assertEqual(r["0001177206-26-000009"]["table_rows_less_cover"],-10025)
        self.assertEqual(r["0001978879-26-000007"]["table_value_less_cover"],16111522)
        self.assertEqual(r["0001140361-26-044466"]["cik"],"0001555170")
        self.assertEqual(r["0001140361-26-044466"]["confidential"],"")

    def test_clock_holds(self):
        eligible, = [e for e in self.events if not e["reasons"]]
        self.assertEqual((eligible["observed"],eligible["first_public_filed_on"],
                          eligible["latest_public_update_on"]),
                         ("0001193125-26-467951","2026-11-16","2026-11-19"))
        for e in self.events:
            if e["reasons"]:
                self.assertIsNone(e["first_public_filed_on"])
                self.assertIsNone(e["latest_public_update_on"])
            self.assertIsNone(e["position_effective_date"])
            self.assertIsNone(e["trade_date"])

    def test_reciprocal_keys(self):
        keys = set()
        seen = set()
        for a,j,i,part,digest,sp,rp,so,ro in self.read("keys"):
            keys.add((a,j))
            e = self.events[i]
            self.assertEqual(a,e["observed"])
            self.assertIn(j,e["current"])
            for k,(page,off),local in ((e["security_id"],sp,so),(e["reporter_id"],rp,ro)):
                gate = self.routes[k]
                self.assertEqual(page*137+off,sum(n for n,h in gate["parts"][:part])+local)
                self.assertLess(local,gate["parts"][part][0])
                seen.add((k,part,local))
                if e["reasons"]:
                    self.assertEqual(gate["status"],"hold")
        self.assertEqual((len(keys),len(seen)),(25200,50400))

    def test_prior_and_ranges(self):
        for v in self.routes.values():
            self.assertEqual(sum(x[0] for x in v["parts"]),v["rows"])
            if v["previous_status"]=="hold":
                self.assertEqual(v["status"],"hold")
        self.assertEqual([len(x) for x in self.groups],[2047,2384,5166])
        self.assertEqual(p.verify_parts(self.folder,self.pin,self.meta["generation"],self.identity,self.groups),"hold")

    def test_wrong_range_or_partial(self):
        a,b,c = self.groups
        for groups in ([a,b], [b,a,c], [a[:25],b,c], [a[1:],b+a[:1],c],
                       [a[1:]+b[:1],b[1:]+a[:1],c]):
            with self.assertRaises(ValueError):
                p.verify_parts(self.folder,self.pin,self.meta["generation"],self.identity,groups)
        with self.assertRaises(ValueError):
            p.verify_parts(self.folder,self.pin,"prior",self.identity,self.groups)

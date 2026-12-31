from collections import Counter
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import unittest

from scripts import prepare_ownership_firm_residual_scope86 as g


class Dates(unittest.TestCase):
    def test_dates(self):
        good = dict(sec_acceptance_header="20261116215553",filed_as_of="2026-11-17",portfolio_date=g.PERIOD)
        g.chronology(good)
        for x in ("20261118215553","20261116255553","202611161","20260230215553","20260930215553"):
            with self.assertRaises(ValueError):
                g.chronology(dict(good,sec_acceptance_header=x))


@unittest.skipUnless(os.getenv("RES86") and os.getenv("TRANSPORT68"),"private inputs")
class Coverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["RES86"])
        b = (cls.root/"receipt.json").read_bytes()
        cls.pin = sha256(b).hexdigest()
        cls.meta = json.loads(b)
        cls.review = staticmethod(g.bind(cls.root,cls.pin,cls.meta["generation"]))
        cls.reports = json.loads((cls.root/"reports.json").read_bytes())
        def load(name):
            with gzip.open(cls.root/(name+".jsonl.gz")) as f:
                return list(map(json.loads,f))
        cls.keys = load("keys")
        cls.events = load("events")
        cls.clocks = {(x["accession"],x["source_row"]):x for x in load("clocks")}
        cls.policy = {r[0]:r for r in load("policy")}

    def test_receipt(self):
        for name,pin in self.meta["files"].items():
            self.assertEqual(sha256((self.root/name).read_bytes()).hexdigest(),pin)
        self.assertEqual(len(self.reports),120)
        self.assertEqual(len(json.loads((self.root/"excluded.json").read_bytes())),50)
        self.assertEqual(len(self.policy),27138)
        self.assertEqual(sum(self.meta["kinds"].values()),37751)
        self.assertEqual(len(self.meta["invalid_source_only"]),5)
        self.assertEqual(self.meta["raw_case_changes"],84)

    def test_held_and_review(self):
        seen = set()
        for a,j,i,p,s,r,pin in self.keys:
            self.assertNotIn((a,j),seen)
            seen.add((a,j))
            e = self.events[i]
            self.assertEqual(e["observed"],a)
            self.assertIn(j,e["current"])
            self.assertEqual(bool(e["reasons"]),(a,j) not in self.clocks)
            for key,rank in ((e["security_id"],s),(e["reporter_id"],r)):
                gate = self.policy[key]
                self.assertEqual(gate[1],rank[2])
                if e["reasons"] or gate[1]=="hold":
                    self.assertEqual(gate[2],"hold")
        self.assertEqual(len(seen),18070)
        self.assertEqual(len(self.clocks),7835)

    def test_clocks(self):
        for e in self.events:
            self.assertIsNone(e["position_effective_date"])
            self.assertIsNone(e["trade_date"])
            first,latest = e["first_public_filed_on"],e["latest_public_update_on"]
            if e["reasons"]:
                self.assertEqual((first,latest),(None,None))
                continue
            prior,current = [self.reports[e[k]]["filed_as_of"] for k in ("original","observed")]
            self.assertEqual(first,current if e["status"]=="new" else prior)
            self.assertEqual(latest,current if e["status"] in ("removed","amended") else None)

    def test_brookfield(self):
        r = self.reports["0001193125-26-464328"]
        self.assertEqual((r["archive_filed_on"],r["filed_as_of"],r["sec_acceptance_header"]),
                         ("2026-11-16","2026-11-17","20261116215553"))
        self.assertEqual(self.meta["reasons"]["archive_filed_day_conflict"],221)
        self.assertFalse(any(c["reporter_id"]=="cik:0001001085" for c in self.clocks.values()))

    def test_replay_diagnostic_layout(self):
        used = Counter()
        t = Path(os.environ["TRANSPORT68"])
        pins = {(a,j):pin for a,j,*_,pin in self.keys}
        for path in t.glob("firm-*.jsonl.gz"):
            with gzip.open(path) as f:
                for raw in f:
                    if b'"replace"' not in raw:
                        continue
                    row = json.loads(raw)
                    k = tuple(row[6:8])
                    if k not in pins:
                        continue
                    self.assertEqual(sha256(raw).hexdigest(),pins.pop(k))
                    r = row[:11]+[None]*4
                    if k not in self.clocks:
                        with self.assertRaisesRegex(ValueError,"held"):
                            self.review(r)
                        used["held"]+=1
                        continue
                    c = self.clocks[k]
                    r[12:] = [c["position_first_public_filed_on"],c["position_latest_public_update_on"],c["sec_accepted_at"]]
                    self.review(r)
                    if not used["review"]:
                        for i in (0,2,4,7,8,10,12,13,14):
                            bad = r.copy()
                            bad[i] = "2026-02-31"
                            with self.assertRaises(ValueError):
                                self.review(bad)
                    used["review"]+=1
        self.assertFalse(pins)
        self.assertEqual(used,dict(held=10235,review=7835))

    def test_stale(self):
        for pin,tag in ((self.pin,"old"),("0"*64,self.meta["generation"])):
            with self.assertRaises(ValueError):
                g.bind(self.root,pin,tag)

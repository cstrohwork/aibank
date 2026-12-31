from collections import Counter
from hashlib import sha256
from pathlib import Path
import gzip
import json
import os
import unittest

from scripts import prepare_ownership_firm_major_scope83 as m


class Parsing(unittest.TestCase):
    def test_sequences(self):
        self.assertEqual(m.sequences("00"),())
        self.assertEqual(m.sequences("09"),(9,))
        self.assertEqual(m.sequences("4, 5, 11"),(4,5,11))
        for value in ("1,01","0","2,,3","x","-2"):
            with self.assertRaises(ValueError):
                m.sequences(value)

    def test_no_inferred_pair(self):
        self.assertEqual(m.compare([{},{}],[{}],True),"multiple")
        self.assertEqual(m.compare([{}],[],True),"role_or_class_change")
        self.assertEqual(m.compare([{}],[],False),"removed")


@unittest.skipUnless(os.getenv("MAJOR83"),"requires private output")
class Actual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["MAJOR83"])
        cls.reports = json.loads((cls.root/"reports.json").read_bytes())
        cls.events = list(cls.stream("events"))
        cls.routes = dict(cls.stream("routes"))
        cls.keys = list(cls.stream("keys"))

    @classmethod
    def stream(cls,name):
        with gzip.open(cls.root/(name+".jsonl.gz")) as f:
            yield from map(json.loads,f)

    def test_seals(self):
        raw = (self.root/"receipt.json").read_bytes()
        self.assertEqual(sha256(raw).hexdigest(),"d0f56e26b1b31c3702cb61c5df77547687eec25898fe77944363cde9ecea9454")
        for name,pin in json.loads(raw)["files"].items():
            self.assertEqual(sha256((self.root/name).read_bytes()).hexdigest(),pin)

    def test_clocks(self):
        v = self.reports["0000895421-26-000360"]
        self.assertEqual((v["sec_acceptance_header"],v["known_on"]),("20261124181027","2026-11-25"))
        self.assertEqual(v["report_type"],"13F COMBINATION REPORT")
        self.assertEqual(sum(x["catalogued"] for x in self.reports.values()),3)
        for e in self.events:
            self.assertIn("manager_role",e["reasons"])
            for k in ("first_public_filed_on","latest_public_update_on","trade_date","position_effective_date"):
                self.assertIsNone(e[k])

    def test_dependency_gap(self):
        for k in ("cusip:46436E171","cusip:00774Q346"):
            v = self.routes[k]
            self.assertEqual((v["prior"],v["status"]),("unassessed","hold"))
            self.assertGreater(v["dependencies"],0)
        x = self.routes["cusip:46436E171"]
        self.assertEqual(x["first_dependency"],[13,"cik:0002040901","0002040901-26-000006",53])
        self.assertEqual(x["scope83_direct"],0)
        self.assertFalse(any(v["prior"]=="hold" and v["status"]!="hold" for v in self.routes.values()))

    def test_keys_and_offsets(self):
        ids,seen = set(),set()
        for a,j,i,part,pin,sp,rp in self.keys:
            e = self.events[i]
            self.assertEqual(e["observed"],a)
            self.assertIn(j,e["current"])
            ids.add((a,j))
            for key,(page,off) in ((e["security_id"],sp),(e["reporter_id"],rp)):
                self.assertLess(page*137+off,self.routes[key]["rows"])
                self.assertEqual(self.routes[key]["status"],"hold")
                seen.add((key,page,off))
        self.assertEqual((len(ids),len(seen)),(65894,131788))
        counts = Counter()
        for row in self.stream("lines"):
            counts[row["kind"]] += 1
            self.assertEqual((row["accession"],row["ordinal"]) in ids,
                             row["kind"]=="share" and self.reports[row["accession"]]["form"]=="13F-HR/A")
        self.assertEqual(sum(counts.values()),133133)

    def test_residuals(self):
        rows = list(self.stream("residuals"))
        ms = [x for x in rows if x["original"]=="0000895421-26-000309"]
        self.assertEqual(sorted(x["difference"] for x in ms),[-1,-1,1])
        self.assertTrue(any(x["prior_ordinals"]==[21487] and not x["current_ordinals"] for x in ms))
        self.assertEqual(sum(x["difference"] for x in rows),65894-65486)

from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import us_nvda_period_scope107 as g


class Guard(unittest.TestCase):
    def test_no_fabricated_base(self):
        with self.assertRaisesRegex(ValueError,"absent fact"):
            g.locate({},"revenue")

    def test_no_empty_control(self):
        with self.assertRaisesRegex(ValueError,"ledger"):
            g.exclusions([],{},{})


@unittest.skipUnless(os.getenv("KIT107"),"requires retained US inputs")
class Retained(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = Path(os.environ["KIT107"])/"out"
        cls.sql,cls.cache,cls.pack = (Path(os.environ[k]) for k in ("SQL107","CACHE107","PACK105"))
        cls.decisions = json.loads((cls.pack/"decisions.json").read_bytes())
        cls.body = json.loads((cls.pack/(g.CIK+".metric-body.json")).read_bytes())
        cls.series = json.loads((cls.out/"sources.json").read_bytes())
        cls.facts = g.read(cls.cache/"companyfacts"/(g.CIK+".json.gz"),g.PINS[g.CIK][0])
        cls.tables = g.read(cls.cache/"filed_statements"/(g.CIK+".json"),g.PINS[g.CIK][1])

    def test_rebuild(self):
        with TemporaryDirectory() as tmp:
            new = Path(tmp)/"out"
            info = g.build(self.sql,self.cache,self.pack,new)
            self.assertEqual((info["facts"],info["normalized"],info["cells"]),(58,20,18))
            self.assertEqual({p.name:p.read_bytes() for p in new.iterdir()},
                             {p.name:p.read_bytes() for p in self.out.iterdir()})

    def test_exact_boundaries(self):
        for name in ("revenue",g.OP,g.GP):
            d = g.differences(self.series[name])
            self.assertEqual(d["original"],d["comparative"])
            self.assertFalse(any(d["original"].values()))
            c = d["current"]
            self.assertEqual((c["q1_plus_q2_minus_h1"],c["h1_plus_q3_minus_nine"]),
                             (-1000000,0) if name=="revenue" else (0,-1000000))
        self.assertIsNone(g.differences(self.series[g.DA])["current"]["discrete_test"])

    def test_vintage_drift(self):
        series = deepcopy(self.series["revenue"])
        series["original.h1"]["fact"]["value"] += 1
        with self.assertRaisesRegex(ValueError,"comparative drift"):
            g.differences(series)

    def test_wrong_period_unit_or_cutoff(self):
        for field,value in (("fy",2026),("unit","EUR"),("filed","2026-12-28")):
            facts = deepcopy(self.facts)
            r = facts["fields"]["revenue"][self.series["revenue"]["current.h1"]["ordinal"]]
            r[field] = value
            with self.assertRaisesRegex(ValueError,"fiscal basis"):
                g.locate(g.cache_index(facts),"revenue")

    def test_reported_cell(self):
        for i,j in ((1,2),(3,3)):
            t = deepcopy(self.tables["periods"]["quarterly"]["statements"]["income_statement"])
            t["rows"][i][j]["text"] = "0"
            with self.assertRaisesRegex(ValueError,"filed"):
                g.filed_cell(t,"revenue",self.series["revenue"]["current.nine"],"current.nine")

    def test_all_denials(self):
        h = g.exclusions(self.decisions,self.body,self.series)
        self.assertEqual(set(x["index"] for x in h.values()),{432,434,443,445,447,454})
        for x in h.values():
            body = deepcopy(self.body)
            body["rows"][1]["key"] = x["decision"]["key"]
            with self.assertRaisesRegex(ValueError,"held key selected"):
                g.exclusions(self.decisions,body,self.series)

    def test_proxy_cannot_use_alternate_da(self):
        body = deepcopy(self.body)
        body["rows"][0]["value"] += 1
        with self.assertRaisesRegex(ValueError,"D&A control"):
            g.exclusions(self.decisions,body,self.series)

    def test_zero_is_not_null(self):
        decisions = deepcopy(self.decisions)
        decisions[432]["value"] = 0
        with self.assertRaisesRegex(ValueError,"ledger"):
            g.exclusions(decisions,self.body,self.series)

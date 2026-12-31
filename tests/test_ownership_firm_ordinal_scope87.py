"""Regression checks for detached 13F seals. Physical SQL execution belongs to #75."""
import gzip
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_ordinal_scope87 as g


def record(n,ordinal=1):
    return ["cusip:037833100","A","cik:%010d"%n,"B","1","2","%010d-26-000001"%n,
            ordinal,"2026-11-01","url",g.PERIOD,"original",None,None,None,None]


def expect(row):
    return dict(reporter=row[2],day=row[8],source=row[9],revision=row[11],rows=1,
                leaf=g.sha256(b"firm/13F/scope59/v1\n"+g.line(row)).hexdigest())


def stream(*rows):
    return [(r,g.line(r)) for r in rows]


class Ordinals(unittest.TestCase):
    def setUp(self):
        self.a,self.b,self.c = [record(i) for i in (3,4,5)]
        self.f = {r[6]:expect(r) for r in (self.a,self.b,self.c)}

    def test_three_ranges(self):
        done,counts = g.scan([stream(r) for r in (self.a,self.b,self.c)],{},self.f)
        self.assertEqual(counts,[1,1,1])
        self.assertEqual([r["part"] for r in done.values()],[0,1,2])

    def test_watch_cross_range(self):
        self.c[6] = self.a[6]
        self.c[0] = "cusip:67066G104"
        for j in (1,2):
            self.c[7] = j
            with self.assertRaisesRegex(ValueError,"repeated accession"):
                g.scan([stream(r) for r in (self.a,self.b,self.c)],{},self.f)

    def test_inside_range(self):
        with self.assertRaisesRegex(ValueError,"ordinal"):
            g.scan([stream(self.a,self.a)],{},self.f)
        with self.assertRaisesRegex(ValueError,"split reporter"):
            g.scan([stream(self.a),stream(self.a)],{},self.f)

    def test_excluded(self):
        key = tuple(self.a[6:8])
        with self.assertRaisesRegex(ValueError,"excluded key"):
            g.scan([stream(self.a)],{key:"held"},self.f)
        with self.assertRaisesRegex(ValueError,"duplicate exclusion"):
            g.exclusions([[*key,"held"]]*2)

    def test_ordinal_type(self):
        for bad in (True,1.0,"1",0,-1,None):
            with self.assertRaisesRegex(ValueError,"source key"):
                g.key(self.a[6],bad)

    def test_identity_and_amount(self):
        for i,v in ((11,"replace"),(5,"3"),(8,"2026-11-02"),(7,2),(0,"cusip:67066G104")):
            row = self.a.copy()
            row[i] = v
            with self.assertRaisesRegex(ValueError,"source (identity|leaf)"):
                g.scan([stream(row)],{},self.f)

    def test_orphan(self):
        with self.assertRaisesRegex(ValueError,"missing accession"):
            g.scan([stream(self.a),stream(self.b),[]],{},self.f)

    def test_disposition(self):
        db = Mock()
        db.execute.return_value = [self.a+["approved"]]
        with self.assertRaisesRegex(ValueError,"disposition"):
            list(g.physical(db))
        db.execute.assert_called_once_with(g.READ)


@unittest.skipUnless(os.getenv("ORD87") and os.getenv("TRANSPORT68"),"retained package required")
class Actual(unittest.TestCase):
    def test_manifest_substitution(self):
        out = Path(os.environ["ORD87"])
        with self.assertRaisesRegex(ValueError,"binding"):
            g.compare(out,g.sha256((out/"receipt.json").read_bytes()).hexdigest(),b"{}",[])

    def test_full_reencoded_transport(self):
        out = Path(os.environ["ORD87"])
        root = Path(os.environ["TRANSPORT68"])
        spec = json.loads(g.pinned(root/"receipt.json",g.TRANSPORT))
        meta = json.loads((out/"receipt.json").read_bytes())
        def read(k):
            return json.loads(gzip.decompress(g.pinned(out/k,meta["files"][k])))
        expected = read("filings.json.gz")
        held = g.exclusions(read("excluded.json.gz"))
        def rows(part):
            db = Mock()
            db.execute.return_value = (tuple(row)+("review_only",) for row,_ in g.source(root,part))
            yield from g.physical(db)
        inputs = {a:{k:v for k,v in b.items() if k not in ("part","first","last","ordinal_sha256")}
                  for a,b in expected.items()}
        actual,counts = g.scan((rows(p) for p in spec["parts"]),held,inputs)
        self.assertEqual(actual,expected)
        self.assertEqual(counts,g.SIZES)
        self.assertEqual(len(held),9606)
        self.assertEqual(len(actual),8731)
        self.assertEqual(sum(v["clocks"] for v in actual.values()),98)
        self.assertEqual(actual["0001630064-26-000006"]["revision"],"replace")

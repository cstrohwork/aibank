import unittest
from pathlib import Path
import sys
import tempfile
from io import BytesIO
from hashlib import sha256

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_original_census_scope97 as c


class Original(unittest.TestCase):
    def setUp(self):
        self.a = "0000000001-26-000001"
        self.h = "0000000002-26-000001"
        self.rows = [["cusip:037833100","Example","cik:0000000001","Manager",
                      "2.000000000000","4.000000000000",self.a,n,"2026-11-15","url",c.PERIOD]
                     for n in (2,5)]
        items = {row[7]:c.line(row) for row in self.rows}
        self.r = dict(rows=2,clocks=0,first=2,last=5,part=1,reporter=self.rows[0][2],
            day="2026-11-15",source="url",
            projection=sha256(b"".join(items.values())).hexdigest(),
            ordinal_sha256=sha256(b"".join(n.to_bytes(8,"big") for n in items)).hexdigest(),
            leaf=sha256(c.PREFIX+b"".join(c.line(row+["original",None,None,None,None])
                                           for row in self.rows)).hexdigest())
        self.held = dict(self.r,reporter="cik:0000000002")
        self.bad = self.rows[0].copy()
        self.bad[2],self.bad[6] = self.held["reporter"],self.h

    def test_unordered(self):
        with tempfile.TemporaryDirectory() as tmp:
            rejected,skips = c.census([self.bad,*self.rows[::-1]],{self.a:self.r},{self.h:self.held},
                                      {(self.h,2):"manager_role"},{},{},tmp)
        self.assertEqual((skips,rejected[0][:3]),(0,[self.h,2,"manager_role"]))
        self.assertEqual(c.verify_group(self.a,self.r,self.rows[::-1]),2)

    def test_individual_fields(self):
        for i in range(11):
            first = self.rows[0].copy()
            first[i] = 3 if i==7 else first[i]+"X"
            with self.subTest(i=i),self.assertRaises(ValueError):
                c.verify_group(self.a,self.r,[first,self.rows[1]])

    def test_missing_duplicate_boolean(self):
        for rows in ([],self.rows[:1],self.rows*2,[self.rows[0][:7]+[True]+self.rows[0][8:]]):
            with self.assertRaises(ValueError):
                c.verify_group(self.a,self.r,rows)

    def test_held_exact(self):
        for rows in ([],[self.bad]*2,[self.bad]):
            with self.assertRaises(ValueError):
                c.partition(rows,{}, {self.h:self.held},{(self.h,5 if len(rows)==1 else 2):"hold"},
                            {},{},[BytesIO()])

    def test_clock_and_revision(self):
        items = {row[7]:c.line(row) for row in self.rows}
        for suffix in (b',"original","2026-11-15",null,null,null]\n',b',"replace",null,null,null,null]\n'):
            with self.assertRaisesRegex(ValueError,"review drift"):
                c.fingerprint(items,dict(self.r,clocks=1),{2:suffix})

    def test_inverse_and_axes(self):
        def read(index,field,x):
            return self.rows if x in (self.a,self.r["reporter"]) else []
        args = {self.a:self.r},{self.h:self.held}
        self.assertEqual(c.compare_part(*args,1,read),2)
        for part,fn in ((0,read),(1,lambda i,f,x: self.rows),(1,lambda i,f,x:
                         [] if i=="by_reporter" else read(i,f,x))):
            with self.assertRaises(ValueError):
                c.compare_part(*args,part,fn)

    def test_manifest(self):
        with self.assertRaisesRegex(ValueError,"phase pin"):
            c.compare_ranges(None,"inverse",b"{}",[])


class Retained(unittest.TestCase):
    def test_review_and_zero_clock_filing(self):
        import os
        if "SCOPE97" not in os.environ:
            self.skipTest("requires private packet and retained firm Parquet")
        reports,held = c.load_packet(Path(os.environ["SCOPE97"]))
        chosen = {a:r for a,r in reports.items() if r["clocks"]}
        a = next(a for a,r in reports.items() if not r["clocks"] and r["rows"]>1000)
        chosen[a] = reports[a]
        rows = list(c.base.market_rows(Path(os.environ["PARQUET"]),chosen))
        self.assertEqual(sum(r["clocks"] for r in chosen.values()),98)
        self.assertEqual(len(rows),sum(r["rows"] for r in chosen.values()))
        for acc,r in chosen.items():
            subset = [row for row in rows if row[6]==acc]
            self.assertEqual(c.verify_group(acc,r,subset),r["rows"])
            with self.assertRaises(ValueError):
                c.verify_group(acc,r,subset[:-1])
        self.assertEqual(len(held),26)

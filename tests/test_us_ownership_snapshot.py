import sqlite3
import tempfile
import unittest
from pathlib import Path
from scripts.index_us_ownership_snapshot import build, PILOTS

class Snapshot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rows = [('firm','cusip:'+v,k,'cik:0000000123','Firm','0.500','1.00','a',i,'2026-11-01','url','2026-09-30') for i,(k,v) in enumerate(PILOTS.items())]
        self.m = dict(tag='test',report_period='2026-09-30',published={},assets={})
        for lane in ['firm','fund']:
            self.m['published'][lane]=dict(position_rows=4,security_count=4,reporter_count=1,filing_count=1)
            self.m['assets']['ownership-'+lane+'.parquet']=dict(rows=4,sha256='test')

    def test_isolation(self):
        for lane, key in [('firm','cik:0000000123'),('fund','series:S000000001')]:
            rows=[(lane,*r[1:3],key,*r[4:]) for r in self.rows]
            build(self.root/lane,lane,self.m,[rows])
            db=sqlite3.connect(self.root/lane/(lane+'.sqlite'))
            self.assertEqual(db.execute('SELECT DISTINCT reporter_id, shares FROM positions').fetchall(),[(key,'0.500')])
            db.close()

    def test_fund_lei(self):
        key='fund:lei:1234567890ABCDEFGHIJ'
        rows=[('fund',*r[1:3],key,*r[4:]) for r in self.rows]
        build(self.root/'lei','fund',self.m,[rows])
        with self.assertRaises(ValueError):
            build(self.root/'bad','fund',self.m,[[('fund',*r[1:]) for r in self.rows]])

    def test_reject(self):
        for i,rows in enumerate([self.rows[:3],self.rows+self.rows, [('fund',*self.rows[0][1:])], [(*self.rows[0][:-1],'2026-06-30')], [('firm','s','i','series:S',*self.rows[0][4:])]]):
            out=self.root/str(i)
            with self.assertRaises((ValueError,sqlite3.IntegrityError)):
                build(out,'firm',self.m,[rows])
            self.assertFalse((out/'firm.sqlite').exists())

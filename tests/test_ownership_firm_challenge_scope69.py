"""SQLite TEMP fixtures only. No ownership store or connection to a service."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import unittest

from scripts import prepare_ownership_firm_challenge_scope69 as c

TEST = dict(domain='firm',generation='fixture',ranges=['abc','def','ghi'])
HELD = ['0000000001-26-000003',4,'hold']
ROW = ['cusip:123456782','I','cik:0000000001','R','1','2','0000000001-26-000001',1,
       '2026-11-10','fixture','2026-09-30','original','2026-11-10',None,'stamp','a'*64]


def fixture(controls):
    db = sqlite3.connect(':memory:')
    db.executescript("""
        CREATE TEMP TABLE positions(security_id TEXT,issuer_name TEXT,reporter_id TEXT,
        reporter_name TEXT,shares TEXT,value_usd TEXT,accession TEXT,source_row INTEGER,
        filing_date TEXT,source_url TEXT,report_period TEXT);
        CREATE UNIQUE INDEX temp.source_key ON positions(accession,source_row);
        CREATE INDEX temp.by_security ON positions(security_id,reporter_id,accession,source_row);
        CREATE INDEX temp.by_reporter ON positions(reporter_id,security_id,accession,source_row);
        CREATE TEMP TABLE filing_revision(accession TEXT PRIMARY KEY, revision TEXT, disposition TEXT);
        CREATE TEMP TABLE position_disclosure(accession TEXT,source_row INTEGER,
        first_public_filed_on TEXT,latest_public_update_on TEXT,sec_accepted_at TEXT,
        raw_sha256 TEXT,PRIMARY KEY(accession,source_row));
    """)
    for row in controls:
        db.execute('INSERT INTO positions VALUES(?,?,?,?,?,?,?,?,?,?,?)',row[:11])
        db.execute('INSERT OR IGNORE INTO filing_revision VALUES(?,?,?)',
                   (row[6],row[11],'review_only'))
        if row[12]:
            db.execute('INSERT INTO position_disclosure VALUES(?,?,?,?,?,?)',row[6:8]+row[12:])
    return db


def reply(db,q):
    return dict(before=TEST,after=TEST,part=q['part'],batch=q['batch'],
                target=TEST['ranges'][q['part']],sql_sha256=q['sql_sha256'],success=True,
                results=list(map(list,db.execute(q['sql']))))


class Challenge(unittest.TestCase):
    def setUp(self):
        self.db = fixture([ROW])
        self.addCleanup(self.db.close)
        self.q = c.challenge([HELD],[(0,ROW),(1,ROW[:7]+[2]+ROW[8:])],0,0)

    def reject(self,**changes):
        with self.assertRaises(ValueError):
            c.compare([self.q],TEST,[reply(self.db,self.q)|changes])

    def test_exact(self):
        c.compare([self.q],TEST,[reply(self.db,self.q)])

    def test_denied_and_truncated(self):
        self.reject(success=False)
        self.reject(success=1)
        self.reject(results=[])
        self.reject(results=reply(self.db,self.q)['results'][:-1])

    def test_mixed(self):
        self.reject(after=TEST|dict(generation='changed'))
        self.reject(target='ghi')
        self.reject(part=False)
        self.reject(sql_sha256='stale')

    def test_wrong_domain_and_aliases(self):
        for change in [dict(domain='fund'),dict(generation=c.COLD),dict(ranges=['a','a','b'])]:
            with self.assertRaises(ValueError):
                c.binding(TEST|change)

    def test_injected_key(self):
        for key in [("bad'",1),(ROW[6],True),(ROW[6],0)]:
            with self.assertRaises(ValueError):
                c.query([key],0,0)

    def test_held_leak(self):
        self.db.execute('UPDATE positions SET accession=?,source_row=?',HELD[:2])
        self.reject()

    def test_cross_range(self):
        self.db.execute('INSERT INTO positions SELECT security_id,issuer_name,reporter_id,'
                        'reporter_name,shares,value_usd,accession,2,filing_date,source_url,'
                        'report_period FROM positions')
        self.reject()

    def test_orphan_clock(self):
        self.db.execute('INSERT INTO position_disclosure VALUES(?,?,NULL,NULL,NULL,NULL)',HELD[:2])
        self.reject()

    def test_fabricated_update(self):
        self.db.execute('UPDATE position_disclosure SET latest_public_update_on=first_public_filed_on')
        self.reject()

    def test_count(self):
        for stream in [[],[reply(self.db,self.q)]*2]:
            with self.assertRaises(ValueError):
                c.compare([self.q],TEST,stream)

    def test_duplicate_json(self):
        with self.assertRaises(ValueError):
            c.strict('{"results":[],"results":[]}')


def exercise(root):
    def read(name):
        return list(map(c.strict,(root/name).read_bytes().splitlines()))
    controls = read('controls.jsonl')
    queries = read('queries.jsonl')
    with closing(fixture([])) as db:
        print(sqlite3.sqlite_version, *db.execute(
            'EXPLAIN QUERY PLAN '+queries[0]['sql']),sep='\n')
    for part in range(3):
        plan = [q for q in queries if q['part']==part]
        rows = [r for i,r in controls if i==part]
        with closing(fixture(rows)) as db:
            db.execute('PRAGMA query_only=ON')
            c.compare(plan,TEST,(reply(db,q) for q in plan))
            print('TEMP fixture',part,'queries',len(plan),'controls',len(rows))


if __name__ == '__main__':
    exercise(Path(sys.argv[1]))

"""N-PX-specific no-network fixture against exact #466 catalogue adoption."""
import datetime as dt
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import sec_history as h

A='0000000003-26-000001'
B='0000000004-26-000002'
def master(acc=A, date='2026-12-31', form='N-PX/A', cik='0000000003'):
    return dict(accession=acc,filing_date=date,form=form,cik=cik,source=f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}.txt')
def atom(acc=A,date='2026-12-30',form='N-PX/A',cik='0000000003',provisional=False):
    return dict(master(acc,date,form,cik),discovery_source='sec_latest_filings_atom',filing_date_provisional=provisional,filing_date_source='atom_fallback_unverified' if provisional else 'atom_summary_filed',atom_updated='2026-12-31T15:00:00Z')

class SameQuarter(unittest.TestCase):
    def exercise(self,old,new,expected_hold,expected_receipt):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d); path=root/'history/catalogue/2026Q4.json.gz'
            meta=path.with_name('2026Q4.meta.json'); receipt=root/'history/catalogue/reconciliation/npx-adjacent.json.gz'
            control=master(B,'2026-12-31','13F-HR','0000000004')
            raw=root/'history/raw/original.txt.gz';raw.parent.mkdir(parents=True);raw.write_bytes(b'immutable original fixture')
            state={A:{'status':'archived','raw_file':str(raw)}}
            h.save(path,old);h.save(meta,{'fetched_date':'2026-12-30','filings':0})
            with mock.patch.object(h,'fetch',return_value=b'fixture only'), mock.patch.object(h,'parse_master',return_value=[new,control]), mock.patch.object(h,'current_feed_rows',return_value=[]) as live:
                rows,err=h.catalogue(root,'2026-10-01',dt.date(2026,12,31))
                self.assertEqual(live.call_args.args[1],{A,B})
                self.assertEqual(raw.read_bytes(),b'immutable original fixture')
                self.assertEqual(len([r for r in rows if r['accession']==A]),0 if expected_hold else 1)
                self.assertEqual(len([r for r in err if r.get('source')=='npx_adjacent_quarter_reconciliation']),int(expected_hold))
                self.assertEqual(h.investor_filing_period(rows,state,'2026-10-01','2026-12-31')['archived'],0 if expected_hold else 1)
                if expected_hold:
                    retained=h.load(path)
                    for x in old:self.assertIn(x,retained)
                    self.assertIn(new,retained)
                else:
                    self.assertEqual([r for r in h.load(path) if r['accession']==A],[new])
                self.assertEqual(receipt.exists(),expected_receipt)
                if expected_receipt:
                    rec=list(h.load(receipt).values())
                    self.assertEqual(len(rec),1)
                    for x in old:self.assertIn(x,[v['row'] for v in rec[0]['evidence']])
                files=[path,meta,raw]+([receipt] if receipt.exists() else [])
                before=tuple(p.read_bytes() for p in files)
                r2,e2=h.catalogue(root,'2026-10-01',dt.date(2026,12,31))
                self.assertEqual((r2,e2),(rows,err))
                self.assertEqual(tuple(p.read_bytes() for p in files),before)
                # A later actual master refresh must not discard unresolved Atom rows.
                if expected_hold:
                    h.save(meta,{'fetched_date':'2026-12-30','filings':1})
                    r3,e3=h.catalogue(root,'2026-10-01',dt.date(2026,12,31))
                    self.assertEqual(r3,rows)
                    self.assertTrue(any(x.get('accession')==A for x in e3))
                    for x in old:self.assertIn(x,h.load(path))
    def test_same_quarter_literal_conflict_held(self):
        self.exercise([atom()],master(),True,False)
    def test_same_quarter_provisional_date_confirmed_receipt(self):
        self.exercise([atom(provisional=True)],master(),False,True)
    def test_same_quarter_literal_equal_receipt(self):
        self.exercise([atom(date='2026-12-31')],master(),False,True)
    def test_same_quarter_identity_mismatch_held(self):
        self.exercise([atom(cik='0000000005',provisional=True)],master(),True,False)
    def test_same_quarter_form_conflict_held(self):
        self.exercise([atom(provisional=True)],master(form='NPORT-P'),True,False)
    def test_multiple_atom_observations_preserved(self):
        self.exercise([atom(),atom(date='2026-12-29',provisional=True)],master(),True,False)
    def test_unrelated_filing_unchanged(self):
        self.exercise([atom(form='NPORT-P',provisional=True)],master(form='NPORT-P'),False,False)
if __name__=='__main__':unittest.main()

"""Exact #466 source, synthetic catalogue, no SEC or shared writes."""
import datetime as dt
import json
import pathlib
import tempfile
import sys
from unittest import mock
sys.path.insert(0, str(pathlib.Path(sys.argv[1]).resolve()))
import sec_history as h

A='0000000003-26-000001'
def master(d):
    return dict(accession=A,filing_date=d,form='N-PX/A',cik='0000000003')
def scenario(master_date, atom_date, append_same_quarter):
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d); c=root/'history/catalogue'
        q4=c/'2026Q4.json.gz'; q3=c/'2026Q3.json.gz'
        old=master(master_date)
        atom=dict(master(atom_date),discovery_source='sec_latest_filings_atom',
                  filing_date_provisional=False,filing_date_source='atom_summary_filed')
        other=dict(accession='0000000004-26-000002',filing_date='2026-12-31' if append_same_quarter else '2026-09-30',
                   form='13F-HR',cik='0000000004',discovery_source='sec_latest_filings_atom')
        h.save(q4, sorted([old,atom],key=lambda x:x['filing_date']))
        h.save(q3,[])
        for p in (q3,q4):
            h.save(p.with_name(p.name.replace('.json.gz','.meta.json')),{'fetched_date':'2026-12-31'})
        raw=root/'history/raw/fixture'; raw.parent.mkdir(); raw.write_bytes(b'immutable synthetic raw')
        receipt=c/'reconciliation/npx-adjacent.json.gz'
        with mock.patch.object(h,'fetch',side_effect=AssertionError('network denied')),mock.patch.object(h,'current_feed_rows',side_effect=[[other],[]]) as live:
            first,err=h.catalogue(root,'2026-07-01',dt.date(2026,12,31))
            remaining=[r for r in h.load(q4) if r['accession']==A]
            second,err2=h.catalogue(root,'2026-07-01',dt.date(2026,12,31))
            out={'master':master_date,'literal_atom':atom_date,'unrelated_append_same_quarter':append_same_quarter,
                 'before':2,'after':len(remaining),'retained':remaining,
                 'first_hold':any(x.get('accession')==A for x in err),
                 'second_hold':any(x.get('accession')==A for x in err2),
                 'second_queue':sum(x['accession']==A for x in second),
                 'target_known_before_feed':A in live.call_args_list[0].args[1],
                 'raw_unchanged':raw.read_bytes()==b'immutable synthetic raw','receipt_exists':receipt.exists()}
            assert out['first_hold'] and out['target_known_before_feed'] and out['raw_unchanged']
            assert out['after']==(1 if append_same_quarter else 2)
            assert out['second_hold']==(not append_same_quarter)
            assert out['second_queue']==int(append_same_quarter) and not out['receipt_exists']
            return out
out=[scenario('2026-12-31','2026-12-30',True),scenario('2026-12-30','2026-12-31',True),scenario('2026-12-31','2026-12-30',False)]
print(json.dumps({'scope':'synthetic only; exact draft source 49db38e8','cases':out},indent=2))

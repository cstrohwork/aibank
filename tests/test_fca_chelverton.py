import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import stage_fca_chelverton as a

def fixture():
    # synthetic values with same scope and printed-total difference, not source roster
    names=['Synthetic holding '+str(i) for i in range(1,69)]+['Chamberlin*','The Revel Collective*']
    vals=[500]*63+[159]+[0]*4
    # 31500 + 159, remaining zero replaced by small positive values offset first row.
    vals=[496]+[500]*62+[159]+[1]*4+[0]*2
    assert len(vals)==70 and sum(vals)==31659
    bps=[147]*67+[151]+[0,0]
    assert sum(bps)==10000
    fs=[]
    for i,(n,v,b) in enumerate(zip(names,vals,bps)):
        fs.append(dict(reported_security_name=n,reported_sector='Banks',reported_value_gbp_thousands=v,reported_pct_portfolio=str(a.Decimal(b)/100)))
    text='Chelverton UK Dividend Trust PLC\nAnnual Report\f'
    for i,seq in enumerate([fs[:47],fs[47:]],1):
        text+='Portfolio Statement\n at 30 April 2026'+(' (continued)' if i==2 else '')+'\nStock Name    Sector   £’000   % of portfolio\n'
        for r in seq:
            text+=f"{r['reported_security_name']}    Banks    {r['reported_value_gbp_thousands'] or '–'}   {r['reported_pct_portfolio']}\n"
        if i==2:text+='Total Portfolio      31,660    100.0\nChamberlin Plc and The Revel Collective Plc have therefore been written down to nil.\n'
        text+='\f'
    return text,a.fingerprint(fs)

class ChelvertonTest(unittest.TestCase):
    def setUp(self):
        self.text,self.fp=fixture()
        self.p=patch.object(a,'INDEX_FINGERPRINT',self.fp);self.p.start();self.addCleanup(self.p.stop)
        self.f=a.parse_layout(self.text,'a'*64,1234,'2026-12-24T08:00:00+00:00')
    def test_stage(self):
        self.assertEqual(self.f['page_counts'],[47,23])
        with tempfile.TemporaryDirectory() as td:
            out=Path(td);s=a.stage(self.f,out)
            self.assertEqual(s,a.stage(self.f,out))
            self.assertEqual(s['counts'],dict(positions=70,quarantined=70,entities=1,securities=70,source_documents=1))
            p=(out/s['manifest_path']).parent
            obs=list(map(json.loads,(p/'positions.jsonl').read_text().splitlines()))
            self.assertEqual(sum(r['reported_zero_valuation'] for r in obs),2)
            self.assertTrue(all(r['shares'] is None and r['native_currency'] is None and r['trade_date'] is None and r['market_value'] is None and r['source_document_publication_date'] is None for r in obs))
    def test_independent_fingerprint(self):
        z=copy.deepcopy(self.f);z['positions'][0]['reported_security_name']='mistaken name'
        with self.assertRaises(a.StageError):a.verify(z)
    def test_total_and_nil_guard(self):
        z=copy.deepcopy(self.f);z['positions'][0]['reported_value_gbp_thousands']+=1
        with self.assertRaises(a.StageError):a.verify(z)
        with self.assertRaises(a.StageError):a.parse_layout(self.text.replace('written down to nil','not stated'), 'a'*64,1234,'2026-12-24T08:00:00+00:00')
    def test_lineage_guard(self):
        z=copy.deepcopy(self.f);z['source_document_publication_date']='2026-06-29'
        with self.assertRaises(a.StageError):a.verify(z)
if __name__=='__main__':unittest.main()

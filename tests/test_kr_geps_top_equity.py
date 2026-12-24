import sys,unittest,pathlib,tempfile,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import stage_kr_geps_top_equity as a

def fixture():
    return ('번호,종목명,평가액(억원),자산군_내_비중(퍼센트),시장비중(퍼센트)\n'+
            '\n'.join(f'{i},주식{i},{(11-i)*10},4.1,1.0' for i in range(1,11))+'\n').encode('utf-8')
class Test(unittest.TestCase):
    def test_scaled_and_scope(self):
        r=a.parse_csv(fixture())
        self.assertEqual(len(r),10); self.assertEqual(r[0]['reported_value_krw'],'10000000000')
        self.assertEqual(r[-1]['rank'],10)
        self.assertEqual(r[0]['reported_market_pct'],'1.0')
    def test_reject_rank_counts_and_range(self):
        for raw in [fixture().replace(b'10,',b'11,',1),fixture().splitlines()[0]+b'\n',fixture().replace(b'4.1',b'101',1)]:
            with self.assertRaises(a.StageError):a.parse_csv(raw)
    def test_exact_stage_replay_and_no_ownership_inference(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td);raw=fixture();(p/'source.csv').write_bytes(raw)
            f=dict(source_sha256=a.sha256_bytes(raw),source_bytes=len(raw),portfolio_as_of_date=a.ASOF,
                dataset_id=a.ID,license_statement=a.LICENSE,license_url=a.LIC,catalog_url=a.CAT,
                expected_rows=10,requests_count=4,source_catalog_title=a.TITLE,
                source_url=a.HOST+'/cmm/cmm/fileDownload.do?a=b',portal_registered_date='2026-04-28',
                portal_modified_date='2026-09-02',portal_publication_date='2026-04-28',
                retrieved_at='2026-12-24T08:00:01.123456Z',catalog_sha256='a'*64)
            a.write_json(p/'facts.json',f)
            r=a.stage(p,p/'out');self.assertEqual(r,a.stage(p,p/'out'))
            self.assertEqual(r['counts']['positions'],10);self.assertEqual(r['counts']['quarantined'],10)
            b=(p/'out'/r['manifest_path']).parent
            x=json.loads((b/'positions.jsonl').read_text().splitlines()[0])
            self.assertIsNone(x['reported_holding_pct']);self.assertIsNone(x['shares']);self.assertIsNone(x['native_currency'])
            self.assertIsNone(x['original_public_filing_date']);self.assertIsNone(x['latest_position_specific_amendment_date'])
            self.assertEqual(x['source_vintage_available_from'],'2026-12-24T08:00:01.123456+00:00')
            (b/'positions.jsonl').write_text('tampering')
            with self.assertRaises(a.StageError):a.stage(p,p/'out')
if __name__=='__main__':unittest.main()

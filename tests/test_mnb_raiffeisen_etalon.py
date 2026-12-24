import json,sys,tempfile,unittest,re
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_etalon as a

def fixture():
 lines=[a.FUND,a.REGISTRY,a.MANAGER,*[d+' '+v for d,v in a.CUTOFF.items()],'II. Vagyonkimutatás']
 for d,k in a.DATES.items():
  total=a.IDX['total'][k]
  lines += ['BEFEKTETÉSI ALAP NETTÓ ESZKÖZÉRTÉKE FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON',d.replace('-','.')+'.','Instrumentum Devizanem ISIN Névérték Eszköz érték %','Átruházható értékpapírok '+f"{int(total):,}".replace(',',' ')+(' 93,53' if k=='jan' else ' 74,34')]
  vals=[list(x['c']) for x in a.IDX['indexed_facts'][k]]
  # independently transcribed index can differ from actual PDF; use a deliberate source mismatch.
  if k=='jan':
   vals[0][0]='2035/A MÁK'
  lines += ['    '.join(v) for v in vals]
  if k=='jul':lines+=['Átruházható értékpapírok 186 942 010 245 109,11']
  lines += ['Banki egyenlegek']
  for cl,n in a.NAVS[d].items():lines += [(a.FUND.removesuffix(' Alap') if k=='jul' and cl=='U' else a.FUND)+' '+cl+' sorozat','Nettó eszközérték '+n+' '+a.CLASSES[cl]]
 lines += ['III. A forgalomban lévő befektetési jegyek száma','IV. A befektetési alap összetétele','Nagyságrend: Ft',*['    '.join(x['c']) for x in a.IDX['indexed_facts']['section_iv']],'V. Az alapkezelő működésében']
 return '\n'.join(lines)

class Test(unittest.TestCase):
 def test_disjoint_and_dates(self):
  self.assertEqual(a.AID,'934464');self.assertEqual(set(a.DATES),{'2026-01-05','2026-07-01'})
  with self.assertRaises(ValueError):a.get(a.common.url('934474'))
 def test_total_and_conflicting_continuation(self):
  f=a.parse_text(fixture());self.assertEqual([len(f['tables'][d]['rows']) for d in a.DATES],[94,95])
  self.assertEqual(next(c for c in f['reported_unit_share_classes'] if c['reported_series']=='U')['reported_table_refs'][1]['reported_class_label'],'Raiffeisen Etalon Abszolút Hozamú U sorozat')
  self.assertEqual(f['reported_july_qualification']['continuation_subtotal'],'186942010245')
  self.assertEqual(f['tables']['2026-07-01']['computed_value_sum'],'127365990374')
  self.assertEqual(f['independent_index_differences']['2026-01-05'][0]['raw_name'],'2035/A MÁK')
  self.assertTrue(any(not x['isin_checksum_valid'] for x in f['tables']['2026-01-05']['rows']))
  with self.assertRaises(ValueError):a.parse_text(fixture().replace('186 942 010 245','186 942 010 246'))
  with self.assertRaises(ValueError):a.parse_text(fixture().replace('2 056 630 000','2 056 630 001'))
 def test_no_lookthrough_and_immutable_replay(self):
  f=a.parse_text(fixture());f.update(source_record_id='fixture:934464',attachment_id='934464',attachment_url=a.common.url(a.AID),publication_display_local=a.common.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T15:54:00Z',source_vintage_available_from='2026-12-24T15:54:00Z')
  with tempfile.TemporaryDirectory() as td,patch.object(a,'get',side_effect=AssertionError('no source calls')):
   p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
   rows=[json.loads(x) for x in (p/s['bundle']/'positions.jsonl').read_text().splitlines()]
   self.assertEqual(len(rows),189);self.assertEqual(s['counts']['quarantined'],189);self.assertEqual(len(set(x['position_id'] for x in rows)),189)
   self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['ownership_percentage'] is None and x['market_value'] is None and x['valuation_currency']=='HUF' and x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None for x in rows))
if __name__=='__main__':unittest.main()

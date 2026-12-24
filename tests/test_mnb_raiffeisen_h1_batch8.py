import json,sys,tempfile,unittest,re,collections
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_h1_batch8 as a
def rowlayout(row,nom):
 m=re.fullmatch(r'(.+?) ([A-Z]{3}) ([A-Z]{2}[A-Z0-9]{9}[0-9]) '+re.escape(nom)+r' ('+a.AMT+r') ([0-9]+,[0-9]+)',row)
 if not m:raise AssertionError((row,nom))
 name,ccy,isin,val,weight=m.groups()
 return '    '.join((name,ccy,isin,nom,val,weight))
def fixture(k):
 r=a.REPORTS[k];lines=[r['fund'],r['fund_registry'],a.MANAGER,*[d+' '+v for d,v in r['cutoff_nav_facts'].items()],'II. Vagyonkimutatás']
 for key in ('2026-01-05','2026-07-01'):
  lines += ['BEFEKTETÉSI ALAP NETTÓ ESZKÖZÉRTÉKE FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON',key.replace('-','.')+'.']
  if key not in r['tables']:continue
  spec=r['tables'][key]
  lines += ['Instrumentum Devizanem ISIN Névérték Eszköz érték %','Átruházható értékpapírok '+f"{int(spec['total']):,}".replace(',',' ')+' '+spec['weight'].replace('.',','),*[rowlayout(x,n) for x,n in zip(spec['rows'],spec['nominals'])],'Banki egyenlegek']
  for cl,nv in spec['class_navs'].items():
   label=(r['fund']+'a' if k=='934474' and cl=='Q' else r['fund'])+' '+cl+' sorozat'
   lines += [label,'Nettó eszközérték '+nv+' '+r['classes'][cl]]
 lines += ['III. A forgalomban lévő befektetési jegyek száma','IV. A befektetési alap összetétele','Nagyságrend: '+r['currency_label']]
 spec=r['tables']['2026-07-01'];groups=collections.Counter()
 for x,n in zip(spec['rows'],spec['nominals']):
  isin=re.search(r'\b'+a.ID+r'\b',x).group()
  groups[isin]+=int(n.replace(' ',''))
 for row in r['iv_rows']:
  isin=re.search(r'\b'+a.ID+r'\b',row).group()
  nominal=f"{groups[isin]:,}".replace(',',' ')
  lines.append(rowlayout(row,nominal))
 lines += ['V. Az alapkezelő működésében']
 return '\n'.join(lines)

class Test(unittest.TestCase):
 def test_disjoint_scope(self):
  self.assertEqual(set(a.REPORTS),{'934474','934475'})
  self.assertEqual([len(t['rows']) for r in a.REPORTS.values() for t in r['tables'].values()],[28,38,34])
  with self.assertRaises(ValueError):a.get(a.url('934468'))
 def test_pro_raster_hold_no_zeros(self):
  f=a.parse_text('934474',fixture('934474'))
  self.assertEqual(set(f['tables']),{'2026-07-01'})
  self.assertEqual(f['unselected_source_tables'][0]['actual_date'],'2026-01-05')
  self.assertIsNone(f['unselected_source_tables'][0]['denominator'])
  self.assertEqual(f['section_iv_repeated_line_count'],29)
  self.assertEqual(f['section_iv_distinct_line_count'],28)
  q=next(x for x in f['reported_unit_share_classes'] if x['reported_series']=='Q')
  self.assertIn('Alapa Q',q['reported_table_refs'][0]['reported_class_label'])
  with self.assertRaises(ValueError):a.parse_text('934474',fixture('934474').replace('37 422 094','37 422 095'))
 def test_start_duplicate_lots_and_iv_scope(self):
  f=a.parse_text('934475',fixture('934475'))
  self.assertFalse(f['unselected_source_tables'])
  self.assertEqual(f['section_iv_repeated_line_count'],33)
  self.assertEqual(f['section_iv_distinct_line_count'],28)
  for date in f['tables']:
   cnt=collections.Counter(x['reported_isin'] for x in f['tables'][date]['rows'])
   self.assertEqual(sum(v>1 for v in cnt.values()),6)
  self.assertEqual(len(f['section_iv_aggregate_residuals']),0)
  with self.assertRaises(ValueError):a.parse_text('934475',fixture('934475').replace('751 670 754','751 670 755'))
 def test_stage_immutable_no_aggregation(self):
  for k,count in [('934474',28),('934475',72)]:
   f=a.parse_text(k,fixture(k))
   f.update(source_record_id='fixture:'+k,attachment_id=k,attachment_url=a.url(k),publication_display_local=a.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T14:59:00Z',source_vintage_available_from='2026-12-24T14:59:00Z')
   with tempfile.TemporaryDirectory() as td,patch.object(a,'get',side_effect=AssertionError('no source calls')):
    p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
    rows=[json.loads(x) for x in (p/s['bundle']/'positions.jsonl').read_text().splitlines()]
    held=[json.loads(x) for x in (p/s['bundle']/'quarantine.jsonl').read_text().splitlines()]
    self.assertEqual(len(rows),count);self.assertEqual(len(held),count);self.assertEqual(len({x['position_id'] for x in rows}),count)
    self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['ownership_percentage'] is None and x['market_value'] is None and x['valuation_currency']=='HUF' and x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None for x in rows))

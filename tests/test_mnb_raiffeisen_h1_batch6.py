import json,sys,tempfile,unittest,re
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_h1_batch6 as a

def rowlayout(row,nom):
 m=re.fullmatch(r'(.+?) ([A-Z]{3}) ([A-Z]{2}[A-Z0-9]{9}[0-9]) '+re.escape(nom)+r' ('+a.AMT+r') ([0-9]+,[0-9]+)',row)
 if not m:raise AssertionError(row)
 name,ccy,isin,val,weight=m.groups()
 return '    '.join((name,ccy,isin,nom,val,weight))

def fixture(k):
 r=a.REPORTS[k]
 lines=[r['fund'],r['fund_registry'],a.MANAGER,*[d+' '+v for d,v in r['cutoff_nav_facts'].items()],'2026. május 27-én','II. Vagyonkimutatás']
 for key,spec in r['tables'].items():
  lines += ['BEFEKTETÉSI ALAP NETTÓ ESZKÖZÉRTÉKE FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON',spec['printed_date'].replace('-','.')+'.','Instrumentum Devizanem ISIN Névérték Eszköz érték %','Átruházható értékpapírok '+f"{int(spec['total']):,}".replace(',',' ')+' '+spec['weight'].replace('.',','),*[rowlayout(x,n) for x,n in zip(spec['rows'],spec['nominals'])],'Banki egyenlegek']
  for cl,nv in spec['class_navs'].items():
   label=r['fund'] if k=='934470' and key=='2026-01-05' else r['fund']+' '+cl+' sorozat'
   lines += [label,'Nettó eszközérték '+nv+' '+r['classes'][cl]]
 lines += [('II.' if k=='934470' else 'III.')+' A forgalomban lévő befektetési jegyek száma','Portfolió összesített nettó eszközértéke 2026.07.01-én 183 711 834 597','Portfolió összesített nettó eszközértéke 2026.07.01-én 40 152','IV. A befektetési alap összetétele','Nagyságrend: '+r['currency_label']]
 spec=r['tables']['2026-07-01']
 lines += [rowlayout(x,n) for x,n in zip(spec['rows'],spec['nominals'])]*(2 if k=='934470' else 1)
 lines += ['V. Az alapkezelő működésében']
 if k=='934476':lines+=['1. számú melléklet','2026. július 01-én tartott befektetési alapok',*[x.split()[3] for x in spec['rows']]]
 return '\n'.join(lines)

class Test(unittest.TestCase):
 def test_disjoint_scope(self):
  self.assertEqual(set(a.REPORTS),{'934470','934476'})
  self.assertEqual([len(t['rows']) for r in a.REPORTS.values() for t in r['tables'].values()],[7,8,3,3])
  with self.assertRaises(ValueError):a.get(a.url('934462'))
 def test_bond_class_onset(self):
  f=a.parse_text('934470',fixture('934470'))
  self.assertEqual(f['reported_unit_share_classes'][1]['reported_table_dates'],['2026-07-01'])
  self.assertEqual(f['reported_unit_share_classes'][0]['reported_table_refs'][0]['reported_class_label'],a.REPORTS['934470']['fund'])
  self.assertEqual(f['section_iv_repeated_line_count'],16)
  self.assertEqual(f['section_iv_distinct_line_count'],8)
  self.assertEqual(sum(len(x['rows']) for x in f['tables'].values()),15)
  for bad in (fixture('934470').replace('2026. május 27','2026. május 28'),fixture('934470').replace('40 152,00 HUF','40 153,00 HUF'),fixture('934470').replace('2026.07.01.','2026.01.05.')):
   with self.assertRaises(ValueError):a.parse_text('934470',bad)
 def test_commodity_no_lookthrough(self):
  f=a.parse_text('934476',fixture('934476'))
  self.assertEqual(f['reported_fund_valuation_currency'],'HUF')
  self.assertTrue(all(x['reported_isin'] is None for x in f['reported_unit_share_classes']))
  self.assertEqual(f['section_iv_repeated_line_count'],3)
  self.assertTrue(all(row['reported_security_kind']=='reported_fund_unit' for t in f['tables'].values() for row in t['rows']))
  with self.assertRaises(ValueError):a.parse_text('934476',fixture('934476').replace('2026. július 01-én','2026. július 02-én'))
 def test_immutable_stage_no_inferred_dates(self):
  for k,count in [('934470',15),('934476',6)]:
   f=a.parse_text(k,fixture(k))
   f.update(source_record_id='fixture:'+k,attachment_id=k,attachment_url=a.url(k),publication_display_local=a.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T12:55:00Z',source_vintage_available_from='2026-12-24T12:55:00Z')
   with tempfile.TemporaryDirectory() as td:
    p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
    rows=[json.loads(x) for x in (p/s['bundle']/'positions.jsonl').read_text().splitlines()]
    held=[json.loads(x) for x in (p/s['bundle']/'quarantine.jsonl').read_text().splitlines()]
    self.assertEqual(len(rows),count);self.assertEqual(len(held),count);self.assertEqual(len({x['position_id'] for x in rows}),count)
    self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['ownership_percentage'] is None and x['market_value'] is None and x['valuation_currency']=='HUF' and x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None for x in rows))

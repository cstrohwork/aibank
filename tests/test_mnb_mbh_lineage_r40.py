import sys,tempfile,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_mbh_lineage_r40 as m
class Lineage(unittest.TestCase):
 def source(self):
  lines=['Közvetlen részvényesek 2026. szeptember 30-án:',
         'Részvényes neve      Törzsrészvény (db)   Tulajdoni arány     Szavazati jog',
         '                                        (%)                    (%)']
  for name,(n,p,v) in zip(m.NAMES,m.WITNESS):
   vals=f'{n:,}'.replace(',',' ')+' '+p.replace('.',',')+' '+v.replace('.',',')
   if name==m.NAMES[-1]:lines+=['MBH Bank Munkavállalói '+vals,'Résztulajdonosi Program Szervezet']
   else:lines.append(name+' '+vals)
  lines+=['Közvetett befolyással rendelkező személyek 2026. szeptember 30-án:']
  for actor,pct,holder in m.RELATIONS:lines.append(actor+' '+pct.replace('.',',')+' % '+holder)
  lines+=['A Kibocsátó tudomása szerint']
  return '\n'.join(lines)
 def parse(self,s=None):return m.parse_summary('MBH Bank Nyrt. LEI '+m.LEI,s or self.source())
 def test_exact(self):
  x=self.parse();self.assertEqual(len(x['reported_rows']),7)
  self.assertEqual(len(x['indirect_entity_relationships']),3);self.assertEqual(x['reported_rows'][0]['reported_shares'],80123046)
 def test_unknown_row(self):
  with self.assertRaises(ValueError):self.parse(self.source().replace('Közvetett befolyással','Extra Holder 12 000 000 3,00 3,00\nKözvetett befolyással'))
 def test_changed_observation(self):
  with self.assertRaises(ValueError):self.parse(self.source().replace('24,84','24,85'))
 def test_nonadditive_and_replay(self):
  f=dict(**self.parse(),record_id=m.SUMMARY,attachment_id='944231',source_url='https://example.test/metadata',attachment_url='https://example.test/attachment',issuer_registry_id=m.base.REG,reported_issuer_name=m.base.ISSUER,source_document_publication_date='2026-10-30',source_vintage_available_from='2026-12-25T00:00:00+00:00',retrieved_at='2026-12-25T00:00:00+00:00',document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='a'*64,raw_pdf_bytes=123,raw_metadata_sha256='b'*64,raw_metadata_bytes=456)
  with tempfile.TemporaryDirectory() as d,tempfile.TemporaryDirectory() as e:
   d,e=Path(d),Path(e);a=m.stage_summary(f,d);b=m.stage_summary(f,e);self.assertEqual(a,b)
   x=[json.loads(l) for l in (d/a['bundle']/'positions.jsonl').read_text().splitlines()]
   self.assertEqual(len(x),7)
   for r in x:
    for k in ['reported_isin','original_public_filing_date','latest_position_specific_amendment_date','trade_date','native_currency','market_value','ownership_denominator_shares','ultimate_parent_id']:self.assertIsNone(r[k])
    self.assertIn('withheld',r['aggregation_eligibility'])
if __name__=='__main__':unittest.main()

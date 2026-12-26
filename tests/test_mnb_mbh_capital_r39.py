import unittest, tempfile, pathlib, json
import stage_mnb_mbh_capital_r39 as a
import stage_mnb_mbh_annual_capital_r38 as base

def source(k):
 hu=k=='K176952/2026';g=a.GEOM[k]
 fmt=lambda n:f'{n:,}'.replace(',','.')
 label='„A” sorozatú törzsrészvény' if hu else 'Series „A” ordinary shares'
 nom,issued,total,eligible,per,votes,co,su,tt=a.WITNESS[k]
 rows=[[[label,'HU0000139761',fmt(nom),fmt(issued),fmt(total)],['Alaptőke nagysága' if hu else 'Amount of share capital','','','',fmt(total)]],[[label,fmt(issued),fmt(eligible),str(per),fmt(votes),f'({"Társasági szinten" if hu else "Company"}) {fmt(co)} ({"Leányvállalatok" if hu else "Subsidiaries"}) {fmt(su)}'],['ÖSSZESEN:' if hu else 'TOTAL',fmt(issued),fmt(eligible),'',fmt(votes),fmt(tt)]]]
 w=[]
 for tbl, x, y in zip(rows,(g['cap_x'],g['vote_x']),(g['cap_y'],g['vote_y'])):
  for rr,lo,hi in zip(tbl,y,y[1:]):
   for c,l,r in zip(rr,x,x[1:]):
    # Wrapped class labels and treasury paragraphs are physically separate
    # lines. Every ordinary line has distinct left-to-right word centers.
    if c==label:
     ts=c.split();lines=[' '.join(ts[:-1]),ts[-1]]
    elif c.startswith('('):
     import re
     m=re.fullmatch(r'(\([^)]*\)) ([\d.]+) (\([^)]*\)) ([\d.]+)',c)
     lines=list(m.groups())
    else:lines=[c]
    for i,line in enumerate(lines):
     ts=line.split()
     for j,t in enumerate(ts):
      w.append((l+(j+1)*(r-l)/(len(ts)+1),lo+(i+1)*(hi-lo)/(len(lines)+1),t))
 txt=('MBH Bank Nyrt. 2026. március 31-én 2026. március 31-én Névérték Kibocsátott Szavazati Saját részvények' if hu else 'MBH Bank Plc. 30 June 2026 30 June 2026 Nominal Issued Voting treasury')
 return w,txt
class Test(unittest.TestCase):
 def test_hu_and_en(self):
  for k,t in [('K176952/2026',180712),('K330407/2026',291077)]:
   w,s=source(k);x=a.facts(k,w,s);self.assertEqual(x['reported_total_treasury_shares'],t);self.assertEqual(x['reported_issued_shares'],322529625);self.assertEqual(x['reported_isin'],'HU0000139761');self.assertIsNone(x['net_voting_denominator_verified'])
 def test_date_reject(self):
  k='K176952/2026';w,s=source(k)
  with self.assertRaises(ValueError):a.facts(k,w,s.replace('március','április'))
 def test_missing_class_reject(self):
  k='K330407/2026';w,s=source(k)
  with self.assertRaises(ValueError):a.facts(k,[(x,y,t) for x,y,t in w if t!='HU0000139761'],s)
 def test_treasury_reject(self):
  k='K330407/2026';w,s=source(k)
  with self.assertRaises(ValueError):a.facts(k,[(x,y,'291.078' if t=='291.077' else t) for x,y,t in w],s)
 def test_duplicate_numeric_cell_reject(self):
  k='K176952/2026';w,s=source(k);w.extend([x for x in w if x[2]=='1.000'])
  with self.assertRaises(ValueError):a.facts(k,w,s)
 def test_numeric_parser_reject(self):
  for x in ('1.00','1 000','1,000','10 20','','12.'):
   with self.assertRaises(ValueError):a.number(x)
 def test_bbox_xml(self):
  x=b'<html><body><doc><page width="595.5" height="842"><word xMin="40" xMax="50" yMin="20" yMax="30">12.000</word></page></doc></body></html>'
  v=a.words(x);self.assertAlmostEqual(v[0][0],90.);self.assertEqual(v[0][1:],(50.,'12.000'))
 def test_geometry_diagnostic_strips_non_numeric(self):
  k='K176952/2026';w,s=source(k);w.append((400,650,'PRIVATE_PLACEHOLDER'));self.assertNotIn('PRIVATE_PLACEHOLDER',json.dumps(a.diagnostic(k,w)))
 def test_source_only_stage_and_replay(self):
  k='K330407/2026';w,s=source(k);aid,asof,pub,origin,rel,lang=base.SAMPLES[k]
  f=dict(record_id=k,attachment_id=aid,source_url=base.urls(k)[0],attachment_url=base.urls(k)[1],source_document_publication_date=pub,publication_display_local='2026.07.01. 12:00:00',publication_display_timezone=None,origin=origin,related_document_id=None,attachment_language=lang,reported_issuer_registry_id=base.REG,reported_issuer_name=base.ISSUER,actual_as_of_date=asof,original_report_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,raw_metadata_sha256='a'*64,raw_metadata_bytes=22172,raw_pdf_sha256=a.PRIOR[k]['pdf_sha256'],raw_pdf_bytes=a.PRIOR[k]['pdf_bytes'],retrieved_at='2026-12-25T23:59:00+00:00',source_vintage_available_from='2026-12-25T23:59:00+00:00',source_payload_kind='transformed_redacted_factual_extract',facts=a.facts(k,w,s))
  with tempfile.TemporaryDirectory() as td:
   p=pathlib.Path(td);item=base.stage(f,p/'staged');self.assertEqual(item['counts'],{'entities':0,'positions':0,'quarantined':1,'securities':1,'source_documents':1});base.replay(p,{'staged':[item]});self.assertEqual(item,base.stage(f,p/'staged'))
if __name__=='__main__':unittest.main()

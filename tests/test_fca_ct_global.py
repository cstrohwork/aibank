import unittest,tempfile
from pathlib import Path
from stage_fca_ct_global import *
class ParserTests(unittest.TestCase):
 def layout(self):
    def line(name,cat,sec,val,weight):
        return f'{name:<115}{cat:<35}{sec:<45}{val:>14,}  {weight:>6}'
    pages=[FUND]+['']*7
    for p in NAMES:
      for part in (0,1):
        if p=='Income' and part==0:pages.append('')
        rows=[f'At 31 May 2026   {p} Portfolio - percent of gross assets', f'of {p}',
          f'{"Investment":<115}{"Manager categorisation":<35}{"AIC sector":<45}{"Valuation £’000":>14}']
        cells=EXPECTED[p][:20] if part==0 else EXPECTED[p][20:]
        for i,c in enumerate(cells,1):
          rows.append(line(*c))
          if not part and i in (10,20):rows.append(line('Subtotal','','',*PAGE_SUBTOTALS[(p,part)][i//10-1]))
          if part and p=='Income' and i==10:rows.append(line('Subtotal','','',*PAGE_SUBTOTALS[(p,part)][0]))
        if part:
          for n,v in zip(('Total investments','Net current assets','Gross assets'),PAGE_SUBTOTALS[(p,part)][-3:]):rows.append(line(n,'','',*v))
        pages.append('\n'.join(rows))
    return '\f'.join(pages)
 def parse(self,layout=None):
    return parse_layout(layout or self.layout(),'a'*64,123,'2026-12-24T09:00:00+00:00')
 def test_positive_and_replay(self):
    f=self.parse()
    with tempfile.TemporaryDirectory() as td:
      a=stage(f,Path(td));self.assertEqual(a,stage(f,Path(td)))
      self.assertEqual(a['counts']['positions'],61)
 def test_missing_share_scope(self):
    with self.assertRaises(StageError):self.parse(self.layout().replace('of Income','wrong scope'))
 def test_amount(self):
    with self.assertRaises(StageError):self.parse(self.layout().replace('9,164','9,163'))
 def test_name(self):
    with self.assertRaises(StageError):self.parse(self.layout().replace('Invesco Global Equity Income Trust','unrelated name'))
 def test_no_lineage_inference(self):
    f=self.parse();f['original_public_filing_date']='2026-05-31'
    with self.assertRaises(StageError):verify(f)
if __name__=='__main__':unittest.main()

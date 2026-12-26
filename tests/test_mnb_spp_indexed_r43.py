import json,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_issuer_quarterly_scopes as m
from stage_mnb_spp_indexed_r43 import reviewed,main
from test_mnb_issuer_quarterly_scopes import spp
class Tests(unittest.TestCase):
 def test_embedded_hyphen_candidate(self):
  self.assertEqual(m.spp_text(spp().replace('Co-Investment','Co\x02Investment')),m.spp_text(spp()))
 def test_manual_receipt_not_raw_recovery(self):
  root=Path(__file__).resolve().parents[1]
  receipt=root/'CapitalSignal/source-handoffs/otp_q3_oam_r43_receipt.json'
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);r=main(receipt,p/'a');k=main(receipt,p/'b')
   self.assertEqual(r,k);self.assertFalse(r['raw_parser_recovered']);self.assertEqual(r['recovery_source_requests'],0)
   b=p/'a'/'staged'/r['staged']['bundle'];d=json.loads((b/'source_documents.jsonl').read_text())
   self.assertFalse(d['raw_pdf_table_parser_verified']);self.assertIn('transport_only',d['raw_hash_scope'])
   self.assertEqual(r['source_position_observations'],15);self.assertEqual(r['distinct_reported_holder_asof_groups'],5)
   self.assertEqual(len(list(b.iterdir())),7)
   for item in b.iterdir():self.assertEqual(item.read_bytes(),(p/'b'/'staged'/r['staged']['bundle']/item.name).read_bytes())
if __name__=='__main__':unittest.main()

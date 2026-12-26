"""Offline regression checks; pass retained ZIP via EAPF_RETAINED_ZIP."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
import verify_eapf_repeated_source_r60 as v

class EapfRepeatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ['EAPF_RETAINED_ZIP'])
        with zipfile.ZipFile(cls.path) as z:
            f=next(n for n in z.namelist() if n.endswith('/manifest.json'))
            cls.manifest=json.loads(z.read(f))
            cls.payload={n:z.read(f.rsplit('/',1)[0]+'/'+n) for n in cls.manifest['files']}
    def mutate(self,name,key,value, row=1306):
        p=self.payload.copy()
        records=[json.loads(x) for x in p[name].splitlines()]
        next(x for x in records if x.get('source_row')==row)[key]=value
        p[name]=(''.join(json.dumps(x)+'\n' for x in records)).encode()
        return p
    def test_exact_replay_and_pointer_counts(self):
        a=v.audit(self.path)
        self.assertEqual(a,v.audit(self.path))
        self.assertEqual((a['repeat_groups'],a['repeat_observations'],a['canonical_admission_count']),(23,46,0))
        self.assertEqual(a['duplicate_exact_quantity_value_weight_groups'],0)
        self.assertEqual(len({p['position_id'] for g in a['repeat_hold_pointers'] for p in g['row_pointers']}),46)
    def test_corrupted_zip_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'bad.zip';p.write_bytes(self.path.read_bytes()+b'x')
            with self.assertRaisesRegex(ValueError,'artifact pin'):
                v.audit(p)
    def test_payload_change_rejected(self):
        p=self.mutate('positions.jsonl','market_value','1')
        with self.assertRaisesRegex(ValueError,'payload digest'):
            v.verify_stage(p,self.manifest)
    def test_economic_mutation_rejected(self):
        p=self.mutate('positions.jsonl','market_value','1')
        with self.assertRaisesRegex(ValueError,'source field mismatch'):
            v.reconcile(p)
    def test_fabricated_date_rejected(self):
        p=self.mutate('positions.jsonl','original_public_filing_date','2026-06-30')
        with self.assertRaisesRegex(ValueError,'scope unsafe'):
            v.reconcile(p)
    def test_fabricated_manager_rejected(self):
        p=self.mutate('positions.jsonl','reported_manager_observation_id','manager:invented')
        with self.assertRaisesRegex(ValueError,'scope unsafe'):
            v.reconcile(p)
    def test_missing_repeat_hold_rejected(self):
        p=self.mutate('quarantine.jsonl','reasons',[])
        with self.assertRaisesRegex(ValueError,'repeat hold mismatch'):
            v.reconcile(p)
if __name__=='__main__':
    unittest.main()

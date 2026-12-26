import hashlib, importlib.util, json, sys, tempfile, unittest
from collections import defaultdict, Counter
from decimal import Decimal
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'scripts'/'verify_cnmv_native_r60.py'
if not p.is_file(): p=Path(__file__).with_name('verify_cnmv_native_r60.py')
spec=importlib.util.spec_from_file_location('cnmv',p); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class NativeTest(unittest.TestCase):
    def test_isins(self):
        for i in m.SCOPES: self.assertTrue(m.isin(i))
        self.assertFalse(m.isin('US0378331006'));self.assertFalse(m.isin(''))
    def test_grain_and_overlap(self):
        k=('FI','1','0'); manager=('SGIIC','1');i='US0378331005'; cl='ES0156322036'
        row={'source_portfolio_key':k,'reported_isin':i}
        reg={k:{'classes':[('0','class',cl)],'manager':manager}}
        nav={k:Decimal(0)};classes={cl:{k}};variants={manager:{('manager','group','name')}}
        funds={k[:2]:{k}};mgr_hold={(manager,i):{k}};fund_hold={(k[:2],i):{k}};dups={(k,i):1}
        def f():return m.reason(row,reg,nav,classes,variants,funds,mgr_hold,fund_hold,dups)
        self.assertEqual(f(),[])
        mgr_hold[(manager,i)].add(('FI','2','0'));self.assertEqual(f(),['manager_security_multiple_portfolios'])
        reg[k]['classes'].append(('1','other',cl)); self.assertIn('multiclass_or_missing_class',f())
        nav[k]=Decimal('1.01');self.assertIn('nav_residual_or_no_comparable_NAV',f())
        classes[cl].add(('FI','3','0'));self.assertIn('invalid_or_nonunique_holder_class',f())
        funds[k[:2]].add(('FI','1','1'));self.assertIn('fund_has_multiple_compartments',f())
        dups[(k,i)]=2;self.assertIn('duplicate_security_in_portfolio',f())
    def test_tamper_pin(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'x.zip';f.write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError,'archive pin'):m.verify(f)
    def test_retained_actual_pointer_receipt(self):
        import os
        if not os.environ.get('CNMV_R60_POINTERS'):self.skipTest('run with locally generated pointer path')
        data=Path(os.environ['CNMV_R60_POINTERS']).read_bytes(); r=json.loads(Path(os.environ['CNMV_R60_RECEIPT']).read_bytes())
        rows=[json.loads(x) for x in data.splitlines()]
        self.assertEqual(hashlib.sha256(data).hexdigest(),r['candidate_pointer_sha256'])
        self.assertEqual(len(rows),r['scope_counts']['source_native_single_class_portfolio_candidates'])
        self.assertEqual(len(rows),len({x['position_id'] for x in rows}))
        self.assertEqual(rows,sorted(rows,key=lambda x:x['position_id']))
        strict=b''.join(line+b'\n' for line,row in zip(data.splitlines(),rows) if not row['flags'])
        self.assertEqual(hashlib.sha256(strict).hexdigest(),r['strict_pointer_sha256'])
        self.assertEqual(sum(not x['flags'] for x in rows),r['strict_no_same_manager_security_overlap_rows'])
        self.assertTrue(all(x['canonical_eligible'] is False and m.isin(x['reported_security_isin']) and m.isin(x['sole_reported_holder_class_isin']) for x in rows))
        self.assertEqual({v:sum(x['reported_security_isin']==k for x in rows) for k,v in m.SCOPES.items()},r['four_issuer_pointer_counts'])
if __name__=='__main__':unittest.main()

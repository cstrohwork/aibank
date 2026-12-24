import pathlib, sys, tempfile, unittest, zipfile, json
from unittest.mock import patch
from functools import wraps
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import stage_cnmv_2025q4 as a
import test_cnmv_cis as fixture
MONTHS=['January','February','March','April','May','June','July','August','September','October','November','December']
INDEX=('<table id="ctl_ContentPrincipal_grdDescargas"><caption>Individual information files (2025)</caption>'+''.join('<a id="ctl_lnkZip" title="%s" href="https://www.cnmv.es/webservices/verdocumento/ver?e=%s">%s</a>'%(m,m,m) for m in MONTHS)+'</table>').encode()
LEGAL=b'<p>Faithfully without manipulating or altering content. Free of charge; before paying any subscription or price. Used to carry out calculations. Separate window.</p>'
URL='https://www.cnmv.es/webservices/verdocumento/ver?e=December'

@patch.object(a.time,'sleep',lambda _:None)
class TestQ4(unittest.TestCase):
    def capture(self,root,body):
        def fetch(url,p,limit):
            b={a.INDEX:INDEX,a.LEGAL:LEGAL,URL:body}[url];self.assertLessEqual(len(b),limit);p.write_bytes(b)
        return patch.object(a,'bounded_fetch',side_effect=fetch)
    def test_portfolio_and_replay(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);orig,_=fixture.CNMVTest().fixture(root)
            new=root/'q4.zip'
            with zipfile.ZipFile(orig) as z,zipfile.ZipFile(new,'w',compression=zipfile.ZIP_DEFLATED) as w:
                for n in z.namelist():w.writestr(n.replace('202606','202512'),z.read(n).replace(b'202606',b'202512'))
            with self.capture(root,new.read_bytes()) as call:
                r=a.run(root/'run');self.assertEqual(call.call_count,3)
            self.assertEqual(r['source_position_observations'],4)
            self.assertEqual(r['independent_raw_reconciliation']['distinct_source_keys'],4)
            self.assertEqual(r['verified_receipt']['portfolio_as_of_date'],'2025-12-31')
            b=root/'run'/'staged'/a.s.SOURCE/r['source_capture']['source_sha256']
            self.assertEqual(json.loads((b/'source_documents.jsonl').read_text())['source_index_url'],a.INDEX)
            with patch.object(a,'bounded_fetch',side_effect=AssertionError('unexpected transport')):
                self.assertEqual(a.run(root/'run'),r)
                (root/'run'/'capture'/'source.zip').write_bytes(b'corrupt')
                with self.assertRaises(AssertionError):a.run(root/'run')
    def test_monthly_not_positions(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);p=root/'m.zip'
            with zipfile.ZipFile(p,'w') as z:
                for n in ['FONDREGISTRO','FONDMENS']:
                    z.writestr(n+'_202512.xml','<X><FechaDatos>202512</FechaDatos><Entidad><Tipo>FI</Tipo><NumeroRegistro>1</NumeroRegistro><Compartimento><NumeroCompartimento>0</NumeroCompartimento></Compartimento></Entidad></X>')
            with self.capture(root,p.read_bytes()) as call:
                r=a.run(root/'run');self.assertEqual(call.call_count,3)
            self.assertEqual(r['source_grain_exclusion'],'monthly_registry_nav_metadata_not_positions')
            self.assertEqual(r['source_position_observations'],0)
            self.assertIsNone(r['position_denominator'])
            self.assertFalse((root/'run'/'staged').exists())
    def test_partial_and_bad_grain_no_repeat(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);p=root/'m.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('wrong.xml','<X/>')
            with self.capture(root,p.read_bytes()) as call:
                with self.assertRaises(a.s.StageError):a.run(root/'run')
                self.assertEqual(call.call_count,3)
            self.assertTrue((root/'run'/'capture'/'raw-checkpoint.json').exists())
            with patch.object(a,'bounded_fetch',side_effect=AssertionError('must not access source')):
                with self.assertRaises(a.s.StageError):a.run(root/'run')
if __name__=='__main__':unittest.main()

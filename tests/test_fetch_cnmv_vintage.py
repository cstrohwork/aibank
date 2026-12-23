import json,pathlib,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import fetch_cnmv_vintage as f
import test_cnmv_cis
INDEX=b'<table id="ctl_ContentPrincipal_grdDescargas"><caption>Individual information files (2026)</caption><a id="ctl_lnkZip" title="June" href="https://www.cnmv.es/webservices/verdocumento/ver?e=fixture">June</a></table>'
LEGAL=b'<p>Faithfully without manipulating or altering content. Free of charge; before paying any subscription or price. Used to carry out calculations. Separate window.</p>'
class FetchTests(unittest.TestCase):
    def test_legal_and_exact_host_gate(self):
        f.legal_gate(LEGAL)
        with self.assertRaises(AssertionError):f.legal_gate(b'private use only')
        with self.assertRaises(AssertionError):f.index_urls(INDEX.replace(b'www.cnmv.es',b'example.com'),'2026')
        with self.assertRaises(AssertionError):f.index_urls(INDEX,'2025')
    def test_bounded_capture_and_immutable_replay(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td); fixture,d=test_cnmv_cis.CNMVTest().fixture(root)
            def fetch(url,p,limit):
                data={f.INDEX:INDEX,f.LEGAL:LEGAL,d['source_url']:fixture.read_bytes()}[url]
                self.assertLessEqual(len(data),limit);p.write_bytes(data)
            with patch.object(f,'fetch',side_effect=fetch) as mocked:
                first=f.run('202606',root/'capture');self.assertEqual(mocked.call_count,3)
                self.assertEqual(first['expected_source_counts'],d['expected_source_counts'])
            with patch.object(f,'fetch',side_effect=AssertionError('unexpected network')):
                self.assertEqual(first,f.run('202606',root/'capture'))
                with self.assertRaises(AssertionError):f.run('202603',root/'capture')
                (root/'capture'/'source.zip').write_bytes(b'tampered')
                with self.assertRaises(AssertionError):f.run('202606',root/'capture')
if __name__=='__main__':unittest.main()

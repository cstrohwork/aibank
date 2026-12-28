import pathlib,sys,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_all_series_cross_cycle as r
import npx_series_scope_review as prior
class AllSeriesScopeTest(unittest.TestCase):
    def setUp(self):
        self.xml='<edgarSubmission><headerData><seriesClass><reportSeriesClass><rptIncludeAllSeriesFlag>true</rptIncludeAllSeriesFlag></reportSeriesClass></seriesClass></headerData><formData><seriesPage><seriesCount>1</seriesCount><seriesDetails><seriesReports><idOfSeries>S000000001</idOfSeries><nameOfSeries>Fund</nameOfSeries></seriesReports></seriesDetails></seriesPage></formData></edgarSubmission>'
    def test_no_class_allocation_or_disjoint_proof(self):
        root=ET.fromstring(self.xml);s=r.all_series_scope(root);self.assertIsNone(s['S000000001']['class_ids'])
        with self.assertRaises(ValueError):prior.series_scope(root)
    def test_reject_conflicting_or_missing_flag_and_summary(self):
        bad=[self.xml.replace('true','false'),self.xml.replace('</reportSeriesClass>','<rptSeriesClassInfo/></reportSeriesClass>'),self.xml.replace('<seriesCount>1','<seriesCount>2'),self.xml.replace('S000000001','invalid')]
        for x in bad:
            with self.assertRaises(ValueError):r.all_series_scope(ET.fromstring(x))
if __name__=='__main__':unittest.main()

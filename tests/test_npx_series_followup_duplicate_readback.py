import pathlib,sys,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from npx_series_followup_duplicate_readback import key
class LiteralRepeatTest(unittest.TestCase):
    def test_equal_literal_not_cross_series_or_direction(self):
        def node(series,how='FOR',shares='10'):
            return ET.fromstring(f'<proxyTable><issuerName>Example</issuerName><meetingDate>2026-01-01</meetingDate><voteSeries>{series}</voteSeries><voteRecord><howVoted>{how}</howVoted><sharesVoted>{shares}</sharesVoted></voteRecord></proxyTable>')
        self.assertEqual(key(node('S000000001')),key(node('S000000001')))
        for other in (node('S000000002'),node('S000000001','AGAINST'),node('S000000001','FOR','11')):
            self.assertNotEqual(key(node('S000000001')),key(other))
if __name__=='__main__':unittest.main()

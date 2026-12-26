import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from recover_nzsf_sph_r39 import parse_visible
B=b"<div>Date last SPH filing made</div><div>Issuer name</div><div>Percentage holding at date of filing</div><div>Exchange</div><div>2 November 2026</div><div><a href='https://www.nzx.com/ann/1'>Example Ltd</a></div><div>4.211</div><div>NZX Main Board</div><h2>In this section</h2>"
class Tests(unittest.TestCase):
 def test_divs(self):
  x=parse_visible(B,[("2026-11-02","Example Ltd","4.211","NZX Main Board")]);self.assertEqual(x[0]["linked_notice_url"],"https://www.nzx.com/ann/1")
 def test_mismatch(self):
  with self.assertRaises(ValueError):parse_visible(B,[("2026-11-02","Example Ltd","4.212","NZX Main Board")])
 def test_unexpected_additional_row(self):
  with self.assertRaises(ValueError):parse_visible(B.replace(b"In this section",b"More rows"),[("2026-11-02","Example Ltd","4.211","NZX Main Board")])

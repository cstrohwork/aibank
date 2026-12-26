import json, tempfile, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import stage_nzsf_sph_r39 as m

HEADER="<tr><th>Date last SPH filing made</th><th>Issuer name</th><th>Percentage holding at date of filing</th><th>Exchange</th></tr>"
def row(d="2 November 2026",name="Example Ltd",pct="4.211",url="https://www.nzx.com/announcement/1?token=private",exchange="NZX Main Board"):
    return f'<tr><td>{d}</td><td><a href="{url}">{name}</a></td><td>{pct}</td><td>{exchange}</td></tr>'
def page(rows): return ("<html><table>"+HEADER+rows+"</table></html>").encode()
class Tests(unittest.TestCase):
    def test_exact_fact_and_unfetched_signed_url(self):
        r=m.parse_rows(page(row()),1)[0]
        self.assertEqual(r["reported_last_sph_filing_date"],"2026-11-02")
        self.assertEqual(r["reported_holding_pct_at_filing"],"4.211")
        self.assertIsNone(r["linked_notice_url"])
        self.assertNotIn("private",str(r))
    def test_count_header_duplicate_rejected(self):
        for p in (page(row()),page(row()+row()),page(row(pct="unknown")+row())):
            with self.assertRaises(ValueError):m.parse_rows(p,2)
    def test_nonadditive_replay(self):
        with tempfile.TemporaryDirectory() as td:
            rows=m.parse_rows(page(row()),1)
            extract={"rows":rows,"retrieved_at":"2026-12-25T00:00:00Z","raw_page_sha256":"a"*64,"raw_page_bytes":100,
                     "license_page_sha256":"b"*64,"license_page_bytes":100}
            p=m.stage(extract,Path(td)); first=m.verify_bundle(p)
            self.assertEqual(m.stage(extract,Path(td)),p)
            q=json.loads((p/"positions.jsonl").read_text())
            self.assertIsNone(q["portfolio_as_of_date"])
            self.assertIsNone(q["original_public_filing_date"])
            self.assertIsNone(q["latest_position_specific_amendment_date"])
            self.assertIsNone(q["ownership_percentage"])
            self.assertIsNone(q["trade_date"])
            self.assertFalse(q["canonical_eligible"])
            self.assertEqual(q["reported_position_as_of_date"],"2026-11-02")
            self.assertEqual(first["counts"]["quarantined"],1)
    def test_license_fail_closed(self):
        with self.assertRaises(ValueError): m.verify_license(b"<p>copyright restricted</p>")
if __name__=="__main__":unittest.main()

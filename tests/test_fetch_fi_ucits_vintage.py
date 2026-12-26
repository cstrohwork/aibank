import pathlib,sys,tempfile,unittest,zipfile,io,subprocess,json,hashlib
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import fetch_fi_ucits_vintage as f

INDEX=b'<a href="/FondInnehavLista/download?filnamn=Fondinnehav_2025Q4_2026-10-14 08.12.zip">file</a>'
LICENSE=b'<p>FI\'s data may be freely processed and re-used without special permission or agreements.</p><p>State the source, FI and date.</p>'
def archive():
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        z.writestr("Fund_10_VPFO_2025Q4_2026-10-14 08.12.xml",
          """<VärdepappersfondInnehav xmlns="http://schemas.fi.se/publika/vardepappersfonder/20200331">
          <Rapportinformation><Kvartalsslut>2025-12-31</Kvartalsslut></Rapportinformation>
          <Fondinformation><FinansiellaInstrument><FinansielltInstrument/></FinansiellaInstrument></Fondinformation>
          </VärdepappersfondInnehav>""")
    return b.getvalue()

class FetchTests(unittest.TestCase):
    def test_index_and_licence(self):
        self.assertEqual(f.select_link(INDEX,"2025Q4"),("https://www.fi.se/FondInnehavLista/download?filnamn=Fondinnehav_2025Q4_2026-10-14%2008.12.zip","2026-10-14 08.12","2025-12-31"))
        self.assertRaises(ValueError,f.select_link,INDEX,"2026Q1")
        self.assertRaises(ValueError,f.select_link,INDEX.replace(b'/FondInnehavLista/',b'https://wrong.example/FondInnehavLista/'),"2025Q4")
        self.assertRaises(ValueError,f.select_link,INDEX+INDEX.replace(b"08.12",b"08.13"),"2025Q4")
        f.check_license(LICENSE)
        self.assertRaises(ValueError,f.check_license,b"<p>Paid restricted use</p>")
    def test_archive_redirect_and_nonzip_fail_closed(self):
        with patch.object(f.subprocess,"run",return_value=subprocess.CompletedProcess([],0,"302","")):
            with self.assertRaisesRegex(ValueError,"HTTP 302"):f.fetch_archive_once("https://www.fi.se/FondInnehavLista/download?filnamn=x.zip",100)
        with patch.object(f.subprocess,"run",return_value=subprocess.CompletedProcess([],22,"403","")):
            with self.assertRaisesRegex(ValueError,"HTTP 403"):f.fetch_archive_once("https://www.fi.se/FondInnehavLista/download?filnamn=x.zip",100)
    def test_immutable_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=pathlib.Path(tmp)/"capture"
            with patch.object(f,"fetch",side_effect=[INDEX,LICENSE,archive()]) as mock:
                a=f.acquire("2025Q4",out)
                self.assertEqual(mock.call_count,3)
            with patch.object(f,"fetch",side_effect=AssertionError("must not re-fetch")):
                self.assertEqual(a,f.acquire("2025Q4",out))
            self.assertEqual(a["expected_fund_files"],1)
            self.assertEqual(a["expected_instrument_rows"],1)
            (out/"license.html").write_bytes(b"altered")
            with self.assertRaises(ValueError):f.acquire("2025Q4",out)

    def test_rejected_archive_retained_for_offline_review(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("folder/",b"")
            z.writestr("folder/extra.xml",b"not parsed")
        raw=buf.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            out=pathlib.Path(tmp)/"capture"
            with patch.object(f,"fetch",side_effect=[INDEX,LICENSE,raw]) as mock:
                with self.assertRaisesRegex(ValueError,"unexpected FI member"):
                    f.acquire("2025Q4",out)
                self.assertEqual(mock.call_count,3)
            self.assertFalse((out/"descriptor.json").exists())
            self.assertEqual((out/"source.zip").read_bytes(),raw)
            info=json.loads((out/"failure.json").read_text())
            self.assertEqual(info["source_sha256"],hashlib.sha256(raw).hexdigest())
            self.assertEqual(info["verified_position_observations"],0)
            self.assertEqual(info["member_diagnostics"]["member_count"],2)
            self.assertEqual(info["member_diagnostics"]["rejected_member_count"],2)
            self.assertFalse(info["canonical_merge_performed"])
            with patch.object(f,"fetch",side_effect=AssertionError("must not re-fetch")):
                with self.assertRaisesRegex(ValueError,"no refetch"):
                    f.acquire("2025Q4",out)
                (out/"source.zip").write_bytes(b"corrupt")
                with self.assertRaisesRegex(ValueError,"checkpoint differs"):
                    f.acquire("2025Q4",out)

if __name__=="__main__":unittest.main()

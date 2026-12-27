import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_range_pack as pack
import npx_governance_read_model as read
import test_npx_governance_read_model as fixtures

class PackTest(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.ReadModelTest();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.path=self.case.root/"proposal-pack.bin"
    def test_multishard_range_pack_exact_query_and_corruption(self):
        m=pack.build(self.case.models,"proposals","security",self.path)
        expected=read.query(self.case.models,"proposals","2026-06-30",security="cusip:67066G104")
        self.assertEqual(pack.local_read(self.path,m,"2026-06-30","cusip:67066G104"),expected["rows"])
        self.assertEqual(m["rows"],2)
        page=m["groups"][0]["pages"][0]
        with self.path.open("rb") as f:
            f.seek(page["offset"]);frame=f.read(page["length"])
        with self.assertRaises(ValueError):pack.decode_frame(frame[:-1],page,"2026-06-30","cusip:67066G104","security_id")
        with self.assertRaises(ValueError):pack.decode_frame(frame,page,"2026-06-30","cusip:123456789","security_id")
        with self.path.open("ab") as f:f.write(b"x")
        with self.assertRaises(ValueError):pack.local_read(self.path,m,"2026-06-30","cusip:67066G104")
    def test_unsupported_primary_scope_held(self):
        with self.assertRaises(ValueError):pack.build(self.case.models,"classifications","topic",self.path)
        self.assertFalse(self.path.exists())
if __name__=="__main__":unittest.main()

import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_range_pack as pack
import npx_range_spool as spool
import test_npx_governance_read_model as fixtures

class SpoolTest(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.ReadModelTest();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.root=self.case.root;self.spools=self.root/"spools"
        self.pins={n:d["read_database_sha256"] for n,(_,d) in self.case.models.items()}
    def test_spooled_two_shards_exact_pack(self):
        for n,(path,d) in self.case.models.items():spool.stage(path,d,"proposals","security",self.spools)
        direct=self.root/"direct.bin";streamed=self.root/"streamed.bin"
        x=pack.build(self.case.models,"proposals","security",direct)
        y=spool.merge(self.spools,"proposals","security",streamed,list(self.pins),self.pins)
        self.assertEqual(x,y);self.assertEqual(direct.read_bytes(),streamed.read_bytes())
    def test_missing_corrupt_and_wrong_reader_fail_closed(self):
        paths=list(self.case.models.items())
        spool.stage(*paths[0][1],"proposals","security",self.spools)
        with self.assertRaises(ValueError):spool.merge(self.spools,"proposals","security",self.root/"missing.bin",list(self.pins),self.pins)
        spool.stage(*paths[1][1],"proposals","security",self.spools)
        wrong=dict(self.pins);wrong[paths[0][0]]="0"*64
        with self.assertRaises(ValueError):spool.merge(self.spools,"proposals","security",self.root/"wrong.bin",list(wrong),wrong)
        gz=next(self.spools.glob("*.gz"))
        with gz.open("ab") as f:f.write(b"x")
        with self.assertRaises(ValueError):spool.merge(self.spools,"proposals","security",self.root/"corrupt.bin",list(self.pins),self.pins)
if __name__=="__main__":unittest.main()

import json,pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_range_spool as spool
import npx_range_index as index
import npx_serving_pack_readback as readback
import test_npx_governance_read_model as fixtures

class ReadbackTest(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.ReadModelTest();self.case.setUp();self.addCleanup(self.case.doCleanups)
    def test_route_reconstructs_exact_sequences_and_index(self):
        root=self.case.root;spools=root/"spools";pins={n:d["read_database_sha256"] for n,(_,d) in self.case.models.items()}
        for n,(path,d) in self.case.models.items():spool.stage(path,d,"proposals","security",spools)
        data=root/"pack.bin";manifest=data.with_suffix(".json");directory=root/"directory.bin";rt=root/"root.json";receipts=root/"spool-receipts.json"
        m=spool.merge(spools,"proposals","security",data,list(pins),pins)
        index.build(data,manifest,directory,rt);readback.spool_receipts(spools,"proposals","security",list(pins),pins,receipts)
        r=readback.verify_route(data,manifest,directory,rt,receipts)
        self.assertEqual(r["rows"],m["rows"]);self.assertEqual(set(r["partition_row_sequence_pins"]),set(map(str,pins)))
        modified=json.loads(receipts.read_text());modified["entries"][0]["raw_sha256"]="0"*64
        bad=root/"bad.json";bad.write_text(json.dumps(modified))
        with self.assertRaisesRegex(ValueError,"source sequence digest mismatch"):
            readback.verify_route(data,manifest,directory,rt,bad)
        b=bytearray(directory.read_bytes());b[0]^=1;directory.write_bytes(b)
        with self.assertRaisesRegex(ValueError,"directory pack pin"):
            readback.verify_route(data,manifest,directory,rt,receipts)
if __name__=="__main__":unittest.main()

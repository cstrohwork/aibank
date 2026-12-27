import pathlib,sys,unittest,tempfile,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_serving_release as serving
class ServingReleaseTest(unittest.TestCase):
    def test_partial_reader_acceptance_fails_before_retrieval(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);receipt=root/"receipt.json";metadata=root/"assets.json"
            receipt.write_text(json.dumps({"release_tag":"npx-partition-candidate-123-1","partitions_verified":1,"per_partition_receipts":[{"partition":0}]}))
            metadata.write_text("{}")
            with self.assertRaisesRegex(ValueError,"full independently accepted"):
                serving.run(receipt,metadata,root/"out")
    def test_unapproved_tag_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);receipt=root/"receipt.json";metadata=root/"assets.json"
            receipt.write_text(json.dumps({"release_tag":"production"}));metadata.write_text("{}")
            with self.assertRaisesRegex(ValueError,"unapproved predecessor"):
                serving.run(receipt,metadata,root/"out")
if __name__=="__main__":unittest.main()

import pathlib,sys,unittest,tempfile,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_serving_release as serving
from unittest.mock import patch,Mock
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
    def test_search_stage_is_distinct_from_range_directory_path(self):
        # Tiny mocked transport and route builders exercise stage lifetimes
        # across all 64 partitions and the post-route search build.
        import gzip,hashlib
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);receipt=root/"receipt.json";metadata=root/"assets.json"
            tag="npx-partition-candidate-123-1";source="a"*40;archive="b"*40
            raw=b"tiny reader";pin=hashlib.sha256(raw).hexdigest();z=gzip.compress(raw,mtime=0)
            zp=hashlib.sha256(z).hexdigest();parts=[];assets=[];payload={}
            for n in range(64):
                stem=f"npx-read-p{n:02d}";m={"schema_version":2,"partition":n,"partition_count":64,"source_commit":source,"archive_commit":archive,"read_database_sha256":pin,"gzip_sha256":zp,"rows":{"proposal":0}}
                mb=json.dumps(m).encode();mp=hashlib.sha256(mb).hexdigest()
                parts.append({"partition":n,"source_commit":source,"archive_commit":archive,"reader_database_sha256":pin,"reader_manifest_sha256":mp,"reader_gzip_sha256":zp,"reader_counts":{"proposal":0}})
                for ext,b,h in ((".json",mb,mp),(".sqlite.gz",z,zp)):
                    name=stem+ext;payload[name]=b;assets.append({"name":name,"digest":"sha256:"+h,"browser_download_url":f"https://github.com/cstrohwork/aibank/releases/download/{tag}/{name}"})
            receipt.write_text(json.dumps({"release_tag":tag,"source_commit":source,"archive_commit":archive,"partitions_verified":64,"per_partition_receipts":parts}))
            metadata.write_text(json.dumps({"assets":assets}))
            stage=Mock()
            def retrieve(asset,path):path.write_bytes(payload[asset["name"]])
            def merge(spools,kind,scope,pack,parts,pins):
                pack.write_bytes(b"pack");pack.with_suffix(".json").write_bytes(b"manifest");return {"rows":0,"group_count":0}
            def index(pack,manifest,directory,root):
                directory.write_bytes(b"directory");root.write_bytes(b"root")
            def spool_receipts(spools,kind,scope,parts,pins,path):
                path.write_bytes(b"receipts");return {"rows":0}
            def search_build(handle,data,root,*args):
                self.assertIs(handle,stage)
                data.write_bytes(b"search");root.write_bytes(b"root");return {"rows":0}
            with patch.object(serving,"ROUTES",(("proposals","security"),)),patch.object(serving,"retrieve",side_effect=retrieve),patch.object(serving.search,"open_stage",return_value=stage),patch.object(serving.search,"stage") as stage_rows,patch.object(serving.search,"build",side_effect=search_build),patch.object(serving.s,"stage",return_value={"gzip_bytes":1,"rows":0}),patch.object(serving.s,"merge",side_effect=merge),patch.object(serving.i,"build",side_effect=index),patch.object(serving,"spool_receipts",side_effect=spool_receipts),patch("builtins.print"):
                result=serving.run(receipt,metadata,root/"out")
            self.assertEqual(stage_rows.call_count,64);stage.close.assert_called_once();self.assertEqual(result["partitions"],64)
if __name__=="__main__":unittest.main()

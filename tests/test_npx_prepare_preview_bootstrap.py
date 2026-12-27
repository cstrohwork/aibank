import json,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from npx_prepare_preview_bootstrap import build,sha,PREFIX,SUFFIX

class BootstrapGate(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.source=self.root/"assets";self.source.mkdir();self.candidate=self.root/"candidate";self.receipt=self.root/"receipt"
        self.roster=[]
        for i in range(14):
            for name in (f"npx-range-fixture-{i}.root.json",f"npx-range-fixture-{i}.bin",f"npx-range-fixture-{i}.directory.bin"):
                self.roster.append(name)
        self.roster+=["npx-search.bin","npx-search.root.json","serving-index.json"]
        self.pins=[]
        for n in self.roster:
            content=n.encode();self.pins.append({"name":n,"bytes":len(content),"sha256":sha(content)})
            if n in ("npx-search.bin","serving-index.json") or n.endswith(".root.json"):(self.source/n).write_bytes(content)
        self.tag="npx-serving-candidate-1-1"
        raw=(PREFIX+json.dumps({"releaseTag":self.tag,"assets":self.pins,"staticText":{}},separators=(",",":"))+SUFFIX).encode();self.candidate.write_bytes(raw)
        self.receipt.write_text(json.dumps({"bundle_bytes":len(raw),"bundle_sha256":sha(raw),"release_tag":self.tag}))
    def test_deterministic_roster(self):
        a,b=self.root/"a.mjs",self.root/"b.mjs"
        r=build(self.candidate,self.receipt,self.source,a);s=build(self.candidate,self.receipt,self.source,b)
        self.assertEqual(a.read_bytes(),b.read_bytes());self.assertEqual(r,s);self.assertEqual(len(r["embedded_assets"]),17)
        self.assertEqual(r["generated_module_sha256"],sha(a.read_bytes()))
        with self.assertRaises(FileExistsError):build(self.candidate,self.receipt,self.source,a)
    def test_wrong_candidate_and_wrong_asset(self):
        old=self.candidate.read_bytes();self.candidate.write_bytes(old+b" ")
        with self.assertRaisesRegex(ValueError,"gated candidate"):build(self.candidate,self.receipt,self.source,self.root/"bad")
        self.candidate.write_bytes(old);p=self.source/"npx-search.bin";b=p.read_bytes();p.write_bytes(bytes([b[0]^1])+b[1:])
        with self.assertRaisesRegex(ValueError,"metadata SHA"):build(self.candidate,self.receipt,self.source,self.root/"bad")
        p.write_bytes(b+b"x")
        with self.assertRaisesRegex(ValueError,"metadata size"):build(self.candidate,self.receipt,self.source,self.root/"bad")
        self.assertFalse((self.root/"bad").exists())
if __name__=="__main__":unittest.main()

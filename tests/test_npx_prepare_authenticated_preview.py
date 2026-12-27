import json,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import npx_prepare_authenticated_preview as preview
import npx_range_pack as pack

class PreviewGate(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.paths=[self.root/x for x in ("index.json","accepted.json","readback.json","browser.json")]
        source={"source_commit":"a"*40,"archive_commit":"b"*40};pins={str(n):("%064x"%n) for n in range(64)}
        self.accepted={**source,"release_tag":"npx-partition-candidate-1-1","partitions_verified":64,
            "per_partition_receipts":[{"partition":n,"reader_database_sha256":d} for n,d in enumerate(pins.values())],"annual_2026_issuer_probes":{"NVDA":2,"KDP":3}}
        self.paths[1].write_text(json.dumps(self.accepted))
        self.tag="npx-serving-candidate-2-1";self.routes=[];self.proofs=[]
        for kind,scope in sorted(preview.ROUTES):
            stem=f"npx-range-{kind}-{scope}";assets=[{"name":stem+s,"sha256":"c"*64,"bytes":1} for s in (".bin",".json",".directory.bin",".root.json",".spool-receipts.json")]
            self.routes.append({"kind":kind,"scope":scope,"rows":1,"group_count":1,"root_sha256":"c"*64,"assets":assets})
            self.proofs.append({"kind":kind,"scope":scope,"rows":1,"groups":1,"root_sha256":"c"*64,"asset_pins":{a["name"]:a for a in assets},"release_tag":self.tag,"partitions":list(range(64)),"partition_row_sequence_pins":{n:{"reader_sha256":v} for n,v in pins.items()}})
        search={"rows":1,"root_sha256":"e"*64,"assets":[{"name":"npx-search.bin","sha256":"d"*64,"bytes":1},{"name":"npx-search.root.json","sha256":"e"*64,"bytes":1}]}
        self.idx={**source,"schema":1,"partitions":64,"predecessor_release":self.accepted["release_tag"],"predecessor_receipt_sha256":pack.sha(self.paths[1]),"reader_pins":pins,"routes":self.routes,"search":search}
        self.paths[0].write_text(json.dumps(self.idx));h=pack.sha(self.paths[0])
        self.proof={**source,"release_tag":self.tag,"serving_index_sha256":h,"predecessor_receipt_sha256":pack.sha(self.paths[1]),"verified_routes":14,"route_proofs":self.proofs,"search":{"rows":1,"pack_sha256":"d"*64,"root_sha256":"e"*64}}
        self.browser={**source,"serving_index_sha256":h,"browser_errors":[],"mobile_no_overflow":True,"KDP_filtered_CSV_rows":3,"KDP_first_SEC_source":"https://www.sec.gov/Archives/x","search_probe_counts":{"nvidia":1,"keurig dr pepper":1},
            "queries":[{"args":{"kind":k,s:("cusip:67066G104" if s=="security" else "sample")},"observed_rows":2} for k,s in preview.ROUTES]+[{"args":{"kind":"proposals","security":"cusip:49271V100"},"observed_rows":3}]}
        self.write_proofs()
        self.static=self.root/"static";self.static.mkdir()
        for name in preview.FILES:(self.static/name).write_bytes(b"source\r\n")
        self.ident=[self.root/x for x in ("identity-browser.json","identity-scope.json","identity-original.json")]
        nv,kd="cusip:67066G104","cusip:49271V100";suspects=["cusip:57636Q104","cusip:88160R101"]
        originals=[{"security_id":k,"original_cusip":k[6:],"original_issuer":"NVIDIA CORPORATION","issuer_name":"NVIDIA CORPORATION","accession":"abc","ordinal":1,"source_raw_sha256":"f"*64} for k in suspects]
        groups=[{"security_id":k,"annual_proposals":2 if k==nv else 3 if k==kd else 100,"nvidia_label_rows":1,"nvidia_samples":[r for r in originals if r["security_id"]==k]} for k in [nv,kd,*suspects]]
        self.ident[1].write_text(json.dumps({**source,"serving_index_sha256":h,"groups":groups}))
        self.ident[2].write_text(json.dumps({"results":originals}))
        self.identity_browser={**source,"serving_index_sha256":h,"identity_scope_receipt_sha256":pack.sha(self.ident[1]),"identity_original_receipt_sha256":pack.sha(self.ident[2]),"static_sha256":{n:pack.sha(self.static/n) for n in preview.FILES},"search_distinct_ids":[nv,*suspects],"mixed_scope_rejected":True,"browser_errors":[],"mobile_no_overflow":True,"KDP_filtered_CSV_rows":3,
            "issuer_probes":{g["security_id"]:{"observed_rows":g["annual_proposals"],"page_csv_exact_cusip_rows":100,"discordant_source_ordinal_checked":g["security_id"] in suspects} for g in groups if g["security_id"]!=kd}}
        self.ident[0].write_text(json.dumps(self.identity_browser))
    def write_proofs(self):
        self.paths[2].write_text(json.dumps(self.proof));self.paths[3].write_text(json.dumps(self.browser))
    def test_exact_candidate_roster_and_static_bytes(self):
        target=self.root/"preview.mjs";r=preview.build(*self.paths,self.static,target,*self.ident)
        self.assertEqual(r["asset_count"],45);self.assertEqual(r["bundle_sha256"],pack.sha(target))
        self.assertIn('source\\r\\n',target.read_text())
        self.assertEqual(r["scope"],"Candidate bundle only; no deployment or security authorization")
        with self.assertRaises(FileExistsError):preview.build(*self.paths,self.static,target,*self.ident)
    def test_identity_static_mismatch_and_collapsed_cusip_fail_closed(self):
        (self.static/"research.js").write_text("changed")
        with self.assertRaisesRegex(ValueError,"exact identity Chromium"):preview.build(*self.paths,self.static,self.root/"bad",*self.ident)
        (self.static/"research.js").write_bytes(b"source\r\n")
        self.identity_browser["search_distinct_ids"]=["cusip:67066G104"]
        self.ident[0].write_text(json.dumps(self.identity_browser))
        with self.assertRaisesRegex(ValueError,"distinct security identity"):preview.build(*self.paths,self.static,self.root/"bad",*self.ident)
    def test_partial_or_wrong_proof_fails_closed(self):
        self.proof["verified_routes"]=13;self.write_proofs()
        with self.assertRaisesRegex(ValueError,"14"):preview.validated(*self.paths)
        self.proof["verified_routes"]=14;self.proofs[0]["rows"]=2;self.write_proofs()
        with self.assertRaisesRegex(ValueError,"route proof mismatch"):preview.validated(*self.paths)
    def test_browser_source_gate(self):
        self.browser["KDP_filtered_CSV_rows"]=2;self.write_proofs()
        with self.assertRaisesRegex(ValueError,"browser export"):preview.validated(*self.paths)
        self.browser["KDP_filtered_CSV_rows"]=3;self.browser["browser_errors"]=["oops"];self.write_proofs()
        with self.assertRaisesRegex(ValueError,"browser export"):preview.validated(*self.paths)
if __name__=="__main__":unittest.main()

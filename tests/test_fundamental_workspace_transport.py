"""Workspace integration: raw rollback and explicit gzip transport, no network."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import security_fundamentals_transport_probe as producer


class ProjectionTransportWorkspaceTests(unittest.TestCase):
    def test_exact_transport_and_raw_rollback(self):
        script = r"""
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url"), {webcrypto} = require("node:crypto");
const source = fs.readFileSync(process.argv[1], "utf8");
const cut = source.indexOf('for(const t of ["Financial Summary","Income Statement"');
assert(cut > 0);
// Consume actual bytes and indexes emitted by the Python review producer.
const path = require("node:path"), rawDir = process.argv[3], reviewDir = process.argv[4];
const base = JSON.parse(fs.readFileSync(path.join(rawDir,"manifest.json")));
const offline = JSON.parse(fs.readFileSync(path.join(reviewDir,"manifest.json")));
assert(!Object.hasOwn(offline,"transport_publication_status"));
// Rehearse the staging contract locally only; never persist an approval marker.
const compressed = {...offline,transport_publication_status:"approved"};
const cik = process.argv[5] || base.issuers[0].cik;
const entry = base.issuers.find(e=>e.cik===cik), transport = compressed.issuers.find(e=>e.cik===cik);
assert(entry && transport);
const replaceEntry = (manifest, replacement) => ({...manifest,issuers:manifest.issuers.map(e=>e.cik===cik?replacement:e)});
const raw = fs.readFileSync(path.join(rawDir,entry.file));
const packed = fs.readFileSync(path.join(reviewDir,transport.transport_file));
const value = JSON.parse(raw);
assert.equal(compressed.transport_status,"verified_gzip");
assert.deepEqual(compressed.generation,base.generation);
let fixture = base, payload = packed, headers = {"content-type":"application/gzip"}, requests = [];
const elements = new Map();
const document = {getElementById:id=>{if(!elements.has(id))elements.set(id,{});return elements.get(id)}};
const context = vm.createContext({document,crypto:webcrypto,TextDecoder,fetch:async url=>{
  requests.push(url);
  if(url.endsWith("/manifest.json"))return fixture===null?{status:404,ok:false}:{status:200,ok:true,json:async()=>fixture};
  if(url.endsWith("/"+entry.file))return new Response(raw);
  if(url.endsWith("/"+transport.transport_file))return new Response(payload,{headers});
  throw Error("Unexpected URL "+url);
}});
const moduleUrl = pathToFileURL(process.argv[2]).href;
const program = new vm.Script(source.slice(0,cut)+
  "\nglobalThis.testManifest=projectionManifest;globalThis.testLoad=loadProjection;globalThis.testIndex=workspaceIndex;globalThis.testInputs=issuerInputs;globalThis.resetManifest=()=>{manifestResolved=false;activeManifest=null};\n})();",
  {importModuleDynamically:async specifier=>{
    assert.equal(specifier,"./projection-transport.mjs");
    return import(moduleUrl);
  }});
program.runInContext(context);
async function verify(){
  fixture=base;
  assert.equal(JSON.stringify(await context.testLoad(cik)),JSON.stringify(value));
  assert(requests.at(-1).endsWith(entry.file));
  requests=[];
  fixture=compressed;
  assert.equal(JSON.stringify(await context.testLoad(cik)),JSON.stringify(value));
  assert(requests.at(-1).endsWith(transport.transport_file));
  assert(!requests.some(x=>x.endsWith("/"+entry.file)));
  for(const mutant of [
      offline,
      {...compressed,transport_publication_status:"denied"},
      {...base,transport_publication_status:"approved"},
      {...base,transport_schema_version:null},
      {...compressed,transport_publication_status:null},
      {...compressed,transport_status:"experimental_not_published"},
      {...compressed,transport_schema_version:2},
      {...compressed,transport_status:undefined}
  ]){
    fixture=mutant;requests=[];
    await assert.rejects(context.testLoad(cik),/Unsupported projection transport/);
    assert.equal(requests.length,1);
  }
  fixture=replaceEntry(base,{...entry,...transport});
  await assert.rejects(context.testManifest(),/Invalid projection issuer index/);
  for(const mutation of [{transport_file:"../wrong.gz"},{transport_bytes:0},{transport_sha256:"bad"},
                         {transport_encoding:"br"},{transport_bytes:4194305}]){
    fixture=replaceEntry(compressed,{...entry,...transport,...mutation});
    await assert.rejects(context.testManifest(),/Invalid projection issuer index/);
  }
  fixture=compressed;requests=[];payload=Buffer.from(packed);payload[10]^=1;
  await assert.rejects(context.testLoad(cik),/Compressed checksum mismatch/);
  assert.equal(requests.length,2);assert(requests.at(-1).endsWith(transport.transport_file));
  payload=packed;headers={"content-encoding":"gzip"};
  await assert.rejects(context.testLoad(cik),/Raw gzip HTTP response required/);
  headers={"content-type":"text/html"};requests=[];
  await assert.rejects(context.testLoad(cik),/Raw gzip HTTP MIME required/);
  assert.equal(requests.length,2);
  headers={};requests=[];
  await assert.rejects(context.testLoad(cik),/Raw gzip HTTP MIME required/);
  assert.equal(requests.length,2);
  headers={"content-type":"application/gzip"};fixture={...compressed,as_of:"1900-01-01"};
  await assert.rejects(context.testLoad(cik),/Projection identity mismatch/);
  // After a failed candidate, a retained raw manifest still loads unchanged.
  fixture=base;requests=[];
  assert.equal(JSON.stringify(await context.testLoad(cik)),JSON.stringify(value));
  assert(requests.at(-1).endsWith(entry.file));
  // Test the actual index and issuer selection path, not merely the decoder.
  let legacyCalls=0;
  const legacy=async()=>{legacyCalls++;return {cik,ready:true}};
  fixture=compressed;
  let [pi,li]=await context.testIndex(legacy);
  assert.equal(pi.status,"fulfilled");assert.equal(li.status,"skipped");
  let [pv,lv]=await context.testInputs(cik,legacy);
  assert.equal(pv.status,"fulfilled");assert.equal(lv.status,"skipped");
  assert.equal(legacyCalls,0);
  payload=Buffer.from(packed);payload[10]^=1;
  [pv,lv]=await context.testInputs(cik,legacy);
  assert.equal(pv.status,"rejected");assert.equal(lv.status,"skipped");
  assert.equal(legacyCalls,0);
  payload=packed;fixture=offline;
  await assert.rejects(context.testIndex(legacy),/Unsupported projection transport/);
  await assert.rejects(context.testInputs(cik,legacy),/Projection manifest not validated/);
  assert.equal(legacyCalls,0);
  // An explicit 404 permits only the pre-existing absent-index behavior.
  fixture=null;
  [pi,li]=await context.testIndex(legacy);
  assert.equal(pi.value,null);assert.equal(li.status,"fulfilled");
  [pv,lv]=await context.testInputs(cik,legacy);
  assert.equal(pv.value,null);assert.equal(lv.status,"fulfilled");
  assert.equal(legacyCalls,2);
  // A fresh raw incumbent/rollback session retains its original behavior.
  fixture=base;
  [pi,li]=await context.testIndex(legacy);
  assert.equal(li.status,"fulfilled");
  [pv,lv]=await context.testInputs(cik,legacy);
  assert.equal(pv.status,"fulfilled");assert.equal(lv.status,"fulfilled");
  assert.equal(legacyCalls,4);
  context.resetManifest();
}
// A real loopback HTTP origin exercises Fetch's automatic Content-Encoding
// behavior and raw gzip MIME delivery, not just constructed Response objects.
// Run only on the actual four-cache generation; no external host or SEC calls.
async function verifyHttp(){
  if(!process.argv[5])return;
  const http=require("node:http"), {performance}=require("node:perf_hooks");
  let current=compressed, body=packed, encoding=null, mime="application/gzip", gzipStatus=200, requests=[];
  const server=http.createServer((req,res)=>{
    requests.push(req.url);
    if(req.url.endsWith("/manifest.json")){
      res.setHeader("Content-Type","application/json");
      return res.end(JSON.stringify(current));
    }
    if(req.url.endsWith("/"+entry.file)){
      res.setHeader("Content-Type","application/json");
      return res.end(raw);
    }
    if(req.url.endsWith("/"+transport.transport_file)){
      if(gzipStatus!==200){res.statusCode=gzipStatus;return res.end("missing");}
      if(mime)res.setHeader("Content-Type",mime);
      if(encoding)res.setHeader("Content-Encoding",encoding);
      return res.end(body);
    }
    res.statusCode=404;res.end();
  });
  await new Promise((resolve,reject)=>{
    server.once("error",reject);server.listen(0,"127.0.0.1",resolve);
  });
  const origin="http://127.0.0.1:"+server.address().port+"/";
  const times={raw:[],gzip:[]};
  let responseHeaders;
  context.fetch=async (url,opts)=>{
    const result=await fetch(new URL(url,origin),{...opts,redirect:"error"});
    if(url.endsWith(".gz"))responseHeaders={
      type:result.headers.get("content-type"),encoding:result.headers.get("content-encoding")
    };
    return result;
  };
  try {
    for(const [format,manifest] of [["raw",base],["gzip",compressed]]){
      current=manifest;
      for(let i=0;i<3;i++){
        requests=[];const start=performance.now();
        assert.equal(JSON.stringify(await context.testLoad(cik)),JSON.stringify(value));
        times[format].push(performance.now()-start);
        assert.equal(requests.length,2);
        assert(requests[1].endsWith(format==="gzip"?transport.transport_file:entry.file));
        if(format==="gzip")assert.deepEqual(responseHeaders,{type:"application/gzip",encoding:null});
      }
    }
    // With HTTP Content-Encoding, Fetch automatically decodes the body.
    // The workspace must reject that representation, not retry legacy JSON.
    current=compressed;encoding="gzip";requests=[];
    await assert.rejects(context.testLoad(cik),/Raw gzip HTTP response required/);
    assert.equal(requests.length,2);
    assert(requests[1].endsWith(transport.transport_file));
    encoding=null;
    for(const invalidMime of ["text/html",null]){
      mime=invalidMime;requests=[];
      await assert.rejects(context.testLoad(cik),/Raw gzip HTTP MIME required/);
      assert.equal(requests.length,2);
      assert(requests[1].endsWith(transport.transport_file));
    }
    mime="application/gzip";
    current=offline;requests=[];
    await assert.rejects(context.testLoad(cik),/Unsupported projection transport/);
    assert.equal(requests.length,1);
    current=compressed;
    for(const invalid of [packed.subarray(0,packed.length-1),Buffer.concat([packed,Buffer.from([0])])]){
      body=invalid;requests=[];
      await assert.rejects(context.testLoad(cik),/Transport length/);
      assert.equal(requests.length,2);
      assert(requests[1].endsWith(transport.transport_file));
    }
    // A missing immutable object must not silently substitute the raw bundle
    // or a different generation. Verify real HTTP 404 and 410, not mock errors.
    body=packed;
    for(const status of [404,410]){
      gzipStatus=status;requests=[];
      await assert.rejects(context.testLoad(cik),/Raw gzip HTTP response required/);
      assert.equal(requests.length,2);
      assert(requests[1].endsWith(transport.transport_file));
    }
    gzipStatus=200;
    // Same-length corruption at the real HTTP origin must fail digest checking.
    body=Buffer.from(packed);body[10]^=1;requests=[];
    await assert.rejects(context.testLoad(cik),/Compressed checksum mismatch/);
    assert.equal(requests.length,2);
    assert(requests[1].endsWith(transport.transport_file));
    body=packed;
    // Independently select the retained raw manifest after failures.
    current=base;requests=[];
    assert.equal(JSON.stringify(await context.testLoad(cik)),JSON.stringify(value));
    assert.equal(requests.length,2);assert(requests[1].endsWith(entry.file));
    console.log("FUNDAMENTALS_LOOPBACK_HTTP_TRANSPORT "+JSON.stringify({
      cik,raw_ms:times.raw,gzip_ms:times.gzip,raw_bytes:raw.length,gzip_bytes:packed.length,
      publication_allowed:false,scope:"loopback HTTP workspace reads; not hosted production"
    }));
  }finally{
    server.closeAllConnections();
    await new Promise(resolve=>server.close(resolve));
  }
}
verify().then(verifyHttp).catch(e=>{console.error(e);process.exitCode=1});
"""
        # Synthetic statement-shaped payloads, not source-backed financial data.
        # Each independent issuer fixture exercises producer -> actual decoder
        # -> workspace, including failures and the unchanged raw rollback.
        for cik, ticker in (("0001045810", "NVDA"), ("0000320193", "AAPL"),
                            ("0001418135", "KDP"), ("0000064040", "SPGI")):
            with self.subTest(ticker=ticker), tempfile.TemporaryDirectory() as tmp:
                raw_dir = pathlib.Path(tmp) / "raw"
                raw_dir.mkdir()
                review = pathlib.Path(tmp) / "review"
                generation = {"sha256": "a" * 64, "source_revision": "b" * 40}
                as_of = "2026-12-26"
                views = {frequency: {"normalized": {"cik": cik,
                          "period_type": frequency, "as_of": as_of},
                          "summary": {"cik": cik}, "filed": []}
                         for frequency in ("annual", "quarterly")}
                raw = producer.encoded({"schema_version": 1, "issuer": {"cik": cik},
                    "as_of": as_of, "generation": generation, "views": views})
                digest = producer.sha(raw)
                name = cik + "-" + digest + ".json"
                (raw_dir / name).write_bytes(raw)
                index = producer.encoded({"schema_version": 1, "generation": generation,
                    "as_of": as_of, "selected_issuer_count": 1,
                    "issuers": [{"cik": cik, "ticker": ticker, "name": ticker,
                                 "file": name, "sha256": digest, "bytes": len(raw)}]})
                (raw_dir / "manifest.json").write_bytes(index)
                result = producer.materialize_review_generation(raw_dir, review,
                    expected_generation=generation["sha256"],
                    expected_raw_manifest_sha256=producer.sha(index))
                self.assertFalse(result["publication_allowed"])
                self.assertEqual(result["verified_roundtrips"], 1)
                subprocess.run(["node", "--experimental-vm-modules", "-e", script,
                    str(ROOT / "CapitalSignal/fundamentals/workspace.js"),
                    str(ROOT / "CapitalSignal/fundamentals/projection-transport.mjs"),
                    str(raw_dir), str(review)], check=True, timeout=25)
                self.assertEqual((raw_dir / "manifest.json").read_bytes(), index)
                self.assertEqual((raw_dir / name).read_bytes(), raw)

        # One actual four-issuer generation from the existing sparse-checkout
        # caches. No network or release. Exercise every selected entry of the
        # same index, rather than four independent synthetic singletons.
        import security_fundamentals_db as sf
        from security_fundamentals_projection import export_projection
        ciks = ("0001045810", "0000320193", "0001418135", "0000064040")
        price_dates = dict(zip(ciks, ("2026-01-23", "2025-09-26",
                                      "2025-12-31", "2025-12-31")))
        source = ROOT / "CapitalSignal/data/fundamentals"
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            inputs = root / "inputs"
            for kind, suffix in (("companyfacts", ".json.gz"),
                                 ("filed_statements", ".json")):
                (inputs / kind).mkdir(parents=True)
                for cik in ciks:
                    name = cik + suffix
                    shutil.copyfile(source / kind / name, inputs / kind / name)
            shutil.copyfile(source / "market_inputs.json", inputs / "market_inputs.json")
            revision = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
            snapshot = root / "snapshots"
            manifest = sf.publish_snapshot(inputs, snapshot, revision)
            self.assertEqual(manifest["counts"]["issuers"], 4)
            self.assertEqual(producer.sha((snapshot / manifest["database"]).read_bytes()),
                             manifest["sha256"])
            raw_dir, review = root / "raw", root / "review"
            export_projection(snapshot, raw_dir, ciks, "2026-12-26", price_dates)
            index = (raw_dir / "manifest.json").read_bytes()
            raw_manifest = json.loads(index)
            self.assertEqual({row["cik"] for row in raw_manifest["issuers"]}, set(ciks))
            result = producer.materialize_review_generation(
                raw_dir, review, expected_generation=manifest["sha256"],
                expected_raw_manifest_sha256=producer.sha(index))
            self.assertEqual(result["verified_roundtrips"], 4)
            self.assertFalse(result["publication_allowed"])
            for row in raw_manifest["issuers"]:
                cik = row["cik"]
                original = (raw_dir / row["file"]).read_bytes()
                value = json.loads(original)
                for frequency in ("annual", "quarterly"):
                    view = value["views"][frequency]
                    self.assertEqual(view["normalized"]["cik"], cik)
                    self.assertGreater(view["normalized"]["coverage"]["available"], 0)
                    self.assertEqual(len(view["filed"]), 3)
                    self.assertTrue(all(report["source_url"].startswith(
                        "https://www.sec.gov/Archives/edgar/data/") for report in view["filed"]))
                subprocess.run(["node", "--experimental-vm-modules", "-e", script,
                    str(ROOT / "CapitalSignal/fundamentals/workspace.js"),
                    str(ROOT / "CapitalSignal/fundamentals/projection-transport.mjs"),
                    str(raw_dir), str(review), cik], check=True, timeout=25)
                self.assertEqual((raw_dir / row["file"]).read_bytes(), original)
            self.assertEqual((raw_dir / "manifest.json").read_bytes(), index)
            print("FUNDAMENTALS_ACTUAL_WORKSPACE_TRANSPORT " + json.dumps({
                "source_revision": revision, "generation": manifest["sha256"],
                "issuer_count": 4, "raw_total_bytes": result["raw_total_bytes"],
                "review_total_bytes": result["review_total_bytes"],
                "verified_roundtrips": result["verified_roundtrips"],
                "publication_allowed": False,
                "scope": "four existing SEC cache issuers; offline workspace only"
            }, sort_keys=True), flush=True)


if __name__ == "__main__":
    unittest.main()

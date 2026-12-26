"""Workspace integration: raw rollback and explicit gzip transport, no network."""
import pathlib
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
const compressed = JSON.parse(fs.readFileSync(path.join(reviewDir,"manifest.json")));
const entry = base.issuers[0], transport = compressed.issuers[0], cik = entry.cik;
const raw = fs.readFileSync(path.join(rawDir,entry.file));
const packed = fs.readFileSync(path.join(reviewDir,transport.transport_file));
const value = JSON.parse(raw);
assert.equal(compressed.transport_status,"verified_gzip");
assert.deepEqual(compressed.generation,base.generation);
let fixture = base, payload = packed, headers = {}, requests = [];
const elements = new Map();
const document = {getElementById:id=>{if(!elements.has(id))elements.set(id,{});return elements.get(id)}};
const context = vm.createContext({document,crypto:webcrypto,TextDecoder,fetch:async url=>{
  requests.push(url);
  if(url.endsWith("/manifest.json"))return {status:200,ok:true,json:async()=>fixture};
  if(url.endsWith("/"+entry.file))return new Response(raw);
  if(url.endsWith("/"+transport.transport_file))return new Response(payload,{headers});
  throw Error("Unexpected URL "+url);
}});
const moduleUrl = pathToFileURL(process.argv[2]).href;
const program = new vm.Script(source.slice(0,cut)+
  "\nglobalThis.testManifest=projectionManifest;globalThis.testLoad=loadProjection;\n})();",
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
      {...compressed,transport_status:"experimental_not_published"},
      {...compressed,transport_schema_version:2},
      {...compressed,transport_status:undefined}
  ]){
    fixture=mutant;await assert.rejects(context.testManifest(),/Unsupported projection transport/);
  }
  fixture={...base,issuers:[{...entry,...transport}]};
  await assert.rejects(context.testManifest(),/Invalid projection issuer index/);
  for(const mutation of [{transport_file:"../wrong.gz"},{transport_bytes:0},{transport_sha256:"bad"},
                         {transport_encoding:"br"},{transport_bytes:4194305}]){
    fixture={...compressed,issuers:[{...entry,...transport,...mutation}]};
    await assert.rejects(context.testManifest(),/Invalid projection issuer index/);
  }
  fixture=compressed;requests=[];payload=Buffer.from(packed);payload[10]^=1;
  await assert.rejects(context.testLoad(cik),/Compressed checksum mismatch/);
  assert.equal(requests.length,2);assert(requests.at(-1).endsWith(transport.transport_file));
  payload=packed;headers={"content-encoding":"gzip"};
  await assert.rejects(context.testLoad(cik),/Raw gzip HTTP response required/);
  headers={};fixture={...compressed,as_of:"1900-01-01"};
  await assert.rejects(context.testLoad(cik),/Projection identity mismatch/);
  // After a failed candidate, a retained raw manifest still loads unchanged.
  fixture=base;requests=[];
  assert.equal(JSON.stringify(await context.testLoad(cik)),JSON.stringify(value));
  assert(requests.at(-1).endsWith(entry.file));
}
verify().catch(e=>{console.error(e);process.exitCode=1});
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


if __name__ == "__main__":
    unittest.main()

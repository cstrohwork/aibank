"""Workspace integration: raw rollback and explicit gzip transport, no network."""
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ProjectionTransportWorkspaceTests(unittest.TestCase):
    def test_exact_transport_and_raw_rollback(self):
        script = r"""
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url"), {createHash,webcrypto} = require("node:crypto");
const {gzipSync} = require("node:zlib");
const source = fs.readFileSync(process.argv[1], "utf8");
const cut = source.indexOf('for(const t of ["Financial Summary","Income Statement"');
assert(cut > 0);
const cik = "0000320193", as_of = "2026-12-26";
const generation = {sha256:"a".repeat(64),source_revision:"b".repeat(40)};
const view = frequency => ({normalized:{cik,period_type:frequency,as_of},summary:{cik},filed:[]});
const value = {schema_version:1,issuer:{cik},as_of,generation,views:{annual:view("annual"),quarterly:view("quarterly")}};
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const raw = Buffer.from(JSON.stringify(value)), packed = gzipSync(raw);
const entry = {cik,name:"Apple",ticker:"AAPL",sha256:hash(raw),bytes:raw.length,file:cik+"-"+hash(raw)+".json"};
const transport = {transport_file:entry.file+".gz",transport_bytes:packed.length,transport_sha256:hash(packed),transport_encoding:"gzip"};
const base = {schema_version:1,generation,as_of,selected_issuer_count:1,issuers:[entry]};
const compressed = {...base,transport_schema_version:1,transport_status:"verified_gzip",issuers:[{...entry,...transport}]};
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
        subprocess.run(["node","--experimental-vm-modules","-e",script,
                        str(ROOT / "CapitalSignal/fundamentals/workspace.js"),
                        str(ROOT / "CapitalSignal/fundamentals/projection-transport.mjs")],
                       check=True,timeout=25)


if __name__ == "__main__":
    unittest.main()

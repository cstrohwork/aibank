"""Independent read-only regression for missing issuer names in a pinned projection."""
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

class ProjectionWorkspaceTest(unittest.TestCase):
    def test_missing_name_does_not_disable_verified_projection(self):
        script = r"""
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const src = fs.readFileSync(process.argv[1], 'utf8');
const cut = src.indexOf('for(const t of ["Financial Summary","Income Statement"');
assert(cut > 0);
const sha = 'a'.repeat(64);
const entry = (cik,name,ticker) => ({cik,name,ticker,sha256:sha,file:cik+'-'+sha+'.json',bytes:20});
const valid = [entry('0000320193','Apple Inc.','AAPL'),entry('0000002230','','ADX')];
const manifest = issuers => ({schema_version:1,generation:{sha256:sha},issuers,selected_issuer_count:issuers.length});
let fixture=manifest(valid);
const elements=new Map();
const document={getElementById:id=>{if(!elements.has(id))elements.set(id,{});return elements.get(id)}};
const context=vm.createContext({document,fetch:async()=>({status:200,ok:true,json:async()=>fixture})});
vm.runInContext(src.slice(0,cut)+'\nglobalThis.testManifest=projectionManifest;globalThis.testIssuer=projectedIssuer;globalThis.testCoverage=coverage;\n})();',context);
async function verify(){
 const accepted=await context.testManifest();
 assert.equal(accepted.issuers.length,2);
 assert.equal(context.testIssuer(accepted.issuers[0]).name,'Apple Inc.');
 assert.equal(context.testIssuer(accepted.issuers[1]).name,'Issuer name unavailable (CIK 0000002230)');
 assert.equal(context.testIssuer(accepted.issuers[1]).ticker,'ADX');
 assert.equal(context.testIssuer(entry('0000002230','  ',null)).ticker,null);
 assert.equal(context.testIssuer(accepted.issuers[1]).published,true);
 for(const mutation of [{name:null},{cik:'wrong'},{sha256:'bad'},{file:'../other.json'},{bytes:0},{bytes:4194305},{ticker:42}]){
  fixture=manifest([valid[0],{...valid[1],...mutation}]);
  await assert.rejects(context.testManifest(),/Invalid projection issuer index/);
 }
 fixture=manifest([valid[0],valid[0]]); await assert.rejects(context.testManifest(),/Invalid projection issuer index/);
 fixture=manifest(valid); context.testCoverage(await context.testManifest());
 assert.match(elements.get('projectionStatus').textContent,/1 catalog entries lack reported issuer names; 1 of these have no supported normalized/);
 // Run actual committed manifest when available; no downloads or mutations.
 if(process.argv[2] && fs.existsSync(process.argv[2])) {
  fixture=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
  const real=await context.testManifest();
  for(const issuer of real.issuers.filter(x=>!x.name.trim())) assert.match(context.testIssuer(issuer).name,/Issuer name unavailable/);
  assert(real.issuers.length===real.selected_issuer_count);
 }
}
verify().catch(e=>{console.error(e);process.exitCode=1});
"""
        subprocess.run(["node","-e",script,str(ROOT / "CapitalSignal/fundamentals/workspace.js"),
                        str(ROOT / "CapitalSignal/data/fundamentals/read_projection/manifest.json")],
                       check=True, timeout=25)

if __name__ == "__main__":
    unittest.main()

"""Run the actual workspace manifest validator in Node without browser/network."""
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ProjectionWorkspaceTest(unittest.TestCase):
    def test_missing_name_does_not_disable_verified_projection(self):
        script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const src = fs.readFileSync(process.argv[1], 'utf8');
const tail = 'for(const t of ["Financial Summary","Income Statement"';
const cut = src.indexOf(tail);
assert(cut > 0, 'workspace initialization marker moved');
const sha = 'a'.repeat(64);
const entry = (cik,name,ticker) => ({cik,name,ticker,sha256:sha,file:cik+'-'+sha+'.json',bytes:20});
const valid = [entry('0000320193','Apple Inc.','AAPL'), entry('0000002230','','ADX')];
let fixture;
const context = vm.createContext({document:{getElementById:()=>({})},
    fetch:async()=>({status:200,ok:true,json:async()=>fixture})});
vm.runInContext(src.slice(0,cut)+'\nglobalThis.testManifest=projectionManifest;globalThis.testIssuer=projectedIssuer;globalThis.testSearch=searchIssuers;\n})();',context);
function manifest(issuers){return {schema_version:1,generation:{sha256:sha},issuers,selected_issuer_count:issuers.length}}
async function verify(){
    // The live merged index had 260 exact ticker rows lost behind substring matches.
    const distractors=Array.from({length:25},(_,i)=>({ticker:'AB'+i,cik:String(i).padStart(10,'0'),name:'Other issuer B'}));
    const target={ticker:'B',cik:'0000756894',name:'Exact issuer'};
    const nameOnly={ticker:'Z',cik:'0000123456',name:'B issuer'};
    const ranked=context.testSearch([...distractors,nameOnly,target],' b ');
    assert.equal(ranked.length,12);
    assert.equal(ranked[0].cik,target.cik);
    assert.equal(context.testSearch([...distractors,target],target.cik)[0].cik,target.cik);
    assert.equal(context.testSearch([...distractors,target],'nonexistent').length,0);
    assert.equal(context.testSearch([{ticker:'AAPL',cik:'0000320193',name:'Apple'},target],'')[0].ticker,'AAPL');
    fixture=manifest(valid);
    const accepted=await context.testManifest();
    assert.equal(accepted.issuers.length,2);
    assert.equal(context.testIssuer(accepted.issuers[0]).name,'Apple Inc.');
    assert.equal(context.testIssuer(accepted.issuers[1]).name,'Issuer name unavailable (CIK 0000002230)');
    assert.equal(context.testIssuer(accepted.issuers[1]).ticker,'ADX');
    assert.equal(context.testIssuer(entry('0000002230','  ',null)).ticker,'0000002230');
    for(const mutation of [{name:null},{cik:'wrong'},{sha256:'bad'},{file:'../other.json'},{bytes:0},{ticker:42}]){
        fixture=manifest([valid[0],{...valid[1],...mutation}]);
        await assert.rejects(context.testManifest(),/Invalid projection issuer index/);
    }
    fixture=manifest([valid[0],valid[0]]);
    await assert.rejects(context.testManifest(),/Invalid projection issuer index/);
}
verify().catch(e=>{console.error(e);process.exitCode=1});
"""
        subprocess.run(["node", "-e", script, str(ROOT / "CapitalSignal/fundamentals/workspace.js")],
                       check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()

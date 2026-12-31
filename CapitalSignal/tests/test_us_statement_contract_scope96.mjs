// Run with the independently retained private Scope95 pack and raw projection ZIP.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync, readdirSync, writeFileSync, mkdirSync} from "node:fs";
import {join,resolve} from "node:path";
import {execFileSync} from "node:child_process";
import {bindStatements} from "../scripts/us_statement_contract_scope96.mjs";

const [root,archive,fixtures] = process.argv.slice(2);
assert(root && archive,"provide Scope95 directory and retained projection ZIP");
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const trust = {
  receipt:"ae71cadcf3ebdfb5efb0544fc347157438c68e912aaefef09a1c4df092ee3837",
  generation:{
    sha256:"d09129748c9a0c5446905a2060f80cc7a537df7b2463becdfa4012d2bca719de",
    manifest_sha256:"8d32574fe91a7771a5e61fc5640a7f5a32256adc497d93477426065816b212be",
    source_revision:"663e4a09e5136c855905bc39899a6c43604364a2"
  },
  projection:"b9284e23dc3b9fa234ae281fcf427959a508fbbb6618cf24f99712a3679965a5"
};
assert.equal(sha(readFileSync(archive)),trust.projection);
const files = new Map(readdirSync(root).sort().map(k=>[k,readFileSync(join(root,k))]));
const read = name => JSON.parse(files.get(name));
const begin = performance.now();
const contract = await bindStatements(files,trust);
const bound = performance.now();
assert.equal(contract.approved,false);
const totals = {statement_only:0,deny_vintage:0,deny_held:0,deny_absent:0};
const panels = [], sources = new Set(), raw = new Map();
let paths=0, originalNumericsDenied=0, deniedExports=0, substitutions=0;
const mutations = [], denials = [];
for (const {cik,frequency,end,paths:count} of read("receipt.json").views) {
  const panel = contract.panel(cik,frequency);
  assert.equal(panel.cells.length,count);
  assert.equal(panel.end,end);
  assert.equal(panel.exportable,false);
  for (const k of ["filed","metrics","valuation","forward"]) assert.equal(panel[k],null);
  if (cik==="0000320193" && frequency==="quarterly") {
    assert.equal(panel.end,"2026-06-27");
    assert.equal(panel.periods.indexOf(panel.end),1);
  }
  const name=cik+".json";
  if (!raw.has(cik)) {
    const hash = read(name).source_sha256;
    const body = execFileSync("unzip",["-p",resolve(archive),cik+"-"+hash+".json"]);
    assert.equal(sha(body),hash);
    raw.set(cik,JSON.parse(body));
    mutations.push([name,body]);
  }
  const v=raw.get(cik).views[frequency];
  assert.equal(v.filed.length,3);
  const graft=read(name);
  graft.views[frequency].filed=v.filed;
  mutations.push([name,Buffer.from(JSON.stringify(graft))]);
  for (const cell of panel.cells) {
    const {key,path,status,value} = cell;
    assert.equal(contract.statement(key,path),cell);
    assert.equal(key[0],cik);
    assert.equal(key[1],frequency);
    assert(Object.isFrozen(cell) && Object.isFrozen(cell.sources));
    assert.equal(cell.exportable,false);
    deniedExports++;
    const original=path.reduce((obj,k)=>obj[k],v);
    if (status==="statement_only") {
      assert.equal(value,path[0]==="statement_history"?original[0]:original.value);
      assert(cell.sources.length>0);
      for (const ref of cell.sources) {
        assert(ref.filed<=contract.cutoff && ref.accession);
        sources.add(ref.id);
      }
      if (cell.corroboration) sources.add(cell.corroboration.id);
    } else {
      assert.equal(value,null);
      assert(cell.reason && cell.sources.length===0);
      if (original!==null) originalNumericsDenied++;
      assert.equal(original===null,status==="deny_absent");
      assert.throws(()=>{cell.value=1;},TypeError);
    }
    totals[status]++;
    paths++;
  }
  panels.push(panel);
}
assert.equal(paths,4004);
assert.deepEqual(totals,{statement_only:2884,deny_vintage:28,deny_held:50,deny_absent:1042});
assert.equal(originalNumericsDenied,78);
assert.equal(sources.size,1818);
const metrics = {held:0,independent_grant_required:0};
for (const c of read("controls.json")) {
  const result = contract.metric(c.key);
  denials.push(result);
  assert.equal(result.value,null);
  assert.equal(result.exportable,false);
  assert.equal(result.reason,c.layer==="metrics"?"separate_metric_grant_required":c.reason);
  metrics[c.layer==="metrics"?"independent_grant_required":"held"]++;
  assert.throws(()=>contract.metric(c.key.slice(0,4)));
  assert.throws(()=>contract.metric([...c.key.slice(0,6),"different_version"]));
}
assert.deepEqual(metrics,{held:310,independent_grant_required:298});
const checked = performance.now();
for (const c of read("forward_holds.json")) {
  assert.equal(contract.unavailable(c).value,null);
}
for (const m of read("market_holds.json")) {
  for (const key of m.denied_keys) assert.equal(contract.metric(key).value,null);
}
const first = panels[0].cells[0];
assert.throws(()=>contract.statement(first.key,["filed",0]));
assert.throws(()=>contract.statement(first.key,["__proto__"]));
assert.throws(()=>contract.statement(first.key,first.path.map(String)));
assert.throws(()=>contract.panel(64040,"annual"));
assert.throws(()=>contract.panel("0000064040","ttm"));
assert.throws(()=>panels[0].cells.reverse(),TypeError);
for (const k of Object.keys(trust.generation)) {
  await assert.rejects(bindStatements(files,{...trust,generation:{...trust.generation,[k]:"stale"}}));
}
for (const k of ["receipt","projection"]) {
  await assert.rejects(bindStatements(files,{...trust,[k]:"stale"}));
}
await assert.rejects(bindStatements([...files,...files],trust));
for (const [name,b] of files) {
  const missing=new Map(files);
  missing.delete(name);
  await assert.rejects(bindStatements(missing,trust));
  const flipped=Buffer.from(b);
  flipped[Math.floor(b.length/2)]^=1;
  mutations.push([name,flipped]);
}
for (const [name,b] of mutations) {
  await assert.rejects(bindStatements(new Map(files).set(name,b),trust));
  substitutions++;
}
// An untrusted writer cannot replace a verified buffer while Web Crypto yields.
const changing = new Map(files);
const bad=Buffer.from(files.get("0000064040.json"));
changing.set("0000064040.json",bad);
const binding=bindStatements(changing,trust);
bad.fill(0);
assert.deepEqual((await binding).panel("0000064040","annual"),panels[0]);
const summary={version:contract.schema,parent:"fe5f62b76264a3325115dff52e3b3c408c382870",
  ...trust,views:panels.length,paths,totals,originalNumericsDenied,deniedExports,
  sources:sources.size,metrics,missingRejected:files.size,substitutions,
  panelDigest:sha(JSON.stringify(panels)),metricDenialDigest:sha(JSON.stringify(denials)),admitted:0,approved:false};
// Optional exact offline test vectors for the release owner's implementation.
// These contain no grants. Never feed them back as trusted input to the adapter.
if (fixtures) {
  mkdirSync(fixtures,{mode:0o700});
  for (const [name,objects] of [["expected-panels",panels],["expected-denials",denials]]) {
    writeFileSync(join(fixtures,name+".json"),JSON.stringify(objects),{flag:"wx",mode:0o600});
  }
}
console.error("Offline milliseconds",JSON.stringify({bind:bound-begin,readAndCompare:checked-bound}));
console.log(JSON.stringify(summary));

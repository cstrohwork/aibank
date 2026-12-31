// Node 24, private Scope95 directory and optional NEW private output directory.
// Positive selections exist in memory only and exercise the mechanics without grants.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync,readdirSync,mkdirSync,writeFileSync} from "node:fs";
import {join} from "node:path";
import {prepareStatements} from "../scripts/us_statement_policy_scope98.mjs";
import {prepareReview} from "../scripts/us_statement_redaction_scope97.mjs";
import {bindStatements} from "../scripts/us_statement_contract_scope96.mjs";

const [root,out] = process.argv.slice(2);
assert(root,"provide the retained Scope95 directory");
const sha = b => createHash("sha256").update(b).digest("hex");
const encode = x => Buffer.from(JSON.stringify(x)+"\n");
const trust = {
  receipt:"ae71cadcf3ebdfb5efb0544fc347157438c68e912aaefef09a1c4df092ee3837",
  generation:{
    sha256:"d09129748c9a0c5446905a2060f80cc7a537df7b2463becdfa4012d2bca719de",
    manifest_sha256:"8d32574fe91a7771a5e61fc5640a7f5a32256adc497d93477426065816b212be",
    source_revision:"663e4a09e5136c855905bc39899a6c43604364a2"
  },
  projection:"b9284e23dc3b9fa234ae281fcf427959a508fbbb6618cf24f99712a3679965a5"
};
const entries = new Map(readdirSync(root).sort().map(n=>[n,readFileSync(join(root,n))]));
const read = name => JSON.parse(entries.get(name));
const t = performance.now();
const review = await prepareStatements(entries,trust);
const elapsed = performance.now()-t;
const empty = review.empty(), inventory = review.inventory();
assert.deepEqual(empty,encode({schema:"cs227-statement-slice-98.1",panels:[]}));
const ledger = JSON.parse(inventory);
const contract = await bindStatements(entries,trust);
const cells = new Map(), stats = {}, panels = [];
const pathId = ({key,path}) => JSON.stringify([key,path]);
for (const v of read("receipt.json").views) {
  const panel = contract.panel(v.cik,v.frequency);
  panels.push(panel);
  for (const cell of panel.cells) {
    assert(!cells.has(pathId(cell)));
    cells.set(pathId(cell),cell);
  }
}
assert.equal(cells.size,4004);
assert.equal(ledger.length,cells.size);
assert.equal(new Set(ledger.map(pathId)).size,cells.size);
const prior = await prepareReview(entries,trust);
const priorSha = sha(prior.inventory());
assert.equal(priorSha,"8e3ce0ad97fd34554f50b267653a74eda5fb8021f7af7a1f1b18eb09d946f522");
const old = new Map(JSON.parse(prior.inventory()).map(x=>[pathId(x),x]));
const available = [], forbidden = [], perPath = new Map(), proof = [];
const methods = {}, derived = {}, originals = new Map(), sources = read("sources.json");
const decisions = new Map(read("paths.json").map(x=>[pathId(x),x]));
function count(o,k) { o[k]=(o[k]??0)+1; }
function checkAmount(c,id) {
  const [cik,freq,end,metric] = c.key;
  if (!originals.has(cik)) originals.set(cik,read(cik+".json").views);
  const v = originals.get(cik)[freq];
  const item = c.path.reduce((obj,k)=>obj[k],v);
  const ids = decisions.get(pathId(c)).source_ids;
  const facts = ids.map(k=>sources[k]);
  if (Array.isArray(item)) {
    const [amount,unit,start,method,indices] = item;
    assert.equal(c.path[0],"statement_history");
    assert.equal(v.statement_history.periods[c.path.at(-1)],end);
    assert.deepEqual([amount,unit,start,method],[c.value,c.unit,c.start,c.method]);
    assert.deepEqual(indices.map(i=>v.statement_history.sources[i]),
      facts.map(f=>[f.accession,f.filed,f.form,f.taxonomy,f.tag,f.start_date,f.end_date,
        f.value,f.unit,null]));
  } else {
    assert.deepEqual(item.inputs??[item],facts);
    assert.deepEqual([item.value,item.unit,item.start_date,item.end_date],[c.value,c.unit,c.start,end]);
  }
  const [a,b] = facts;
  assert.equal(a.end_date,end);
  for (const f of facts) {
    assert.deepEqual([f.cik,f.metric,f.unit],[cik,metric,c.unit]);
    assert(f.filed>=f.end_date && f.filed<=contract.cutoff);
  }
  if (b) {
    assert.equal(c.method,"cumulative_difference");
    assert.equal(BigInt(a.value)-BigInt(b.value),BigInt(c.value));
    assert.equal(a.start_date,b.start_date);
    assert.equal(Date.parse(c.start)-Date.parse(b.end_date),86400000);
  } else {
    assert.deepEqual([a.value,a.start_date],[c.value,c.start]);
  }
  count(methods,c.method);
  proof.push({id,method:c.method,source_ids:ids,amount_sha256:sha(encode([c.value,c.unit,c.start,end]))});
}
for (const entry of ledger) {
  const c = cells.get(pathId(entry));
  const previous = old.get(pathId(entry));
  if (c.status==="statement_only" && c.path.includes("derived")) {
    assert.equal(entry.status,"deny_derived");
    assert.equal(entry.reason,"separate_metric_review_required");
    assert.equal(entry.id,null);
    assert(previous.id);
    forbidden.push(previous.id);
    count(derived,c.path[0]);
    count(stats,entry.status);
    continue;
  }
  assert.deepEqual(entry,previous);
  assert.equal(c.status,entry.status);
  assert.equal(c.exportable,false);
  assert.equal(c.reason??null,entry.reason);
  stats[c.status]=(stats[c.status]??0)+1;
  if (c.status==="statement_only") {
    assert.match(entry.id,/^[a-f0-9]{64}$/);
    checkAmount(c,entry.id);
    available.push(entry);
    perPath.set(pathId(entry),entry.id);
  } else {
    assert.equal(c.value,null);
    assert.equal(entry.id,null);
  }
}
assert.deepEqual(derived,{summary:58,statement_history:454});
assert.deepEqual(methods,{reported:2171,reported_discrete:50,cumulative_difference:151});
assert.equal(new Set(forbidden).size,512);
assert.deepEqual(stats,{statement_only:2372,deny_derived:512,deny_held:50,deny_vintage:28,deny_absent:1042});
assert.equal(read("metrics.json").filter(x=>Number.isFinite(x.value)).length,298);
assert.equal(read("exclusions.json").length,310);
assert.equal(read("forward_holds.json").filter(x=>x.value===null).length,84);
const denied = new Set(read("exclusions.json").map(x=>JSON.stringify(x.key)));
const market = new Set(read("market_holds.json").flatMap(x=>x.denied_keys).map(k=>JSON.stringify(k)));
assert.equal(market.size,56);
for (const key of market) assert(denied.has(key));

// Independent structural projection from bound Scope96. Check every scalar and
// citation and compare canonical bytes, including absent branches and panel ends.
const context = {audience:"private-test-only",release:sha("test vector only")};
const request = {schema:"cs227-selection-98.1",...context,inventory:sha(inventory)};
function exercise(rows) {
  const cells = rows.map(x=>x.id).sort();
  const selection = encode({...request,cells});
  const pins = {...context,inventory:request.inventory,selection:sha(selection)};
  const body = review.preview(selection,pins);
  const keys = new Set(rows.map(pathId));
  const expected = [];
  function cite({id,...ref}) {
    assert(id && !("value" in ref));
    assert.deepEqual(Object.keys(ref),["accession","filed","form","taxonomy","tag",
      "start_date","end_date","unit","source_url"]);
    return ref;
  }
  for (const {cik,frequency,end,history_end,cells} of panels) {
    const reduced = cells.filter(c=>keys.has(pathId(c))).map(c=>{
      const {status,exportable,sources,corroboration,...row} = c;
      assert.equal(status,"statement_only");
      const projection = {...row,sources:sources.map(cite),corroboration:corroboration&&cite(corroboration)};
      const fingerprint = sha(encode({schema:"cs227-statement-slice-97.1",receipt:trust.receipt,
        header:{cik,frequency,end,history_end},row:projection}));
      assert.equal(perPath.get(pathId(c)),fingerprint);
      return projection;
    });
    if (reduced.length) expected.push({cik,frequency,end,history_end,cells:reduced});
  }
  assert.deepEqual(body,encode({schema:"cs227-statement-slice-98.1",...context,panels:expected}));
  assert.equal(expected.flatMap(x=>x.cells).length,rows.length);
  pins.artifact=sha(body);
  assert.equal(review.verify(selection,body,pins),pins.artifact);
  return {selection,body,pins};
}
const all = exercise(available);
const aapl = JSON.parse(all.body).panels.find(p=>p.cik==="0000320193" && p.frequency==="quarterly");
assert.equal(aapl.end,"2026-06-27");
assert.equal(aapl.history_end,"2026-09-26");
const {selection,body,pins} = exercise([available[0]]);
exercise(available.filter((_,i)=>i%7===0));
const first = available[0].id, second = available[1].id;
let rejected = 0;
function deny(fn) {
  assert.throws(fn);
  rejected++;
}
// Even when every external test pin matches a complete forbidden body, reject
// before serialization. Reconstruct the former shape only in memory as a witness.
function forbiddenCase(ids) {
  const cells = ids.slice().sort();
  const previous = encode({...request,schema:"cs227-selection-97.1",inventory:priorSha,cells});
  const previousBody = prior.preview(previous,{...context,selection:sha(previous)});
  const wouldBe = encode({...JSON.parse(previousBody),schema:"cs227-statement-slice-98.1"});
  const raw = encode({...request,cells});
  const exact = {...pins,selection:sha(raw),artifact:sha(wouldBe)};
  assert.throws(()=>review.preview(raw,exact),/statement policy/);
  assert.throws(()=>review.verify(raw,wouldBe,exact),/statement policy/);
  rejected+=2;
}
forbiddenCase(forbidden);
forbiddenCase([first,...forbidden]);
for (const id of forbidden) {
  for (const ids of [[id],[first,id].sort()]) {
    const raw=encode({...request,cells:ids});
    assert.throws(()=>review.preview(raw,{...pins,selection:sha(raw)}),/statement policy/);
    rejected++;
  }
}
const stale = encode({...request,schema:"cs227-selection-97.1",inventory:priorSha,cells:[first]});
deny(()=>review.preview(stale,{...pins,selection:sha(stale)}));
for (const delta of [{inventory:priorSha},{audience:"wrong"},{release:sha("old")},{selection:sha("other")},
    {artifact:sha("changed")},{artifact:null}]) {
  deny(()=>review.verify(selection,body,{...pins,...delta}));
}
deny(()=>review.preview(selection));
deny(()=>review.preview());
for (const bad of [[],[first,first],[null],[first,sha("held")],[[first]],
    [first,second].sort().reverse(),[ledger.find(x=>!x.id).key]]) {
  const raw=encode({...request,cells:bad});
  deny(()=>review.preview(raw,{...pins,selection:sha(raw)}));
}
for (const bytes of [encode({...request,cells:[first],approved:true}),
    encode({...request,cells:[first],inventory:sha("old")}),
    Buffer.from(selection.toString().replace("{",'{"cells":[],')),
    Buffer.concat([selection,Buffer.from(" ")]),encode({...request,cells:[first],schema:"old"})]) {
  deny(()=>review.preview(bytes,{...pins,selection:sha(bytes)}));
}
for (const bytes of [all.body,empty,inventory,body.subarray(1),...entries.values()]) {
  deny(()=>review.verify(selection,bytes,{...pins,artifact:sha(bytes)}));
}
for (const mutate of [
  c=>c.path.push(0),c=>c.value++,c=>c.sources[0].value=1,c=>c.sources[0].id=first,
  c=>c.key[0]="0000000000",c=>c.sources[0].source_url="",
  c=>c.exportable=true,c=>c.corroboration=c.sources[0],c=>c.raw=null
]) {
  const changed=JSON.parse(body);
  mutate(changed.panels[0].cells[0]);
  const raw=encode(changed);
  deny(()=>review.verify(selection,raw,{...pins,artifact:sha(raw)}));
}
const swapped = new Map(entries);
swapped.set("metrics.json",empty);
await assert.rejects(prepareReview(swapped,trust),/unbound/);
await assert.rejects(prepareReview(entries,{...trust,projection:sha("old")}),/untrusted/);
review.inventory().fill(0);
assert.deepEqual(review.inventory(),inventory);
const proofs = encode(proof);
if (out) {
  mkdirSync(out,{mode:0o700});
  for (const [name,data] of [["reconciliation.json",proofs],["inventory.json",inventory],["empty.json",empty]]) {
    writeFileSync(join(out,name),data,{flag:"wx",mode:0o600});
  }
}
const summary = {version:"cs227-statement-policy-98.1",input:trust,panels:panels.length,
  decisions:ledger.length,stats,methods,derived,priorSha,proof_sha256:sha(proofs),inventory_sha256:sha(inventory),empty_sha256:sha(empty),
  empty_bytes:empty.length,metric_keys_excluded:608,forward_excluded:84,
  negative_checks:rejected+2,admitted:0,export_grants:0,approved:false};
console.error("PASS",process.version,"prepare_ms",elapsed.toFixed(3),"negative_checks",rejected+2);
process.stdout.write(JSON.stringify(summary,null,2)+"\n");

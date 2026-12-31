// All positive selections are ephemeral controls. Never save their hashes as trust.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync,readdirSync,mkdirSync,writeFileSync} from "node:fs";
import {join} from "node:path";
import {prepareMetrics} from "../scripts/us_metric_selection_scope101.mjs";
import {prepareStatements} from "../scripts/us_statement_policy_scope98.mjs";

const [root,dir,out] = process.argv.slice(2);
const sha = b => createHash("sha256").update(b).digest("hex");
const encode = x => Buffer.from(JSON.stringify(x)+"\n");
const read = path => new Map(readdirSync(path).sort().map(n=>[n,readFileSync(join(path,n))]));
const pack = read(root), data = read(dir);
const policyBytes = readFileSync(new URL("../validation/2026-12-31-us-statement-policy-scope98.json",import.meta.url));
const policy = sha(policyBytes);
const {input,inventory_sha256:history} = JSON.parse(policyBytes);
const trust = {input,policy,dependencies:sha(data.get("receipt.json"))};
const begin = performance.now();
const gate = await prepareMetrics(pack,data,trust);
const bytes = gate.inventory();
const elapsed = performance.now()-begin;
const inventory = sha(bytes);
const ledger = JSON.parse(bytes);
const statements = await prepareStatements(pack,input);
const decisions = JSON.parse(data.get("decisions.json"));
const values = JSON.parse(data.get("review.json"));
const deps = JSON.parse(data.get("dependencies.json"));
const paths = JSON.parse(statements.inventory()).filter(x=>x.id);
const groups = new Map(), held = [], totals = {}, refs = new Set();
let edges = 0;
for (const [i,d] of decisions.entries()) {
  const r = ledger[i], cik = d.key[0];
  assert.deepEqual(r.key,d.key);
  assert.equal(r.reason,d.reason);
  const counts = totals[cik] ??= {review:0,held:0};
  if (d.reason) {
    assert.equal(r.id,null);
    assert.deepEqual(r.statements,[]);
    held.push(d);
    counts.held++;
    continue;
  }
  assert.ok(r.id);
  const v = values[d.slot];
  assert.deepEqual(r.statements,v.input_ids.map(id=>deps[id].statement_id));
  for (const id of r.statements) refs.add(id);
  edges += r.statements.length;
  if (!groups.has(cik)) groups.set(cik,[]);
  groups.get(cik).push({...r,v});
  counts.review++;
}
assert.deepEqual([ledger.length,held.length,groups.size,edges,refs.size],[608,316,4,782,186]);
const audience = "offline_control",release = sha(Buffer.from("unit fixture only"));
let negatives = 0, positives = 0;
function reject(f,why) {assert.throws(f,why); negatives++;}
function subset(cik,metrics,cells) {
  const chosen = encode({schema:"cs227-selection-98.1",audience,release,inventory:history,cells});
  const body = statements.preview(chosen,{audience,release,inventory:history,selection:sha(chosen)});
  const context = {cik,audience,release,inventory,statementSelection:sha(chosen),statementBody:sha(body)};
  const selected = encode({schema:"cs227-metric-selection-101.1",...context,metrics});
  const pins = {...context,metricSelection:sha(selected)};
  return {chosen,body,selected,pins};
}
const invoke = ({chosen,body,selected,pins})=>gate.preview(chosen,body,selected,pins);
function positive(cik,rows) {
  const sorted = [...rows].sort((a,b)=>a.id<b.id?-1:1);
  const cells = [...new Set(rows.flatMap(r=>r.statements))].sort();
  const ctx = subset(cik,sorted.map(r=>r.id),cells);
  const {chosen,body,selected,pins} = ctx;
  const output = invoke(ctx);
  const expected = encode({schema:"cs227-metric-slice-101.1",...pins,
    rows:sorted.map(({v,key,statements})=>({key,start_date:v.start_date,currency:v.currency,
      unit:v.unit,value:v.value,basis:v.basis,method:v.method,statements}))});
  assert.deepEqual(output,expected);
  const metricBody = sha(expected);
  assert.equal(gate.verify(chosen,body,selected,output,{...pins,metricBody}),metricBody);
  positives++;
  return {...ctx,output,cells};
}
for (const [cik,rows] of groups) {
  const ctx = positive(cik,rows);
  const {chosen,body,selected,pins,output,cells} = ctx;
  const ids = rows.map(x=>x.id).sort();
  for (const r of rows) positive(cik,[r]);
  for (const missing of cells) {
    reject(()=>invoke(subset(cik,ids,cells.filter(x=>x!==missing))),/dependency set/);
  }
  reject(()=>invoke(subset(cik,[ids[0]],cells)),/dependency set/);
  for (const metrics of [[ids[0],ids[0]],ids.toReversed(),[],[...groups].find(([k])=>k!==cik)[1].map(x=>x.id)]) {
    reject(()=>invoke(subset(cik,metrics,cells)),/metric policy/);
  }
  for (const d of held.filter(d=>d.key[0]===cik)) {
    reject(()=>invoke(subset(cik,[d.prior_sha256],cells)),/metric policy/);
  }
  for (const k of Object.keys(pins)) {
    reject(()=>invoke({...ctx,pins:{...pins,[k]:"invalid"}}));
  }
  // A statement alias with identical amounts and semantic key cannot stand in
  // for the reviewed history cell, even under fresh byte-consistent controls.
  const byKey = new Map(paths.filter(x=>cells.includes(x.id)).map(x=>[JSON.stringify(x.key),x.id]));
  const aliases = paths.filter(x=>byKey.has(JSON.stringify(x.key)) && !cells.includes(x.id));
  assert.ok(aliases.length);
  for (const alias of aliases) {
    const prior = byKey.get(JSON.stringify(alias.key));
    const replaced = cells.map(id=>id===prior ? alias.id : id).sort();
    reject(()=>invoke(subset(cik,ids,replaced)),/dependency set/);
  }
  for (const override of [{audience:"other"},{release:sha(body)}]) {
    reject(()=>invoke({...ctx,pins:{...pins,...override}}),/context/);
  }
  const changed = Buffer.from(output);
  changed[changed.length-2] ^= 1;
  reject(()=>gate.verify(chosen,body,selected,changed,{...pins,metricBody:sha(output)}),/metric artifact/);
  const appended = b => Buffer.concat([b,Buffer.from(" ")]);
  reject(()=>invoke({...ctx,body:appended(body)}),/artifact/);
  reject(()=>invoke({...ctx,selected:appended(selected),pins:{...pins,metricSelection:sha(appended(selected))}}),
    /canonical/);
  reject(()=>gate.verify(chosen,body,selected,output,pins),/artifact/);
  reject(()=>gate.verify(chosen,body,selected,appended(output),{...pins,metricBody:sha(appended(output))}),/artifact/);
}
for (const [name,buf] of data) {
  const bad = new Map(data);
  bad.set(name,buf.subarray(1));
  await assert.rejects(prepareMetrics(pack,bad,trust),/digest/);
  negatives++;
}
await assert.rejects(prepareMetrics(pack,[...data,...data],trust),/duplicate/);
await assert.rejects(prepareMetrics(pack,data,{...trust,dependencies:policy}),/trust/);
negatives+=2;
assert.deepEqual(gate.inventory(),bytes);
if (out) {
  mkdirSync(out,{mode:0o700});
  writeFileSync(join(out,"inventory.json"),bytes,{flag:"wx",mode:0o600});
}
console.error("inventory build ms",elapsed.toFixed(3));
process.stdout.write(encode({version:"cs227-metric-selection-101.1",trust,inventory,keys:ledger.length,
  totals,review:values.length,held:held.length,distinct_history:refs.size,edges,
  positive_controls:positives,negative_controls:negatives,approved:false,admitted:0,exports:0}));

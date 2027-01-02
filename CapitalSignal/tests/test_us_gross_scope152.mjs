// node CapitalSignal/tests/test_us_gross_scope152.mjs MAIN SCOPE151_CENSUS PRIOR_TREE CURRENT_TREE VIEW_TREE NEW_DIR
// Trees are plain git ls-tree <revision>:CapitalSignal/data/fundamentals/<directory>
// output. Use companyfacts for prior/current and read_projection for current.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import fs from "node:fs";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {prepare,match,parseTree} from "../scripts/us_gross_scope152.mjs";
const [root,source,prior,current,views,dest]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");
const io={sha,read:p=>fs.readFileSync(join(root,p)),unpack:b=>gunzipSync(b)};
const bytes=fs.readFileSync(source),lists=[prior,current,views].map(x=>fs.readFileSync(x,"utf8"));
const start=performance.now(),p=prepare(io,bytes,lists),elapsed_ms=performance.now()-start;
const rows=p.issuers.flatMap(x=>x.metrics),clean=p.issuers.filter(x=>x.metrics.every(r=>!r.reason));
const counts=a=>Object.fromEntries(Object.entries(Object.groupBy(a,x=>x.reason??"numeric")).map(([k,v])=>[k,v.length]));
const windows=p.issuers.flatMap(b=>b.windows),obs=windows.flatMap(w=>w.observations);
const line=x=>JSON.stringify(x)+"\n",census=line(p),packet=clean.map(line).join("");

assert.deepEqual([p.drift.files,p.drift.changed.length,p.drift.unchanged],[5891,796,5095]);
assert.deepEqual(p.drift.pilots.map(x=>x[1]),["4cfab3476dd953b53aa00ec9050032070f0199dd",
  "4a6c19479418e2f41d21ecf93266650f3d6c620b","3d9b441010bcfe89c5c775d766e8329fc0539101",
  "3141185784e3e271b5dc2c9883eec93195d97690"]);
assert.equal(sha(line(p.drift)),"9380027e46296ca0db5372c111e1200eb520f1fb8ccd717339a4d9196635cc90");
assert.throws(()=>parseTree(lists[1].split("\n").slice(0,300).join("\n"),p.drift.trees[1]),/tree digest/);
assert.throws(()=>parseTree(lists[0]+lists[0],p.drift.trees[0]),/tree entry/);
assert.throws(()=>prepare(io,bytes.subarray(1),lists),/parent pins/);
assert.throws(()=>prepare({...io,read:()=>Buffer.alloc(0)},bytes,lists),/cache digest/);
assert.equal(new Set(rows.map(x=>JSON.stringify(x.key))).size,2904);
assert.equal(rows.length,2904);
assert.equal(clean.length,37);
assert.deepEqual(counts(rows),{numeric:1728,missing_gross:1012,competing_gross:132,
  ytd_reconciliation:28,duration_mismatch:4});
assert.deepEqual(counts(windows),{numeric:79,missing_gross:46,competing_gross:6,ytd_reconciliation:1});
assert.equal(obs.filter(x=>x.gross && x.cost).length,177);
const rounded=v=>Number(v.toFixed(12));
let checks=0;
for(const b of p.issuers){
  const c=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz")));
  for(const x of Object.values(b.evidence)){
    const r=c.fields[x.cache_metric][x.cache_ordinal-1];
    assert.deepEqual([x.cik,x.accession,x.start_date,x.end_date,x.value,x.unit,x.filed,x.tag,x.taxonomy,x.form],
      [b.cik,r.accn,r.start,r.end,r.val,"USD",r.filed,r.tag,r.taxonomy,r.form]);
    assert(x.filed<=p.catalog.vintage);
    checks++;
  }
  const amount=id=>b.evidence[id].value;
  for(const w of b.windows){
    if(w.reason){
      assert(w.parts.every(x=>x.amount===null));
      assert.equal(w.amount,null);
      continue;
    }
    for(const o of w.observations){
      const g=b.evidence[o.gross],r=b.evidence[o.revenue];
      assert.deepEqual([g.start,g.end,g.filed,g.accn,g.form,g.tag],[r.start,r.end,r.filed,r.accn,r.form,"GrossProfit"]);
      if(o.cost)assert.equal(g.val+amount(o.cost),r.val);
    }
    assert.equal(w.parts.reduce((s,x)=>s+x.amount,0),w.amount);
    assert.equal(w.parts.filter(x=>x.derived).length,1);
    for(const x of w.parts){
      assert.equal(x.amount,amount(x.gross_ids[0])-(x.derived?amount(x.gross_ids[1]):0));
      assert.equal(x.revenue,amount(x.revenue_ids[0])-(x.derived?amount(x.revenue_ids[1]):0));
    }
  }
  for(const r of b.metrics){
    assert(r.input_ids.every(id=>r.validation_ids.includes(id)));
    assert(!r.exportable && r.value===null);
    if(r.reason){
      assert.equal(r.review_value,null);
      assert.equal(r.last_input_filed_on,null);
      continue;
    }
    const axis=r.period_type==="ttm"?b.windows:b.windows.flatMap(w=>w.parts);
    const [x,y]=r.slots.map(j=>axis[j]);
    assert(!x.reason && !y?.reason);
    assert.equal(x.end,r.end_date);
    assert.equal(r.last_input_filed_on,r.input_ids.map(id=>b.evidence[id].filed).sort().at(-1));
    if(r.metric==="gross_profit"){
      if(y)assert(y.amount>0 && x.amount>=0);
      assert.equal(r.review_value,y?rounded(x.amount/y.amount-1):x.amount);
    }else{
      assert(x.revenue>0 && (!y||y.revenue>0));
      assert.equal(r.review_value,rounded(y?100*(x.amount/x.revenue-y.amount/y.revenue):x.amount/x.revenue));
    }
  }
}
const elf=p.issuers.find(b=>b.cik==="0001600033");
assert.deepEqual(elf.windows.map(w=>w.amount),[1443012000,973743000]);
assert.equal(elf.windows[0].parts[2].amount,326453000);
const o=elf.windows[0].observations[0],ref=elf.evidence[o.revenue],g=elf.evidence[o.gross];
const bind=series=>match(series,ref,"GrossProfit").reason;
assert.equal(bind([g,g]),"duplicate");
for(const change of [{unit:"EUR"},{tag:"CostOfRevenue"},{start:"2025-04-02"},{accn:"0000000001-26-000001"}])
  assert.equal(bind([{...g,...change}]),"missing");
const changed={...g,accn:"0000000001-26-000001",val:g.val+1};
assert.equal(bind([g,changed]),"competing");
assert.equal(bind([g,{...changed,filed:"2026-12-24"}]),null);
const exception=p.issuers.find(x=>x.cik==="0001786431"),w=exception.windows[0];
assert.equal(w.reason,"ytd_reconciliation");
const values=Object.fromEntries(w.observations.map(o=>[o.label,exception.evidence[o.gross].val]));
assert.equal(values.current_ytd-values.quarter_0-values.quarter_1-values.quarter_2,1000000);
assert.equal(sha(census),"ca5761f95cc7791782234b6ba8dfccfcf3cf14d041bded989f972bf0e58a4472");
assert.equal(sha(packet),"b6ee17ff4b28c90502b1d59c5e6f2653f5dd50eb0b234d85620e75d1b8d26250");
fs.mkdirSync(dest,{mode:0o700});
function save(name,data){
  const path=join(dest,name);
  fs.writeFileSync(path,data,{flag:"wx",mode:0o600});
  assert.equal(sha(fs.readFileSync(path)),sha(data));
  return [Buffer.byteLength(data),sha(data)];
}
console.log(JSON.stringify({elapsed_ms,checks,counts:counts(rows),clean:clean.length,
  census:save("census.json",census),review:save("review.jsonl",packet),drift:save("drift.json",line(p.drift))}));

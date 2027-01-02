// node CapitalSignal/tests/test_us_earnings_scope153.mjs MAIN SCOPE152_CENSUS REYN_BULLETS NEW_DIR
// REYN_BULLETS = the three "- https://www.sec.gov/" lines from #84/8309378593, LF including final LF.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import fs from "node:fs";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {prepare,select} from "../scripts/us_earnings_scope153.mjs";
const [root,source,receipt,dest]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");
const io={sha,read:p=>fs.readFileSync(join(root,p)),unpack:b=>gunzipSync(b)};
const bytes=fs.readFileSync(source),body=fs.readFileSync(receipt);
const start=performance.now(),p=prepare(io,bytes,body),elapsed_ms=performance.now()-start;
const rows=p.issuers.flatMap(x=>x.metrics),clean=p.issuers.filter(x=>x.metrics.every(r=>!r.reason));
const counts=a=>Object.fromEntries(Object.entries(Object.groupBy(a,x=>x.reason??"numeric")).map(([k,v])=>[k,v.length]));
const windows=p.issuers.flatMap(x=>x.windows),obs=windows.flatMap(w=>w.observations);
const line=x=>JSON.stringify(x)+"\n",census=line(p),packet=clean.map(line).join("");
const reyn=p.issuers.find(x=>x.gross_exception);

assert.equal(new Set(rows.map(x=>JSON.stringify(x.key))).size,2904);
assert.equal(rows.length,2904);
assert.equal(clean.length,46);
assert.deepEqual(counts(rows),{numeric:2622,sign_change:52,negative_base:8,duration_mismatch:6,
  ytd_reconciliation:128,competing_parent_earnings:44,missing_parent_earnings:44});
assert.deepEqual(counts(windows),{numeric:123,ytd_reconciliation:5,competing_parent_earnings:2,missing_parent_earnings:2});
assert.deepEqual(counts(obs),{numeric:903,competing_parent_earnings:7,missing_parent_earnings:14});
assert.throws(()=>prepare(io,bytes.subarray(1),body),/pins/);
assert.throws(()=>prepare(io,bytes,body.subarray(1)),/pins/);
for(const suffix of [".json",".gz"])
  assert.throws(()=>prepare({...io,read:path=>path.endsWith(suffix)?Buffer.alloc(0):io.read(path)},bytes,body),/digest/);
const rounded=v=>Number(v.toFixed(12));
let checks=0,excluded=0,derived=0,direct=0;
for(const b of p.issuers){
  const c=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz")));
  for(const [id,x] of Object.entries(b.evidence)){
    const r=c.fields[x.cache_metric][x.cache_ordinal-1];
    assert.deepEqual([x.cik,x.accession,x.start_date,x.end_date,x.value,x.unit,x.filed,x.tag,x.taxonomy,x.form],
      [b.cik,r.accn,r.start,r.end,r.val,"USD",r.filed,r.tag,r.taxonomy,r.form]);
    assert(x.filed<=p.catalog.vintage);
    if(r.tag==="ProfitLoss"){
      assert(b.windows.some(w=>w.excluded_ids.includes(id)));
      assert(b.metrics.every(m=>!m.input_ids.includes(id)&&!m.validation_ids.includes(id)));
      excluded++;
    }
    checks++;
  }
  for(const w of b.windows){
    for(const o of w.observations){
      if(!o.selected){assert(o.reason && w.reason);continue;}
      const a=b.evidence[o.revenue_id],x=b.evidence[o.selected];
      assert.deepEqual([x.accn,x.start,x.end,x.filed,x.form,x.tag],[a.accn,a.start,a.end,a.filed,a.form,"NetIncomeLoss"]);
    }
    if(w.reason){
      assert(w.parts.every(x=>x.amount===null));
      assert.equal(w.amount,null);
      continue;
    }
    const read=id=>b.evidence[id].value;
    assert.equal(w.parts.reduce((s,x)=>s+x.amount,0),w.amount);
    assert.equal(w.parts.filter(x=>x.derived).length,1);
    const [fy,ytd,prior]=w.income_ids.map(read);
    assert.equal(w.amount,fy+ytd-prior);
    for(const x of w.parts){
      assert.equal(x.amount,read(x.income_ids[0])-(x.derived?read(x.income_ids[1]):0));
      assert.equal(x.revenue,read(x.revenue_ids[0])-(x.derived?read(x.revenue_ids[1]):0));
      if(x.derived)derived++;else direct++;
    }
  }
  for(const r of b.metrics){
    assert(r.input_ids.every(id=>r.validation_ids.includes(id)));
    assert(!r.exportable && r.value===null);
    const axis=r.period_type==="ttm"?b.windows:b.windows.flatMap(w=>w.parts);
    const [x,y]=r.slots.map(j=>axis[j]);
    assert.equal(x.end,r.end_date);
    if(r.reason){
      assert.equal(r.review_value,null);
      assert.equal(r.last_input_filed_on,null);
      if(r.reason==="sign_change")assert(r.sign_change && r.metric==="net_income");
      if(r.reason==="negative_base")assert(y.amount<0 && x.amount<=0);
      continue;
    }
    assert(!x.reason && !y?.reason && r.last_input_filed_on<=r.as_of);
    assert.equal(r.last_input_filed_on,r.input_ids.map(id=>b.evidence[id].filed).sort().at(-1));
    if(r.metric==="net_income"){
      if(y)assert(y.amount>0 && x.amount>=0);
      assert.equal(r.review_value,y?rounded(x.amount/y.amount-1):x.amount);
    }else{
      assert(x.revenue>0 && (!y||y.revenue>0));
      assert.equal(r.review_value,rounded(y?100*(x.amount/x.revenue-y.amount/y.revenue):x.amount/x.revenue));
    }
  }
}
assert.deepEqual([excluded,direct,derived],[509,369,123]);
const elf=p.issuers.find(b=>b.cik==="0001600033");
assert.deepEqual(elf.windows.map(w=>w.amount),[86640000,81821000]);
const o=elf.windows[0].observations[0],ref=elf.evidence[o.revenue_id],x=elf.evidence[o.selected];
const total={...x,tag:"ProfitLoss",val:x.val+1};
assert.equal(select([total],ref).reason,"missing_parent_earnings");
assert.equal(select([total,x],ref).selected,x);
assert.equal(select([x,x],ref).reason,"duplicate_parent_earnings");
const rival={...x,accn:"0000000001-26-000001",val:x.val+1};
assert.equal(select([x,rival],ref).reason,"competing_parent_earnings");
assert.equal(select([x,{...rival,filed:"2026-12-24"}],ref).selected,x);
for(const change of [{unit:"EUR"},{start:"2025-04-02"},{accn:rival.accn}])
  assert.equal(select([{...x,...change}],ref).reason,"missing_parent_earnings");
const proof=reyn.gross_exception;
assert.equal(proof.reason,"ytd_reconciliation");
assert(!proof.approved && !proof.xml_verified && proof.adjustment===null);
assert.deepEqual(proof.columns.map(x=>x.gross/1e6),[207,245,453,236,689]);
assert.deepEqual(proof.columns.map(x=>x.cost_rendered_only/1e6),[670,699,1368,708,2076]);
assert.equal(reyn.windows[0].separate_gross_hold,proof.reason);
assert.deepEqual(reyn.windows.map(w=>w.amount),[323000000,null]);
assert.equal(reyn.windows[1].reason,"ytd_reconciliation");
assert.equal(sha(census),"bd0db98655c7e81ab317fc92bed44c49127a44660f14c8caf6a9f4c5f29b9394");
assert.equal(sha(packet),"4f72c80ccae67f49f9435eb484d82656afa4f1d7bc2c5758922b9d35b17ddb8a");
fs.mkdirSync(dest,{mode:0o700});
function save(name,data){
  const path=join(dest,name);
  fs.writeFileSync(path,data,{flag:"wx",mode:0o600});
  assert.equal(sha(fs.readFileSync(path)),sha(data));
  return [Buffer.byteLength(data),sha(data)];
}
console.log(JSON.stringify({elapsed_ms,checks,excluded,derived,direct,counts:counts(rows),clean:clean.length,
  census:save("census.json",census),review:save("review.jsonl",packet),reyn:save("reyn.json",line(proof))}));

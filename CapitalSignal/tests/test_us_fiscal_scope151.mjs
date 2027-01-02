// node CapitalSignal/tests/test_us_fiscal_scope151.mjs MAIN SCOPE150_CENSUS ELF_BULLETS NEW_PRIVATE_DIR
// ELF_BULLETS = five "- https://www.sec.gov/" lines of #84/8307154209, LF joined without trailing LF.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import fs from "node:fs";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {prepare,comparable} from "../scripts/us_fiscal_scope151.mjs";
import {growth} from "../scripts/us_revenue_scope149.mjs";
const [root,file,receipt,dest]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");
const io={sha,read:p=>fs.readFileSync(join(root,p)),text:b=>b.toString(),unpack:b=>gunzipSync(b).toString()};
const bytes=fs.readFileSync(file),body=fs.readFileSync(receipt),start=performance.now();
const p=prepare(io,bytes,body),elapsed_ms=performance.now()-start;
const rows=p.issuers.flatMap(x=>x.metrics),clean=p.issuers.filter(x=>x.metrics.every(r=>!r.reason));
const counts=Object.fromEntries(Object.entries(Object.groupBy(rows,x=>x.reason??"numeric")).map(([k,v])=>[k,v.length]));
assert.equal(clean.length,50);
assert.equal(new Set(rows.map(x=>JSON.stringify(x.key))).size,2508);
assert.equal(rows.length,2508);
assert.deepEqual(counts,{numeric:2281,sign_change:35,negative_base:4,duration_mismatch:2,
  ytd_reconciliation:110,missing_operating_tuple:76});
assert.throws(()=>prepare(io,bytes.subarray(1),body),/pins/);
assert.throws(()=>prepare(io,bytes,body.subarray(1)),/pins/);
for(const suffix of [".json",".gz"])
  assert.throws(()=>prepare({...io,read:k=>k.endsWith(suffix)?Buffer.alloc(0):io.read(k)},bytes,body),/digest/);
const round=x=>Number(x.toFixed(12));
let checks=0,derived=0,direct=0;
for(const b of p.issuers){
  const cache=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz")));
  const amount=id=>{
    const e=b.evidence[id],r=cache.fields[e.cache_metric][e.cache_ordinal-1];
    assert.deepEqual([e.value,e.unit,e.accession,e.filed,e.start_date,e.end_date],
      [r.val,"USD",r.accn,r.filed,r.start,r.end]);
    checks++;
    return r.val;
  };
  for(const x of b.strip){
    assert.equal(x.revenue_ids.length,x.derived?2:1);
    const difference=ids=>amount(ids[0])-(ids[1]?amount(ids[1]):0);
    assert.equal(difference(x.revenue_ids),x.revenue);
    if(x.reason){assert.equal(x.income,null);continue;}
    assert.equal(x.income_ids.length,x.derived?2:1);
    assert.equal(difference(x.income_ids),x.income);
    if(x.derived)derived++;else direct++;
  }
  for(const r of b.metrics){
    assert(!r.exportable && r.value===null && r.input_ids.every(id=>r.validation_ids.includes(id)));
    const [x,y]=r.slots.map(j=>b.strip[j]);
    assert.equal(r.period_end,x.end);
    if(y)assert.equal(y.j-x.j,r.calculation==="qoq"?1:4);
    if(r.reason){
      assert.equal(r.review_value,null);
      assert.equal(r.last_input_filed_on,null);
      if(r.reason==="sign_change")assert(r.sign_change && r.metric==="operating_income");
      if(r.reason==="negative_base")assert(y.income<0 && x.income<=0);
      continue;
    }
    assert(!x.reason && !y?.reason && r.last_input_filed_on<=r.as_of);
    assert.equal(r.last_input_filed_on,r.input_ids.map(k=>b.evidence[k].filed).sort().at(-1));
    if(r.metric==="operating_margin"){
      const margin=t=>t.income/t.revenue;
      assert.equal(r.review_value,round(y?100*(margin(x)-margin(y)):margin(x)));
    }else{
      if(y)assert(y.income>0 && x.income>=0);
      assert.equal(r.review_value,y?round(x.income/y.income-1):x.income);
    }
  }
}
assert.deepEqual([derived,direct],[123,369]);
const elf=p.issuers.find(x=>x.rendered),cells=elf.rendered.cells;
assert.equal(new Set(cells.map(x=>x.id)).size,14);
assert.equal(new Set(cells.map(x=>x.url)).size,5);
assert(!elf.rendered.xml_verified && !elf.rendered.approved);
assert.deepEqual(elf.strip.map(x=>x.income/1000),[52426,102441,-50333,67540,7716,48709,44316,35085]);
const march=elf.metrics.filter(x=>x.period_end==="2026-03-31" && x.calculation==="yoy");
assert.equal(march[0].reason,"sign_change");
assert.equal(march[1].unit,"percentage_points");
assert(march[1].review_value<0);
const [a,z]=elf.strip;
assert.equal(comparable(a,{...z,end:"2026-06-29"},1),"nonadjacent");
assert.equal(comparable(a,{...elf.strip[4],offset:0},4),"fiscal_mismatch");
assert.equal(comparable(a,{...z,start:"2026-04-30"},1),"duration_mismatch");
assert.equal(growth(1,0).reason,"zero_base");
assert.equal(growth(-1,-1).reason,"negative_base");
const line=x=>JSON.stringify(x)+"\n",census=line(p),packet=clean.map(line).join("");
assert.equal(sha(census),"f190c083eca9850f910f451c72e338b8e2b983bda84d99a340b8542bd244e0c8");
assert.equal(sha(packet),"23dba7295b45d6ba616326a1f0bbee754c3429ffc367d672ef7353c6ce717fb6");
fs.mkdirSync(dest,{mode:0o700});
function save(name,data){
  const path=join(dest,name);
  fs.writeFileSync(path,data,{flag:"wx",mode:0o600});
  assert.equal(sha(fs.readFileSync(path)),sha(data));
  return [Buffer.byteLength(data),sha(data)];
}
console.log(JSON.stringify({elapsed_ms,checks,derived,direct,counts,complete:clean.length,
  census:save("census.json",census),review:save("review.jsonl",packet),elf:save("elf.json",line(elf))}));

// node CapitalSignal/tests/test_us_operating_scope150.mjs MAIN SCOPE149_REVIEW BODY84 NEW_PRIVATE_DIR
// BODY84 is the unmodified UTF-8 body field of #84/8306134501.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import fs from "node:fs";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {prepare,bind} from "../scripts/us_operating_scope150.mjs";
const [root,review,receipt,dest]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");
const io={sha,read:p=>fs.readFileSync(join(root,p)),text:b=>b.toString(),unpack:b=>gunzipSync(b).toString()};
const bytes=fs.readFileSync(review),body=fs.readFileSync(receipt),start=performance.now();
const p=prepare(io,bytes,body),elapsed_ms=performance.now()-start;
const rows=p.issuers.flatMap(x=>x.metrics),clean=p.issuers.filter(x=>x.metrics.every(r=>!r.reason));
assert.equal(clean.length,56);
assert.equal(new Set(rows.map(r=>JSON.stringify(r.key))).size,396);
assert.equal(rows.length,396);
const counts=Object.fromEntries(Object.entries(Object.groupBy(rows,x=>x.reason??"numeric")).map(([k,v])=>[k,v.length]));
assert.deepEqual(counts,{numeric:362,sign_change:4,ytd_reconciliation:18,missing_operating_tuple:12});
assert.throws(()=>prepare(io,bytes.subarray(1),body),/pins/);
assert.throws(()=>prepare(io,bytes,body.subarray(1)),/pins/);
assert.throws(()=>prepare({...io,read:path=>path.endsWith(".gz")?Buffer.alloc(0):io.read(path)},bytes,body),/digest/);
let checks=0,quarters=0;
const rounded=x=>Number(x.toFixed(12));
for(const b of p.issuers){
  const c=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz")));
  for(const x of Object.values(b.evidence)){
    const fact=c.fields[x.cache_metric][x.cache_ordinal-1];
    assert.deepEqual([x.accession,x.form,x.filed,x.tag,x.taxonomy,x.unit,x.value,x.start_date,x.end_date],
      [fact.accn,fact.form,fact.filed,fact.tag,fact.taxonomy,fact.unit,fact.val,fact.start,fact.end]);
    assert.equal(x.cik,b.cik);
    checks++;
  }
  for(const w of b.windows){
    if(w.reason){assert.equal(w.income,null);continue;}
    const amounts={};
    for(const o of w.observations){
      const x=b.evidence[o.selected],y=b.evidence[o.revenue_id];
      assert.equal(x.tag,"OperatingIncomeLoss");
      for(const k of ["start","end","accession","filed","form","unit"])assert.equal(x[k],y[k]);
      assert(w.input_ids.includes(o.selected) && w.input_ids.includes(o.revenue_id));
      amounts[o.label]=x.value;
    }
    assert.equal(w.income,amounts.fy+amounts.current_ytd-amounts.prior_ytd);
    assert.equal(w.q4,amounts.fy-amounts.fy_9m);
    assert.equal(w.quarters.reduce((s,x)=>s+x.amount,0),w.income);
    assert.equal(w.margin,w.income/w.revenue);
    quarters+=w.quarters.length;
  }
  for(const m of b.metrics){
    assert(!m.exportable && m.value===null);
    if(m.reason){
      assert(m.status==="held" && m.review_value===null && m.last_input_filed_on===null);
      if(m.reason==="sign_change")assert(m.sign_change && m.metric==="operating_income");
      continue;
    }
    assert.equal(m.last_input_filed_on,m.input_ids.map(id=>b.evidence[id].filed).sort().at(-1));
    const income=m.metric==="operating_income";
    const [a,z]=m.windows.map(i=>b.windows[i][income?"income":"margin"]);
    assert.equal(m.review_value,rounded(m.calculation==="actual"?a:income?a/z-1:100*(a-z)));
  }
}
const elf=clean.find(x=>x.cik==="0001600033");
assert.deepEqual(elf.metrics.map(r=>r.review_value),[172074000,0.088744323064,135826000,0.098024017782,0.266870849469,-0.927969471869]);
const refs=elf.rendered.cells.flatMap(c=>c.refs);
assert.equal(refs.length,36);
assert.equal(new Set(refs.map(r=>r.index)).size,28);
assert.equal(new Set(refs.map(r=>r.link)).size,5);
assert.deepEqual(elf.rendered.links.map(l=>l.matched_ordinal),[208,193]);
assert(!elf.rendered.operating_income_rendered && !elf.rendered.xml_verified);
const x=elf.evidence[elf.windows[0].observations[0].selected];
assert.equal(bind([x,x],x).reason,"duplicate_operating_tuple");
assert.equal(bind([{...x,unit:"EUR"}],x).reason,"missing_operating_tuple");
assert.equal(bind([{...x,end:"2026-03-30"}],x).reason,"missing_operating_tuple");
const rival={...x,accn:"0000000001-26-000001",val:x.val+1};
assert.equal(bind([x,rival],x).reason,"competing_operating_values");
assert.equal(bind([x,{...rival,filed:"2026-12-24"}],x).reason,null);
const line=x=>JSON.stringify(x)+"\n",census=line(p),packet=clean.map(line).join("");
assert.equal(sha(census),"61bc580796e875f680fb59ad5fce5b82938d605af8f490549a0f867251dab718");
assert.equal(sha(packet),"fd29d5b432bc8ff41ef9ae371292035896e8b533069211281ff16186306b3db2");
fs.mkdirSync(dest,{mode:0o700});
function save(name,data){
  const path=join(dest,name);
  fs.writeFileSync(path,data,{flag:"wx",mode:0o600});
  assert.equal(sha(fs.readFileSync(path)),sha(data));
  return [Buffer.byteLength(data),sha(data)];
}
console.log(JSON.stringify({elapsed_ms,checks,quarters,counts,held:p.issuers.filter(x=>x.metrics.some(r=>r.reason)).map(x=>x.cik),
  census:save("census.json",census),review:save("review.jsonl",packet),elf:save("elf.json",line(elf))}));

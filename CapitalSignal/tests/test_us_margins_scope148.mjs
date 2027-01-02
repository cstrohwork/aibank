// node CapitalSignal/tests/test_us_margins_scope148.mjs MAIN NEW_PRIVATE_DIRECTORY
import assert from "node:assert/strict";
import fs from "node:fs";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {prepare,ratio,change,bindCash,windowFor} from "../scripts/us_margins_scope148.mjs";
import {complete} from "../scripts/us_delta_scope138.mjs";

const [root,dest]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");
const io={sha,read:path=>fs.readFileSync(join(root,path)),text:b=>b.toString(),unpack:b=>gunzipSync(b).toString()};
const start=performance.now(),p=prepare(io),elapsed_ms=performance.now()-start;
const line=x=>JSON.stringify(x)+"\n";
const rows=p.issuers.flatMap(b=>b.metrics);
const clean=p.issuers.filter(b=>b.metrics.every(r=>!r.reason));
assert.equal(rows.length,231);
assert.equal(new Set(rows.map(r=>JSON.stringify(r.key))).size,231);
assert.equal(clean.length,65);
const reasons=Object.fromEntries(Object.entries(Object.groupBy(rows,r=>r.reason??"numeric")).map(([r,v])=>[r,v.length]));
assert.deepEqual(reasons,{numeric:200,ytd_reconciliation:17,competing_revenue:11,quarter_basis:3});
let ordinals=0;
for(const b of p.issuers){
  const cache=JSON.parse(io.unpack(io.read("CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz")));
  for(const r of Object.values(b.evidence)){
    const fact=cache.fields[r.cache_metric][r.cache_ordinal-1];
    assert.deepEqual([r.accession,r.filed,r.form,r.taxonomy,r.tag,r.start_date,r.end_date,r.unit,r.value],
      [fact.accn,fact.filed,fact.form,fact.taxonomy,fact.tag,fact.start,fact.end,fact.unit,fact.val]);
    assert(r.filed<=p.catalog.as_of && r.cik===b.cik && r.unit==="USD");
    ordinals++;
  }
  for(const r of b.metrics){
    assert(!r.exportable && r.value===null && r.currency==="USD");
    const latest=r.input_ids.map(id=>b.evidence[id].filed).sort().at(-1);
    if(r.reason){
      assert(r.review_value===null && r.last_input_filed_on===null && r.status==="held");
      continue;
    }
    assert.equal(latest,r.last_input_filed_on);
    const values=r.windows.map(i=>{
      const w=b.windows[i];
      assert(!w.reason && w.days>=364 && w.days<=366);
      function revenue(label){
        const n=w.audit.find(x=>x.label===label).selected;
        assert(r.input_ids.includes("revenue/"+n));
        return b.evidence["revenue/"+n].value;
      }
      const denominator=revenue("current_ytd")+revenue("fy")-revenue("prior_ytd");
      assert(denominator>0 && denominator===w.revenue);
      assert.equal(w.strip.before_q4+w.strip.after_q4+revenue("fy")-revenue("fy_9m"),denominator);
      const [fy,now,prior,cap,nowCap,priorCap]=w.cash_ids.map(id=>b.evidence[id].value);
      assert.equal(w.fcf,fy-cap+(now-nowCap)-(prior-priorCap));
      return w.fcf/denominator;
    });
    assert.equal(r.review_value,Number((values.length===1?values[0]:100*(values[0]-values[1])).toFixed(12)));
  }
}
assert.deepEqual(p.issuers[0].metrics.map(r=>r.review_value),[0.134190451432,0.152489696056,-1.829924462386]);
assert(clean.some(b=>b.windows[0].offset===2));
assert.equal(ratio(1,0).reason,"zero_revenue");
assert.equal(ratio(1,-1).reason,"negative_revenue");
assert.equal(ratio(1,null).reason,"unsafe_or_missing_amount");
assert.equal(ratio(-1,5).margin,-0.2);
const [a,z]=clean[0].windows;
assert(change({...a,sign:-1,margin:-0.2},z).sign_change);
assert.equal(change({...a,days:371},z).reason,"incomparable_years");
assert.equal(change(a,{...z,period_end:a.period_end}).points,null);

const cash=JSON.parse(complete(io,"full1").split("\n")[0]),cik=cash.cik;
const dir=join(root,"CapitalSignal/data/fundamentals");
const cache=JSON.parse(io.unpack(fs.readFileSync(join(dir,"companyfacts",cik+".json.gz"))));
const ref=cash.evidence[a.cash_ids[0]];
assert.throws(()=>bindCash(cache,{...ref,cache_ordinal:ref.cache_ordinal+1}),/cash ordinal/);
const q=JSON.parse(fs.readFileSync(join(dir,"read_projection",cik+"-"+clean[0].projection+".json"))).views.quarterly.statement_history;
const series=cache.fields.revenue.map((f,i)=>({...f,ordinal:i+1}));
const fy=series[a.audit[0].selected-1];
const rival={...fy,val:fy.val+1,ordinal:series.length+1,accn:"0000000001-26-000001"};
assert.equal(windowFor(cash,q,[...series,rival],0).reason,"competing_revenue");
assert.equal(windowFor(cash,q,[...series,{...rival,filed:"2026-12-24"}],0).reason,null);
assert.equal(windowFor(cash,q,series.filter(x=>x!==fy),0).reason,"unbound_revenue");
const missing=structuredClone(q);
missing.statements.income_statement.revenue[0]=null;
assert.equal(windowFor(cash,missing,series,0).reason,"missing_discrete_quarter");
assert.throws(()=>prepare({...io,read:path=>path.endsWith(".gz")?Buffer.alloc(0):io.read(path)}),/cache digest/);
const census=line(p),subset=clean.map(line).join("");
assert.equal(sha(census),"6020526bd9e61eb3197ecb7fc388245f592b6ef74b2be0b390ebf25266722015");
assert.equal(sha(subset),"4dd865abbae7e54017849e361b8ad16850ff909841e2a706f36fe534bb38a8d7");
fs.mkdirSync(dest,{mode:0o700});
function output(name,bytes){
  const path=join(dest,name);
  fs.writeFileSync(path,bytes,{flag:"wx",mode:0o600});
  assert.equal(sha(fs.readFileSync(path)),sha(bytes));
  return {bytes:Buffer.byteLength(bytes),sha256:sha(bytes)};
}
console.log(JSON.stringify({elapsed_ms,ordinals,reasons,clean:clean.length,
  actual:rows.filter(x=>!x.reason && x.calculation==="actual").length,
  census:output("census.json",census),review:output("review.jsonl",subset),admitted:0}));

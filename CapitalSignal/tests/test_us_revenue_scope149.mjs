// node CapitalSignal/tests/test_us_revenue_scope149.mjs MAIN SCOPE148_CENSUS NEW_PRIVATE_DIRECTORY
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import fs from "node:fs";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {prepare,growth,aligned} from "../scripts/us_revenue_scope149.mjs";
const [root,parent,dest]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");
const io={sha,read:p=>fs.readFileSync(join(root,p)),text:b=>b.toString(),unpack:b=>gunzipSync(b).toString()};
const bytes=fs.readFileSync(parent),start=performance.now(),p=prepare(io,bytes),elapsed_ms=performance.now()-start;
const rounded=x=>Number(x.toFixed(12)),line=x=>JSON.stringify(x)+"\n";
const rows=p.issuers.flatMap(b=>b.metrics),review=p.issuers.filter(b=>b.metrics.every(r=>!r.reason));
assert.equal(review.length,66);
assert.equal(new Set(rows.map(x=>JSON.stringify(x.key))).size,234);
assert.equal(rows.length,234);
assert.equal(rows.filter(x=>x.reason==="competing_revenue").length,11);
assert.equal(rows.filter(x=>x.reason==="ytd_reconciliation").length,17);
assert.equal(rows.filter(x=>x.reason===null).length,206);
assert.throws(()=>prepare(io,bytes.subarray(1)),/parent digest/);
let ordinals=0,later=0,competing=0;
for(const b of p.issuers){
  const path="CapitalSignal/data/fundamentals/companyfacts/"+b.cik+".json.gz";
  const gzip=io.read(path),json=io.unpack(gzip),cache=JSON.parse(json);
  assert.equal(sha(gzip),b.packed);
  assert.equal(sha(json),b.decoded);
  assert.equal(cache.cik,b.cik);
  assert.equal(cache.source_sha256,b.source_sha256);
  for(const audit of b.original_audit)for(const item of audit.observations){
    if(item.later_reference)later++;
    if(item.competing)competing++;
    assert(!item.later_reference || item.earliest_retained<item.matched_filed);
  }
  for(const r of Object.values(b.evidence)){
    const f=cache.fields[r.cache_metric][r.cache_ordinal-1];
    assert.deepEqual([r.accession,r.filed,r.form,r.start_date,r.end_date,r.taxonomy,r.tag,r.value,r.unit],
      [f.accn,f.filed,f.form,f.start,f.end,f.taxonomy,f.tag,f.val,f.unit]);
    assert(f.filed<=p.catalog.vintage && f.unit==="USD");
    ordinals++;
  }
  for(const row of b.metrics){
    assert(!row.exportable && row.value===null);
    if(row.reason){
      assert(row.review_value===null && row.last_input_filed_on===null);
      continue;
    }
    assert.equal(row.last_input_filed_on,row.input_ids.map(id=>b.evidence[id].filed).sort().at(-1));
    const values=row.windows.map(i=>{
      const w=b.windows[i];
      const value=label=>{
        const id="revenue/"+w.audit.find(x=>x.label===label).selected;
        assert(row.input_ids.includes(id));
        return b.evidence[id].value;
      };
      const total=value("fy")+value("current_ytd")-value("prior_ytd");
      const strip=w.audit.filter(x=>x.label.startsWith("quarter_")).map(x=>value(x.label));
      assert.equal(strip.length,3);
      assert.equal(total,strip.reduce((s,x)=>s+x,0)+value("fy")-value("fy_9m"));
      assert.equal(total,w.revenue);
      return row.metric==="revenue"?total:w.fcf/total;
    });
    const [a,z]=values;
    assert.equal(row.review_value,rounded(values.length===1?a:row.metric==="revenue"?a/z-1:100*(a-z)));
  }
}
const elf=review.find(x=>x.cik==="0001600033");
assert.deepEqual(elf.links.map(l=>[l.projection_ordinal,l.matched_ordinal]),[[209,208],[194,193]]);
assert(elf.links.every(l=>l.accession==="0001600033-26-000007" && l.filed==="2026-02-05"));
assert.deepEqual(elf.metrics.map(r=>r.review_value),[1938986000,1385640000,0.399343263763,0.142181016263,0.102468173552,3.971284271157]);
const cm=p.issuers.find(x=>x.cik==="0001166691");
assert.equal(cm.windows[1].strip.after_difference,1000000);
assert.equal(cm.metrics[2].review_value,null);
const tuple=f=>[f.accn,f.filed,f.form,f.taxonomy,f.tag,f.start,f.end,f.val,f.unit,null];
const r=elf.evidence["revenue/208"],old=tuple(elf.evidence["revenue/209"]);
const legs=elf.windows[0].cash_ids.map(id=>elf.evidence[id]).filter(x=>x.accession===r.accn);
const [oc,cap]=legs.map(x=>[x.accession,x.filed,x.form,x.taxonomy,x.tag,x.start_date,x.end_date]);
assert.equal(aligned([r],old,oc,cap).ordinal,208);
assert.throws(()=>aligned([r],old,oc,["other",...cap.slice(1)]),/basis/);
assert.throws(()=>aligned([r,r],old,oc,cap),/conflicting/);
assert.throws(()=>aligned([{...r,val:r.val+1}],old,oc,cap),/conflicting/);
assert.equal(growth(1,-1).reason,"sign_change");
assert.equal(growth(1,0).reason,"zero_base");
assert.equal(growth(-1,-2).reason,"negative_base");
assert.equal(growth(null,1).reason,"missing_or_unsafe");
const census=line(p),subset=review.map(line).join("");
assert.equal(sha(census),"3990cb2298b1ed31fd8670475fc8087029feff1bd73f98643eb1c369c7bdabc2");
assert.equal(sha(subset),"0b7d1de67a90ab9cdec86768c48f4efd62eabe8d00cfb1cea87c8ec0bded24cd");
fs.mkdirSync(dest,{mode:0o700});
function save(name,value){
  const path=join(dest,name);
  fs.writeFileSync(path,value,{flag:"wx",mode:0o600});
  assert.equal(sha(fs.readFileSync(path)),sha(value));
  return [Buffer.byteLength(value),sha(value)];
}
console.log(JSON.stringify({elapsed_ms,ordinals,later,competing,census:save("census.json",census),
  review:save("review.jsonl",subset),review_rows:review.flatMap(b=>b.metrics).length}));

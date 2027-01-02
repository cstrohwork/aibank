// node tests/test_firm_identity_scope141.mjs MAIN NEW_PRIVATE_DIRECTORY
import {sha,key,routes,build,slice,oracle,role,collisions} from "../scripts/firm_identity_scope141.mjs";
import {gunzipSync} from "node:zlib";
import fs from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";
const [root,dest]=process.argv.slice(2);
const io={sha,read:p=>fs.readFileSync(join(root,p)),text:b=>b.toString(),unpack:b=>gunzipSync(b).toString()};
const start=performance.now(),p=build(io),elapsed_ms=performance.now()-start;
const part=slice(p),test=oracle(p),f=part.file;
assert.equal(f.accession,"0001172661-26-004864");
assert.equal(f.reporter_id,"cik:0000813933");
assert.equal(f.count,249);
assert.equal(sha(JSON.stringify(part)+"\n"),"5197a8c43865da13a5213a23d22666a8ffba4638721618f3a7c1b0e99679da3c");
assert.equal(p.files.length,256);
assert.equal(p.files[0].rank,225);
assert.equal(p.files.at(-1).rank,480);
assert.equal(p.remaining,8134);
assert.equal(p.next,"0000934866");
assert.equal(p.deny.length,145);
assert.equal(p.rows.length,30991);
const sum=fn=>p.files.reduce((n,x)=>n+fn(x),0);
assert.deepEqual([sum(x=>x.count),sum(x=>x.signature[0]),sum(x=>x.excluded.length)],[302548,288676,13872]);
assert(p.rows.every(r=>!p.deny.includes(r.accession) && r.status==="original" &&
  [r.sec_accepted_at,r.first_public_filed_on,r.latest_public_update_on,r.effective_date,r.trade_date].every(d=>d===null)));
const repeat=p.files.flatMap(x=>x.repeated);
assert.equal(repeat.length,40430);
for(const x of p.files){
  const seen=new Set(),bad=new Map(x.excluded);
  for(const r of x.repeated){
    assert(p.deny.includes(x.accession) && r.ordinals.length>=2);
    assert.deepEqual(r.retained,r.ordinals.filter(n=>!bad.has(n)));
    for(const n of r.ordinals){assert(n>=1 && n<=x.count && !seen.has(n));seen.add(n);}
  }
}
const h=part.rows[0].reported;
const [pair]=collisions([h,{...h,put_call:"Put",class:"DIFFERENT"}],[[2,"option"]]);
assert(pair.masked && pair.changes.join()==="class,put_call");
assert(collisions([h,h],[])[0].equal_rows);
const d={...f,name:f.observed_name};
assert.equal(role(f,d),"literal");
assert.equal(role(f,{...d,manager_cik:f.accession.slice(0,10)}),"review");
const wrap="13F-HR - "+f.name+" ("+f.cik+") (Filer)";
assert.equal(role(f,{...d,name:wrap}),"feed_wrapper");
assert.equal(role(f,{...d,name:wrap+" extra"}),"review");
const keys=part.rows.map(key);
const views={source:keys,by_reporter:keys.toReversed(),by_security:keys.toSorted((a,b)=>a[3].localeCompare(b[3])),
  export:JSON.parse(JSON.stringify(keys))};
assert.equal(test(views).count,249);
let probes=0;
for(const route of routes){
  const inject=t=>({...views,[route]:[t,...keys.slice(1)]});
  for(const x of p.files)for(const n of [1,x.count+1]){
    if(x.accession===f.accession)continue;
    assert.throws(()=>test(inject([x.accession,n,...keys[0].slice(2)])),
      x.reasons.length?/denied accession/:/outside slice/);
    probes++;
  }
  assert.throws(()=>test(inject(keys[1])),/membership/);
  assert.throws(()=>test(inject(key({...part.rows[0],first_public_filed_on:f.filing_date}))),/membership/);
  assert.throws(()=>test({...views,[route]:keys.slice(1)}),/omitted/);
}
assert.throws(()=>slice({...p,approved:true}),/receipt/);
fs.mkdirSync(dest,{mode:0o700});
function save(name,value){
  const path=join(dest,name),bytes=JSON.stringify(value)+"\n";
  fs.writeFileSync(path,bytes,{flag:"wx",mode:0o600});
  assert.equal(sha(fs.readFileSync(path)),sha(bytes));
  return [Buffer.byteLength(bytes),sha(bytes)];
}
console.log(JSON.stringify({elapsed_ms,probes,ledger:save("ledger.json",p),control:save("control.json",part),
  identity:Object.fromEntries(Object.entries(Object.groupBy(p.files,x=>x.identity)).map(([k,v])=>[k,v.length])),
  repeat_files:sum(x=>Number(x.repeated.length>0)),masked:repeat.filter(x=>x.masked).length,
  class_differences:repeat.filter(x=>x.changes.includes("class")).length,
  repeated_equal:repeat.filter(x=>x.equal_rows).length,signature:f.signature,packed:f.packed,blob:f.blob,
  anchors:["67066G104","49271V100","037833100","78409V104"].map(c=>part.rows.find(r=>r.security_id==="cusip:"+c).source_row)}));

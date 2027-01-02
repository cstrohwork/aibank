// node tests/test_firm_anchor_scope142.mjs MAIN SCOPE141_CONTROL BODY75 NEW_PRIVATE_DIR
// BODY75 is the exact UTF-8 body field of #75/8306269698 with no added LF.
import {anchor,ledger,sha,routes,csv,checkPacket} from "../scripts/firm_anchor_scope142.mjs";
import assert from "node:assert/strict";
import fs from "node:fs";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
const [root,control,body,dest]=process.argv.slice(2);
const io={sha,read:p=>fs.readFileSync(join(root,p)),text:b=>b.toString(),unpack:b=>gunzipSync(b).toString()};
const c=fs.readFileSync(control),r=fs.readFileSync(body);
const start=performance.now(),p=anchor(io,c,r),l=ledger(io),elapsed_ms=performance.now()-start;
const check=checkPacket(p,l),rows=p.positions.map(x=>[...x.tuple,null,null,null,null]);
const sum=fn=>l.files.reduce((n,f)=>n+fn(f),0);
assert.deepEqual([l.files.length,sum(f=>f.count),sum(f=>f.signature[0]),sum(f=>f.excluded.length)],
  [256,129264,125045,4219]);
assert.equal(l.files[0].cik,"0000934866");
assert.equal(l.remaining,7878);
assert.equal(l.next,"0001056907");
assert.equal(sum(f=>Number(f.reasons.length>0)),143);
const outside=l.files.filter(x=>x.portfolio!==l.period);
assert.equal(outside.length,1);
assert.equal(outside[0].accession,"0002085853-26-001226");
assert(outside[0].reasons.includes("wrong_portfolio"));
assert.equal(new Set(rows.map(r=>r[0])).size,249);
assert.equal(new Set(rows.map(r=>r[7])).size,249);
assert(rows.every(r=>r[2]==="cik:0000813933" && r[10]==="2026-09-30"));
assert.deepEqual([4,5].map(i=>rows.reduce((n,r)=>n+Number(r[i]),0)),[28296499,3214849809]);
assert.throws(()=>anchor(io,c,r.subarray(1)),/receipt/);
assert.throws(()=>anchor(io,c.subarray(1),r),/control/);
assert.throws(()=>checkPacket({...p,approved:true},l),/pin/);
assert.throws(()=>checkPacket(p,{...l,files:l.files.slice(1)}),/pin/);
let denials=0;
for(const route of routes){
  check(route,route==="source"?rows.toSorted((a,b)=>a[7]-b[7]):rows);
  const inject=t=>check(route,[t,...rows.slice(1)]);
  for(const f of l.files)for(const n of [1,f.count+1]){
    const t=rows[0].slice();
    t[6]=f.accession;t[7]=n;
    assert.throws(()=>inject(t),f.reasons.length?/whole accession/:/outside scope/);
    denials++;
  }
  for(const [i,v] of [[2,"cik:0001172661"],[4,"1"],[7,250],[10,"2025-09-30"],
    [11,"USD"],[12,"2026-11-05"],[13,"2026-11-05"],[14,p.reported_by_75.accepted_utc]]){
    const t=rows[0].slice();t[i]=v;
    assert.throws(()=>inject(t),i<11?/mismatch/:/unverified/);
  }
  assert.throws(()=>inject(rows[1]),/mismatch/);
  assert.throws(()=>check(route,rows.slice(1)),/count/);
}
assert.throws(()=>check("export",rows.toReversed()),/order/);
fs.mkdirSync(dest,{mode:0o700});
function save(name,data){
  const path=join(dest,name);
  fs.writeFileSync(path,data,{mode:0o600,flag:"wx"});
  assert.equal(sha(fs.readFileSync(path)),sha(data));
  return [Buffer.byteLength(data),sha(data)];
}
console.log(JSON.stringify({elapsed_ms,denials,controls:sum(f=>f.reasons.length?0:f.count),
  repeated:sum(f=>f.repeated.length),masked:sum(f=>f.repeated.filter(x=>x.masked).length),
  anchor:save("anchor.json",JSON.stringify(p)+"\n"),csv:save("pre_screen.csv",csv(rows)),
  ledger:save("ledger.json",JSON.stringify(l)+"\n")}));

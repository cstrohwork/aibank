// node tests/test_firm_clocks_scope140.mjs MAIN RECOVERY_BODY NEW_PRIVATE_OUTPUT
// RECOVERY_BODY is the UTF-8 GitHub API body field, unchanged, no added LF.
import assert from "node:assert/strict";
import fs from "node:fs";
import {gunzipSync} from "node:zlib";
import {join} from "node:path";
import {prepare,observations,sha,key,guard,routes} from "../scripts/firm_clocks_scope140.mjs";

const [root,comment,dest]=process.argv.slice(2);
const body=fs.readFileSync(comment,"utf8");
const io={sha,read:p=>fs.readFileSync(join(root,p)),text:b=>b.toString(),unpack:b=>gunzipSync(b).toString()};
const t=performance.now(),p=prepare(io,body),elapsed_ms=performance.now()-t;
assert.throws(()=>observations(body.replace("13:23:38Z","13:26:05Z")),/evidence/);
const prior=p.chains.slice(0,5),fresh=p.chains.slice(5);
const clocks=prior.flatMap(g=>g.files).filter(f=>f.index_evidence);
assert.equal(clocks.length,5);
assert.equal(prior.filter(g=>g.reasons.includes("multiple_originals")).length,4);
assert.equal(clocks.find(x=>x.portfolio!=="2026-09-30").accession,"0001765380-26-000481");
assert(prior.every(g=>g.deny.length===2 && g.reasons.includes("filed_conflict")));
assert(clocks.every(f=>f.sec_accepted_at===null && f.normalized_filed!==f.filing_date));
assert.equal(fresh[0].cik,"0000217448");
assert.equal(fresh.at(-1).singleton_rank,224);
assert.equal(p.remaining,8390);
assert.equal(fresh.filter(g=>g.comparison_only).length,70);
const files=fresh.flatMap(g=>g.files);
const sum=(list,fn)=>list.reduce((s,f)=>s+fn(f),0);
assert.deepEqual([sum(files,f=>f.count),sum(files,f=>f.signature[0]),sum(files,f=>f.excluded.length)],
  [147436,145419,2017]);
assert.equal(p.rows.length,23525);
assert(p.rows.every(r=>r.first_public_filed_on===null && r.latest_public_update_on===null &&
  r.effective_date===null && r.trade_date===null && r.sec_accepted_at===null && r.status==="original"));
const oracle=guard(p),keys=p.rows.map(key),back=keys.toReversed();
const views={source:keys,by_security:keys.toSorted((a,b)=>a[3].localeCompare(b[3])),by_reporter:back,export:back};
assert.equal(oracle.compare(views).matched,23525);
const denied=p.chains.flatMap(g=>g.files.filter(f=>g.deny.includes(f.accession)));
assert.equal(new Set(denied.map(f=>f.accession)).size,68);
let probes=0;
for(const route of routes){
  const changed=keys.slice();
  for(const f of denied)for(const n of [1,f.count+1]){
    changed[0]=[f.accession,n,...keys[0].slice(2)];
    assert.throws(()=>oracle.check(route,changed),/whole accession/);
    probes++;
  }
  changed[0]=keys[1];
  assert.throws(()=>oracle.check(route,changed),/row mismatch/);
  changed[0]=key({...p.rows[0],first_public_filed_on:p.rows[0].filing_date});
  assert.throws(()=>oracle.check(route,changed),/row mismatch/);
  assert.throws(()=>oracle.check(route,keys.slice(1)),/count/);
}
assert.throws(()=>guard({...p,approved:true}),/receipt/);
const anchors=["67066G104","49271V100","037833100","78409V104"].map(c=>keys.filter(x=>x[3]==="cusip:"+c).length);
assert(anchors.every(n=>n>0));
const bytes=JSON.stringify(p)+"\n";
fs.writeFileSync(dest,bytes,{flag:"wx",mode:0o600});
assert.equal(sha(fs.readFileSync(dest)),sha(bytes));
console.log(JSON.stringify({elapsed_ms,bytes:Buffer.byteLength(bytes),sha256:sha(bytes),probes,anchors,
  prior_lines:sum(prior.flatMap(g=>g.files),f=>f.count),new_lines:147436,controls:keys.length,admitted:0}));

import fs from "node:fs";
import {gunzipSync} from "node:zlib";
import assert from "node:assert/strict";
import {ledger,bridge,retained,checker,sha,routes} from "../scripts/firm_window_scope143.mjs";

const [root,prior,receipt,out,index,packet,...extra]=process.argv.slice(2);
assert(out && !!index===!!packet && !extra.length);
const io={sha,read:p=>fs.readFileSync(root+"/"+p),text:b=>b.toString(),unpack:b=>gunzipSync(b).toString()};
const read=name=>JSON.parse(fs.readFileSync(prior+"/"+name+".json"));
const p=read("anchor"),l=read("ledger"),body=fs.readFileSync(receipt,"utf8");
const line=x=>JSON.stringify(x)+"\n";
const bridgeData=bridge(io,p,l,body),{negative,keys}=bridgeData;
assert.equal(sha(line(bridgeData)),"97120a477b7f7b549411f2c57521f0c3df3aa43d351895867772b07ca1f7b5e0");
assert.throws(()=>bridge(io,p,l,body.replace("Nov5","Nov6")),/receipt/);
assert.throws(()=>bridge(io,p,{...l,files:[]},body),/pin/);
assert.throws(()=>retained(Buffer.alloc(25336),Buffer.alloc(72292)),/official bytes/);
assert.throws(()=>retained(null,Buffer.alloc(1)),/official bytes/);
const bytes=index?retained(fs.readFileSync(index),fs.readFileSync(packet)):retained();
assert(!bytes.approved && !bridgeData.approved && !bridgeData.position_lineage_verified);
assert.equal(keys.length,249);
assert.equal(new Set(keys.map(x=>x.security_id)).size,249);
assert(keys.every(x=>x.reported_by_75.accepted_utc==="2026-11-05T18:01:35Z" &&
  !x.trade_date && !x.effective_date && x.reported_by_75.latest_public_update_on===x.filing_date));
assert.equal(negative.length,137);
assert.equal(new Set(negative.map(x=>x.security_id)).size,123);
assert.deepEqual(negative.filter(n=>n.security_id==="cusip:037833100").map(n=>+n.reported.shares).sort((a,b)=>a-b),[1800,36846]);
const started=performance.now(),z=ledger(io),elapsed_ms=Math.round(performance.now()-started);
assert.throws(()=>checker(p,l,{...z,files:z.files.slice(1)}),/ledger/);
const check=checker(p,l,z),rows=p.positions.map(r=>[...r.tuple,null,null,null,null]);
const deny=l.files.find(x=>x.accession===negative[0].accession);
assert.equal(deny.signature[0],122);
let wrong=0,held=0,outside=0;
for(const route of routes){
  check(route,rows);
  const probe=rows.slice();
  for(const n of [...negative,{...negative[0],source_row:138}]){
    const h=n.reported;
    probe[0]=[n.security_id,h.issuer,n.reporter_id,deny.manager_name,h.shares,String(h.value_usd),
      n.accession,n.source_row,n.filing_date,deny.source,n.portfolio,null,null,null,null];
    assert.throws(()=>check(route,probe),/whole accession/);
    wrong++;
  }
  for(const file of z.files){
    for(const ordinal of [1,file.count+1]){
      probe[0]=rows[0].slice();
      probe[0][6]=file.accession;
      probe[0][7]=ordinal;
      if(file.reasons.length){
        assert.throws(()=>check(route,probe),/whole accession/);
        held++;
      }else{
        assert.throws(()=>check(route,probe),/outside scope/);
        outside++;
      }
    }
  }
  probe[0]=rows[0].slice();
  probe[0][14]=keys[0].reported_by_75.accepted_utc;
  assert.throws(()=>check(route,probe),/unverified/);
}
const sum=fn=>z.files.reduce((s,f)=>s+fn(f),0);
const reasons={};
for(const f of z.files)for(const r of f.reasons)reasons[r]=(reasons[r]??0)+1;
assert.equal(z.files.length,256);
assert.equal(sum(f=>f.count),sum(f=>f.signature[0]+f.excluded.length));
assert.equal(wrong,552);
assert.equal(held+outside,2048);
fs.mkdirSync(out,{mode:0o700});
function save(name,data){
  const file=out+"/"+name+".json",raw=line(data);
  fs.writeFileSync(file,raw,{mode:0o600,flag:"wx"});
  assert.equal(fs.readFileSync(file,"utf8"),raw);
  return sha(raw);
}
console.log(JSON.stringify({bridge:save("bridge",bridgeData),ledger:save("ledger",z),bytes,
  files:z.files.length,lines:sum(f=>f.count),pass:sum(f=>f.signature[0]),excluded:sum(f=>f.excluded.length),
  controls:sum(f=>+!f.reasons.length),control_lines:sum(f=>f.reasons.length?0:f.count),reasons,
  wrong,held,outside,remaining:z.remaining,next:z.next,elapsed_ms,admitted:z.admitted}));

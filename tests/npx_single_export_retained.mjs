// Exact immutable-release byte regression for complete bounded CSV reads.
// No origin traffic, authorization changes, or fabricated voting rows.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createRangeClient,digest} from '../CapitalSignal/corpgov/range-client.mjs';
const [dir,priorPath]=process.argv.slice(2);assert(dir&&priorPath);
const prior=await import(pathToFileURL(path.resolve(priorPath)));
const buf=async n=>new Uint8Array(await readFile(path.join(dir,n)));
const src=await buf('serving-index.json'),pin=await digest(src),idx=JSON.parse(new TextDecoder().decode(src));
const proof=JSON.parse(await readFile(path.join(dir,'identity-exact-scope-proof.json'),'utf8'));
assert.equal(pin,'6d8afd854434b2449f12bb85ce6d950cf1d61718c37eab00448903a484646efc');
assert.equal(pin,proof.serving_index_sha256);
const pins=new Map(idx.routes.flatMap(r=>r.assets).map(r=>[r.name,r])),pieces=new Map();
for(const e of proof.origin_ranges){
 const b=await buf('identity-ranges/'+e.asset+'.'+e.offset+'.'+e.bytes+'.range');
 assert.equal(b.length,e.bytes);assert.equal(await digest(b),e.sha256);
 if(!pieces.has(e.asset))pieces.set(e.asset,[]);pieces.get(e.asset).push({off:e.offset,b});
}
const data='npx-range-proposals-security.bin',args={kind:'proposals',period:'2026-06-30',security:'cusip:49271V100'};
function reader(calls,mutator=null){return async(n,o,len,total)=>{
 assert.equal(total,pins.get(n).bytes);assert(len>0&&len<=8e6&&o+len<=total);
 const p=pieces.get(n)?.find(x=>x.off<=o&&x.off+x.b.length>=o+len);assert(p,'Unretained range '+n);
 const b=p.b.slice(o-p.off,o-p.off+len);calls.push({n,o,len});return mutator?mutator(n,b):b;
};}
const oldCalls=[],newCalls=[],old=await prior.createRangeClient(src,pin,reader(oldCalls)),next=await createRangeClient(src,pin,reader(newCalls));
assert.deepEqual(await next.query({...args,limit:100,offset:0}),await old.query({...args,limit:100,offset:0}));
const full=[];
for(let offset=0;offset<4446;offset+=1000){
 const d=await old.query({...args,limit:1000,offset});assert.equal(d.total_observed_rows,4446);full.push(...d.rows);
}
const whole=await next.exportRows({...args,limit:17,offset:103});assert.equal(whole.offset,0);assert.equal(whole.next_offset,null);assert.equal(whole.total_observed_rows,4446);
assert.deepEqual(whole.rows,full);assert.equal(whole.coverage.held_error_accessions,419);
const seq=await digest(new TextEncoder().encode(JSON.stringify(whole.rows)));assert.equal(seq,'3c9e80df895cacb8a8f234612857b0680fa0549eb9b991f6f9e4e0fc424ea244');
assert.equal(oldCalls.filter(x=>x.n===data).length,6);assert.equal(newCalls.filter(x=>x.n===data).length,2);
const n=newCalls.length;await assert.rejects(()=>next.query({...args,limit:1001}),/Invalid bounded descriptor/);assert.equal(newCalls.length,n);
const limitCalls=[],big=await createRangeClient(src,pin,reader(limitCalls));await assert.rejects(()=>big.exportRows({...args,security:'cusip:67066G104'}),/1–10,000 observed rows/);assert.equal(limitCalls.filter(x=>x.n===data).length,0);
let corrupt=false;
const bad=await createRangeClient(src,pin,reader([], (name,b)=>{if(name===data&&corrupt)b[b.length-1]^=1;return b;}));
await bad.query({...args,limit:100});corrupt=true;
await assert.rejects(()=>bad.exportRows(args),/Compressed pin mismatch/);
const short=await createRangeClient(src,pin,reader([], (name,b)=>name===data?b.subarray(0,b.length-1):b));
await assert.rejects(()=>short.exportRows(args),/Short range/);
const stat=c=>({requests:c.length,bytes:c.reduce((a,b)=>a+b.len,0),data_requests:c.filter(x=>x.n===data).length});
console.log(JSON.stringify({scope:'Exact retained immutable release bytes; normal first page plus full 4,446-row export, prior 1,000-row batches versus single bounded download. No hosted latency claim.',index_sha256:pin,complete_KDP_rows:full.length,exact_row_sequence_sha256:seq,prior:stat(oldCalls),optimized:stat(newCalls),negative_checks:4},null,2));

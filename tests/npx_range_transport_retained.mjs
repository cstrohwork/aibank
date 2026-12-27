// Regression over independently read-back exact production-candidate range bytes.
// No live environment, SEC requests, credentials, or synthetic row substitutes.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createRangeClient,digest} from '../CapitalSignal/corpgov/range-client.mjs';
const [dir,priorPath]=process.argv.slice(2);
if(!dir||!priorPath)throw Error('Usage: node tests/npx_range_transport_retained.mjs <retained identity data> <prior client>');
const prior=await import(pathToFileURL(path.resolve(priorPath)));
const buf=async n=>new Uint8Array(await readFile(path.join(dir,n)));
const src=await buf('serving-index.json'),pin=await digest(src),idx=JSON.parse(new TextDecoder().decode(src));
const proof=JSON.parse(await readFile(path.join(dir,'identity-exact-scope-proof.json'),'utf8'));
assert.equal(pin,proof.serving_index_sha256);
const pins=new Map([...idx.routes.flatMap(r=>r.assets),...idx.search.assets].map(r=>[r.name,r]));
const pieces=new Map();
function add(n,o,b){assert(o+b.length<=pins.get(n).bytes);if(!pieces.has(n))pieces.set(n,[]);pieces.get(n).push({o,b});}
for(const n of ['npx-search.bin','npx-search.root.json']){
 const b=await buf(n);assert.equal(b.length,pins.get(n).bytes);assert.equal(await digest(b),pins.get(n).sha256);add(n,0,b);
}
for(const e of proof.origin_ranges){
 const b=await buf('identity-ranges/'+e.asset+'.'+e.offset+'.'+e.bytes+'.range');
 assert.equal(b.length,e.bytes);assert.equal(await digest(b),e.sha256);add(e.asset,e.offset,b);
}
function reader(calls,mutator=null){return async(n,o,len,total)=>{
 assert.equal(total,pins.get(n).bytes);assert(len>0&&len<=8e6&&o+len<=total);
 const p=pieces.get(n)?.find(p=>p.o<=o&&p.o+p.b.length>=o+len);assert(p,'Retained range missing '+n+' '+o+' '+len);
 const b=p.b.slice(o-p.o,o-p.o+len);
 calls.push({n,o,len});return mutator?mutator(n,b):b;
};}
const period='2026-06-30',kind='proposals',args=(security,offset=0,limit=100)=>({kind,period,security,offset,limit});
async function workload(make){
 const calls=[],client=await make(src,pin,reader(calls)),out=[];
 for(let i=0;i<3;i++)out.push(await client.search('security','NVIDIA'));
 for(const g of proof.groups){
  out.push(await client.query(args(g.security_id)));
  if(g.security_id!=='cusip:49271V100')out.push(await client.query(args(g.security_id,9500)));
 }
 const full=[];
 for(let offset=0;offset<4446;offset+=500){
  const d=await client.query(args('cusip:49271V100',offset,500));
  assert.equal(d.total_observed_rows,4446);assert(d.rows.every(r=>r.security_id==='cusip:49271V100'&&/^[a-f0-9]{64}$/.test(r.source_raw_sha256)&&r.source_url.startsWith('https://www.sec.gov/Archives/')));
  full.push(...d.rows);out.push(d);
 }
 assert.equal(full.length,4446);
 return {out,calls};
}
const old=await workload(prior.createRangeClient),next=await workload(createRangeClient);
assert.deepEqual(next.out,old.out);
assert(next.calls.length<old.calls.length/2);
const data='npx-range-proposals-security.bin';
let corrupted=false;
const bad=await createRangeClient(src,pin,reader([], (name,b)=>{
 if(name===data){corrupted=true;b[b.length-1]^=1;}return b;
}));
await assert.rejects(()=>bad.query(args('cusip:49271V100',0,500)),/Compressed pin mismatch/);assert(corrupted);
const short=await createRangeClient(src,pin,reader([], (name,b)=>name===data?b.subarray(0,b.length-1):b));
await assert.rejects(()=>short.query(args('cusip:49271V100',0,500)),/Short range/);
// A warm metadata cache must not conceal corrupted fresh voting rows.
let corrupt=false;
const warm=await createRangeClient(src,pin,reader([], (name,b)=>{if(corrupt&&name===data)b[b.length-1]^=1;return b;}));
await warm.query(args('cusip:49271V100'));
corrupt=true;
await assert.rejects(()=>warm.query(args('cusip:49271V100',0,500)),/Compressed pin mismatch/);
const summary=c=>({requests:c.length,bytes:c.reduce((s,x)=>s+x.len,0),proposal_data_requests:c.filter(x=>x.n===data).length});
console.log(JSON.stringify({scope:'Actual retained exact issuer ranges and search asset bytes; no hosted latency claim',index_sha256:pin,exact_payload_parity:true,identical_response_count:next.out.length,KDP_full_rows:4446,prior:summary(old.calls),optimized:summary(next.calls),negative_checks:3},null,2));

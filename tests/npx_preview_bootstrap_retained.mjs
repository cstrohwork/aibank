// Exact retained release assets, existing range client and opt-in router.
// No network or production credentials; test only actual published bytes.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createRangeClient,digest,assetTransport} from '../CapitalSignal/corpgov/range-client.mjs';
import {makeNpxPreviewRouter} from '../CapitalSignal/corpgov/hosted-preview-router.mjs';
const [dir,generated]=process.argv.slice(2);assert(dir&&generated);
const {PREVIEW_CANDIDATE:complete}=await import(pathToFileURL(path.resolve(generated)));
const {bootstrap,...baseline}=complete;assert.equal(Object.keys(bootstrap).length,17);
const pins=new Map(complete.assets.map(a=>[a.name,a])),pieces=new Map();
function add(n,o,b){assert(o+b.length<=pins.get(n).bytes);if(!pieces.has(n))pieces.set(n,[]);pieces.get(n).push({o,b});}
const buf=async n=>new Uint8Array(await readFile(path.join(dir,n)));
for(const n of Object.keys(bootstrap)){
 const b=await buf('bootstrap/'+n),a=pins.get(n);
 assert.equal(b.length,a.bytes);assert.equal(await digest(b),a.sha256);assert.deepEqual(Buffer.from(bootstrap[n],'base64'),Buffer.from(b));add(n,0,b);
}
const proof=JSON.parse(await readFile(path.join(dir,'identity-exact-scope-proof.json'),'utf8'));
for(const e of proof.origin_ranges){
 const b=await buf('identity-ranges/'+e.asset+'.'+e.offset+'.'+e.bytes+'.range');
 assert.equal(b.length,e.bytes);assert.equal(await digest(b),e.sha256);add(e.asset,e.offset,b);
}
const host='https://dashboard.ainvestmentbank.ai',api='/api/npx/v1/asset/',period='2026-06-30',kind='proposals';
const req=(name,start,end,authorized=true,extra={})=>new Request(host+api+name,{headers:{Range:'bytes='+start+'-'+end,...(authorized?{'X-Synthetic-Auth':'fixture'}:{}),...extra}});
const measure=()=>({origin:[],client:[],auth:0});
const router=(cfg,m)=>makeNpxPreviewRouter({...cfg,authorize:r=>{m.auth++;return r.headers.get('X-Synthetic-Auth')==='fixture';}},async(url,init)=>{
 const u=new URL(url),name=u.pathname.split('/').pop(),a=pins.get(name);assert(a);
 assert.deepEqual(Object.keys(init.headers).sort(),['Accept-Encoding','Range']);
 assert.equal(init.redirect,'manual');const [_,start,end]=/^bytes=(\d+)-(\d+)$/.exec(init.headers.Range).map(Number);
 const len=end-start+1;assert(len<=8e6&&end<a.bytes);
 const p=pieces.get(name)?.find(x=>x.o<=start&&x.o+x.b.length>end);assert(p,'Retained range missing '+name+' '+start+' '+end);
 const b=p.b.slice(start-p.o,end-p.o+1);m.origin.push({name,bytes:len});
 return new Response(b,{status:206,headers:{'Content-Length':String(len),'Content-Range':`bytes ${start}-${end}/${a.bytes}`}});
});
const local=measure(),newRouter=router(complete,local),embeddedElapsed=[];
for(const n of Object.keys(bootstrap)){
 const a=pins.get(n),start=performance.now();const r=await newRouter(req(n,0,a.bytes-1));
 assert.equal(r.status,206);assert.equal(r.headers.get('Content-Length'),String(a.bytes));assert.match(r.headers.get('Cache-Control'),/private, no-store, no-transform/);
 assert.equal(r.headers.get('Access-Control-Allow-Origin'),null);assert.equal(await digest(new Uint8Array(await r.arrayBuffer())),a.sha256);embeddedElapsed.push({asset:n,full_response_hash_check_ms:Math.round((performance.now()-start)*1000)/1000});
 const sub=await newRouter(req(n,1,13));assert.equal(sub.status,206);assert.deepEqual(new Uint8Array(await sub.arrayBuffer()),pieces.get(n)[0].b.slice(1,14));
 assert.equal((await newRouter(req(n,0,1,false))).status,403);
}
assert.equal(local.origin.length,0);
const fast=Uint8Array.fromBase64;
try{
 Uint8Array.fromBase64=undefined;
 const fallback=await newRouter(req('npx-search.bin',123,321));
 assert.equal(fallback.status,206);assert.deepEqual(new Uint8Array(await fallback.arrayBuffer()),pieces.get('npx-search.bin')[0].b.slice(123,322));
}finally{Uint8Array.fromBase64=fast;}
assert.equal(local.origin.length,0);
let bad={...bootstrap};delete bad['serving-index.json'];
assert.throws(()=>router({...baseline,bootstrap:bad},measure()),/roster/);
assert.throws(()=>router({...baseline,bootstrap:{...bootstrap,'unexpected.json':'AA=='}},measure()),/roster/);
bad={...bootstrap,'serving-index.json':'AAA='};
assert.throws(()=>router({...baseline,bootstrap:bad},measure()),/metadata/);
const corrupt={...bootstrap,'serving-index.json':(bootstrap['serving-index.json'][0]==='A'?'B':'A')+bootstrap['serving-index.json'].slice(1)};
const corrupted=measure(),corruptRouter=router({...baseline,bootstrap:corrupt},corrupted);
assert.equal((await corruptRouter(req('serving-index.json',0,0))).status,502);assert.equal(corrupted.origin.length,0);
assert.equal((await newRouter(req('serving-index.json',0,pins.get('serving-index.json').bytes))).status,416);
assert.equal((await newRouter(new Request(host+api+'serving-index.json',{method:'POST'}))).status,405);
assert.equal((await newRouter(req('serving-index.json?foo=bar',0,0))).status,404);
const ctrl=new AbortController();ctrl.abort();
assert.equal((await newRouter(new Request(host+api+'serving-index.json',{signal:ctrl.signal,headers:{Range:'bytes=0-0','X-Synthetic-Auth':'fixture'}}))).status,502);
assert.equal(local.origin.length,0);
async function workload(cfg,batch=500){
 const m=measure(),route=router(cfg,m),read=assetTransport(async(url,init)=>{
  const n=url.split('/').pop();m.client.push(n);
  return route(new Request(host+url,{...init,headers:{...init.headers,'X-Synthetic-Auth':'fixture'}}));
 });
 const a=pins.get('serving-index.json'),src=await read(a.name,0,a.bytes,a.bytes),client=await createRangeClient(src,a.sha256,read);
 const result=[];
 for(const [k,q] of [['security','NVIDIA'],['security','KEURIG DR PEPPER'],['investor','BLACKROCK'],['topic','DIRECTOR']]){
  const s=await client.search(k,q);result.push(s);
 }
 for(const g of proof.groups){
  result.push(await client.query({kind,period,security:g.security_id,limit:100,offset:0}));
  if(g.security_id!=='cusip:49271V100')result.push(await client.query({kind,period,security:g.security_id,limit:100,offset:9500}));
 }
 const full=[];
 for(let offset=0;offset<4446;offset+=batch){
  const r=await client.query({kind,period,security:'cusip:49271V100',limit:batch,offset});
  assert(r.rows.every(x=>x.security_id==='cusip:49271V100'&&/^[a-f0-9]{64}$/.test(x.source_raw_sha256)&&x.source_url.startsWith('https://www.sec.gov/Archives/')));
  full.push(...r.rows);result.push(r);
 }
 assert.equal(full.length,4446);return {m,result,full};
}
const prior=await workload(baseline),next=await workload(complete);
assert.deepEqual(next.result,prior.result);assert.deepEqual(next.m.client,prior.m.client);assert.equal(next.m.auth,prior.m.auth);
assert(next.m.origin.every(e=>!Object.hasOwn(bootstrap,e.name)));assert(prior.m.origin.length>next.m.origin.length);
const batched=await workload(complete,1000);assert.deepEqual(batched.full,next.full);
assert(batched.m.origin.length<next.m.origin.length);
const summary=x=>({client_ranges:x.m.client.length,origin_ranges:x.m.origin.length,origin_bytes:x.m.origin.reduce((s,e)=>s+e.bytes,0),authorization_checks:x.m.auth});
console.log(JSON.stringify({scope:'Nonproduction exact independently retained asset bytes; local router and real range client; synthetic auth predicate only, no hosted performance',index_sha256:proof.serving_index_sha256,exact_embedded_full_asset_hash_checks:17,embedded_partial_range_checks:17,anonymous_denials:17,other_negative_checks:8,native_base64_compatibility_fallback_verified:true,identical_payloads:next.result.length,complete_KDP_export_rows:4446,prior:summary(prior),bootstrap:summary(next),bootstrap_1000_export:summary(batched),exact_500_vs_1000_KDP_row_sequence_sha256:await digest(new TextEncoder().encode(JSON.stringify(batched.full))),local_embedded_full_response_hash_check_ms:embeddedElapsed},null,2));

// Exact initial release via the integrated Worker and its actual JWT predicate.
// Synthetic test key only. No network, Cloudflare account data, or deployment.
import assert from "node:assert/strict";
import fs from "node:fs";
import {generateKeyPairSync,sign,createHash} from "node:crypto";
import {pathToFileURL} from "node:url";
import {performance} from "node:perf_hooks";
const [base,output]=process.argv.slice(2);
const root=pathToFileURL(base+"/");
const {default:w}=await import(new URL("worker.mjs",root));
const {PREVIEW_CANDIDATE:c}=await import(new URL("preview-candidate.mjs",root));
const {createRangeClient,digest}=await import(new URL("range-client.mjs",root));
const host="https://dashboard.ainvestmentbank.ai",site="/CapitalSignal/corpgov/",api="/api/npx/v1/asset/";
const issuer="https://aibank-ai.cloudflareaccess.com", identity="test@example.invalid";
const env={CF_ACCESS_AUD:"npx-local-synthetic",ADMIN_EMAIL_SHA256:createHash("sha256").update(identity).digest("hex"),NPX_ADMIN_PREVIEW_ENABLED:"true"};
const {privateKey,publicKey}=generateKeyPairSync("rsa",{modulusLength:2048});
const jwk={...publicKey.export({format:"jwk"}),kid:"npx-test",alg:"RS256",use:"sig"};
const now=Math.floor(Date.now()/1000),enc=x=>Buffer.from(JSON.stringify(x)).toString("base64url");
function token(overrides={},headerOverrides={}){
 const h=enc({alg:"RS256",kid:"npx-test",...headerOverrides}),
 p=enc({iss:issuer,aud:[env.CF_ACCESS_AUD],email:identity,exp:now+600,...overrides});
 return h+"."+p+"."+sign("RSA-SHA256",Buffer.from(h+"."+p),privateKey).toString("base64url");
}
const good=token();
let origin=0,certs=0,certFailure=false,requests=0,positiveRequests=0,bytes=0;
const samples=[];
const fetcher=async (url,options)=>{
 if(url===issuer+"/cdn-cgi/access/certs"){certs++;assert.equal(options.redirect,"manual");return certFailure?new Response("no cert",{status:503}):Response.json({keys:[jwk]});}
 origin++;throw Error("unexpected origin");
};
async function req(path,assertion=good,options={},settings=env){
 const headers={...(options.headers||{}),...(assertion?{"Cf-Access-Jwt-Assertion":assertion}:{})};
 requests++;const t=performance.now(),cpu=process.cpuUsage();
 const res=await w.fetch(new Request(host+path,{...options,headers}),settings,fetcher);
 const delta=process.cpuUsage(cpu);
 samples.push({status:res.status,wall_ms:performance.now()-t,process_cpu_ms:(delta.user+delta.system)/1000});
 return res;
}
const read=async(name,off,len,total)=>{
 positiveRequests++;
 const r=await req(api+name,good,{headers:{Range:"bytes="+off+"-"+(off+len-1)}});
 assert.equal(r.status,206);
 assert.equal(r.headers.get("Content-Range"),"bytes "+off+"-"+(off+len-1)+"/"+total);
 assert.equal(r.headers.get("Content-Length"),String(len));
 assert.equal(r.headers.get("Accept-Ranges"),"bytes");
 assert.match(r.headers.get("Cache-Control"),/private, no-store/);
 assert.equal(r.headers.get("Access-Control-Allow-Origin"),null);
 const b=new Uint8Array(await r.arrayBuffer());assert.equal(b.length,len);bytes+=len;return b;
};
const off={...env,NPX_ADMIN_PREVIEW_ENABLED:"false"};
for(const p of [site,api+"serving-index.json"])assert.equal((await req(p,good,{},off)).status,404);
const before=await req("/",good,{},off),after=await req("/",good);
assert.equal(before.status,200);assert.equal(after.status,200);assert.equal(await before.text(),await after.text());
const html=await req(site);assert.equal(html.status,200);assert.match(await html.text(),/initial release candidate/i);
let full=0,boundaries=0,assetDenials=0,invalidRanges=0;
for(const a of c.assets){
 const path=api+a.name;
 const all=await read(a.name,0,a.bytes,a.bytes);
 assert.equal(await digest(all),a.sha256);full++;
 // Actual first and last ranges, including one-byte assets.
 assert.equal((await read(a.name,0,1,a.bytes))[0],all[0]);
 assert.equal((await read(a.name,a.bytes-1,1,a.bytes))[0],all[a.bytes-1]);boundaries+=2;
 for(const bad of [null,token({email:"other@example.invalid"}),token({aud:["other"]})]){
   assert.equal((await req(path,bad,{headers:{Range:"bytes=0-0","X-Test-Entitled":"yes","Cf-Access-Authenticated-User-Email":identity}})).status,403);assetDenials++;
 }
 for(const range of ["", "bytes=-1","bytes=0-0,2-2","bytes=1-0","bytes=0-"+a.bytes]){
   assert.equal((await req(path,good,{headers:{Range:range}})).status,416);invalidRanges++;
 }
}
const idx=c.assets.find(a=>a.name==="serving-index.json");
for(const tok of [token({exp:now-1}),token({nbf:now+100}),token({iss:"https://wrong.invalid"}),token({}, {alg:"HS256"}),good.slice(0,-18)+"A".repeat(18)]){
 assert.equal((await req(site,tok)).status,403);
 assert.equal((await req(api+idx.name,tok,{headers:{Range:"bytes=0-0"}})).status,403);
}
certFailure=true;assert.equal((await req(api+idx.name,good,{headers:{Range:"bytes=0-0"}})).status,403);certFailure=false;
for(const p of [api+"unapproved.bin",api+idx.name+"?x=1",site+"unapproved.js"])assert.equal((await req(p)).status,404);
assert.equal((await req(api+idx.name,good,{method:"POST"})).status,405);
const rclient=await createRangeClient(await read(idx.name,0,idx.bytes,idx.bytes),idx.sha256,read);
const period="2026-06-30",investor="cik:0001903883",source="https://www.sec.gov/Archives/edgar/data/1903883/0001903883-26-000002.txt";
const issuers={};
for(const [symbol,security,ordinal,voted] of [["NVDA","cusip:67066G104",183,15715.048],["KDP","cusip:49271V100",175,100]]){
 const p=await rclient.query({kind:"proposals",period,security,limit:100});
 assert.equal(p.total_observed_rows,1);assert.equal(p.processing_coverage_complete,false);
 const row=p.rows[0];assert.equal(row.security_id,security);assert.equal(row.ordinal,ordinal);
 assert.equal(Number(row.exact_trusted_voted),voted);assert.equal(row.source_url,source);
 assert.equal(row.eligible_shares,null);assert.equal(row.participation_rate,null);issuers[symbol]={ordinal,voted,source_url:source};
}
const all=await rclient.exportRows({kind:"proposals",period,investor});
assert.equal(all.rows.length,205);assert.equal(new Set(all.rows.map(x=>x.ordinal)).size,205);
assert.ok(all.rows.every(x=>x.source_url===source && x.eligible_shares===null && x.participation_rate===null));
const filings=await rclient.query({kind:"filings",period,investor,limit:100});assert.equal(filings.total_observed_rows,1);assert.equal(filings.rows[0].annual_proposals,205);
const topic=await rclient.query({kind:"topic",period,investor,limit:100});assert.ok(topic.total_observed_rows>0);
const none=await rclient.query({kind:"proposals",period,investor:"cik:0000000011",limit:100});assert.equal(none.total_observed_rows,0);assert.equal(none.processing_coverage_complete,false);
assert.equal(origin,0);
const successful=samples.filter(x=>x.status===206);
function stats(k){const ss=successful.map(x=>x[k]).sort((a,b)=>a-b);return {p50:ss[Math.floor((ss.length-1)*.5)],p95:ss[Math.floor((ss.length-1)*.95)],max:ss.at(-1)};}
const proof={scope:"Exact disposable current Worker, synthetic signed JWT and local process timing only; NOT hosted auth, WAN, Cloudflare CPU or quota.",assets:c.assets.length,full_asset_sha256_matches:full,first_and_last_byte_matches:boundaries,asset_denials:assetDenials,invalid_range_denials:invalidRanges,other_negative_cases:15,disabled_routes:2,legacy_root_byte_identical:true,positive_range_requests:positiveRequests,requests,response_bytes:bytes,data_origin_requests:origin,synthetic_certificate_reads:certs,issuer_witnesses:issuers,exported_rows:all.rows.length,filings:filings.total_observed_rows,topics:topic.total_observed_rows,unknown_eligibility_rows:205,local_range_wall_ms:stats("wall_ms"),local_range_process_cpu_ms:stats("process_cpu_ms"),hosted_acceptance:false,canonical_admission:false};
fs.writeFileSync(output,JSON.stringify(proof,null,2)+"\n");

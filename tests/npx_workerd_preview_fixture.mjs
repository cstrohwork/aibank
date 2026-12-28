// Actual local Worker runtime rehearsal. No production service, credentials,
// network access or deploy; external calls are trapped to retained exact bytes.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {gunzipSync} from 'node:zlib';
import {pathToFileURL} from 'node:url';
import {createRangeClient,digest} from '../CapitalSignal/corpgov/range-client.mjs';
const [miniflareEntry,bundle,data,candidate,template,runtimeDate="2026-11-24",additionalDir,browserRunner,chromePath,browserOut,adoptionDir,scopeDir]=process.argv.slice(2);
assert(miniflareEntry&&bundle&&data&&candidate&&template);
const {Miniflare,Response:MFResponse}=await import(pathToFileURL(path.resolve(miniflareEntry)));
const {PREVIEW_CANDIDATE:cfg}=await import(pathToFileURL(path.resolve(candidate)));
const sha=b=>createHash('sha256').update(b).digest('hex');
const pins=new Map(cfg.assets.map(a=>[a.name,a])),pieces=new Map();
function add(n,o,b){assert(o+b.length<=pins.get(n).bytes);if(!pieces.has(n))pieces.set(n,[]);pieces.get(n).push({o,b});}
for(const n of Object.keys(cfg.bootstrap)){
 const b=new Uint8Array(await readFile(path.join(data,'bootstrap',n))),a=pins.get(n);
 assert.equal(b.length,a.bytes);assert.equal(sha(b),a.sha256);add(n,0,b);
}
const proof=JSON.parse(await readFile(path.join(data,'identity-exact-scope-proof.json'),'utf8'));
for(const e of proof.origin_ranges){
 const b=new Uint8Array(await readFile(path.join(data,'identity-ranges',e.asset+'.'+e.offset+'.'+e.bytes+'.range')));
 assert.equal(b.length,e.bytes);assert.equal(sha(b),e.sha256);add(e.asset,e.offset,b);
}
const additional=additionalDir?JSON.parse(await readFile(path.join(additionalDir,'additional-scope-proof.json'),'utf8')):null;
if(additional){
 assert.equal(additional.serving_index_sha256,pins.get('serving-index.json').sha256);
 assert.deepEqual(additional.groups.map(g=>[g.security_id,g.rows]),[['cusip:037833100',16774],['cusip:78409V104',9521]]);
 for(const e of additional.origin_ranges){
   const b=new Uint8Array(await readFile(path.join(additionalDir,e.asset+'.'+e.offset+'.'+e.bytes+'.range')));
   assert.equal(b.length,e.bytes);assert.equal(sha(b),e.sha256);add(e.asset,e.offset,b);
 }
}
const adoption=adoptionDir?JSON.parse(await readFile(path.join(adoptionDir,'adoption-proof.json'),'utf8')):null;
if(adoption){
 assert.equal(adoption.serving_index_sha256,pins.get('serving-index.json').sha256);
 assert.equal(adoption.unique_candidate,12306);assert.equal(adoption.candidate_change_required,false);
 for(const e of adoption.origin_ranges){const b=new Uint8Array(await readFile(path.join(adoptionDir,e.asset+'.'+e.offset+'.'+e.bytes+'.range')));assert.equal(b.length,e.bytes);assert.equal(sha(b),e.sha256);add(e.asset,e.offset,b);}
}
const scopeProof=scopeDir?JSON.parse(await readFile(path.join(scopeDir,'scopes-proof.json'),'utf8')):null;
if(scopeProof){
 assert.equal(scopeProof.serving_index_sha256,pins.get('serving-index.json').sha256);
 for(const e of scopeProof.origin_ranges){
   const b=new Uint8Array(await readFile(path.join(scopeDir,e.asset+'.'+e.offset+'.'+e.bytes+'.range')));
   assert.equal(b.length,e.bytes);assert.equal(sha(b),e.sha256);add(e.asset,e.offset,b);
 }
}
const key=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},false,['sign','verify']);
const cert={...await crypto.subtle.exportKey('jwk',key.publicKey),kid:'local-fixture',alg:'RS256',use:'sig'};
const now=Math.floor(Date.now()/1000),email='synthetic-admin@example.invalid',aud='synthetic-fixture-audience',iss='https://aibank-ai.cloudflareaccess.com';
const encode=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
const token=async(extra={})=>{const body=encode({alg:'RS256',kid:cert.kid})+'.'+encode({iss,aud:[aud],email,exp:now+300,nbf:now-5,...extra});return body+'.'+Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',key.privateKey,new TextEncoder().encode(body))).toString('base64url');};
const valid=await token(),badSignature=valid.slice(0,-2)+(valid.slice(-2)==='AA'?'BB':'AA');
const denied=['',badSignature,await token({exp:now-1}),await token({nbf:now+100}),await token({aud:['wrong']}),await token({iss:'https://bad.invalid'}),await token({email:'other@example.invalid'}),'garbage'];
const bindings={CF_ACCESS_AUD:aud,ADMIN_EMAIL_SHA256:sha(email)};
const ev={certs:0,origin:[],investor:0},host='https://dashboard.ainvestmentbank.ai',site='/CapitalSignal/corpgov/',api='/api/npx/v1/asset/';
const outboundService=async req=>{
 const u=new URL(req.url);
 if(u.href===iss+'/cdn-cgi/access/certs'){ev.certs++;return MFResponse.json({keys:[cert]});}
 if(u.href.startsWith('https://www.ainvestmentbank.ai/CapitalSignal/spotlight/investors/')){
   ev.investor++;return new MFResponse('<a href="/CapitalSignal/">synthetic investor fixture</a>');
 }
 if(u.hostname==='github.com'||u.hostname==='release-assets.githubusercontent.com'){
   assert.equal(req.headers.get('Cf-Access-Jwt-Assertion'),null);assert.equal(req.headers.get('Authorization'),null);assert.equal(req.headers.get('Cookie'),null);
   const n=u.pathname.split('/').pop(),a=pins.get(n);assert(a,'unexpected origin asset');
   const m=/^bytes=(\d+)-(\d+)$/.exec(req.headers.get('Range')||'');assert(m);const start=+m[1],end=+m[2],length=end-start+1;assert(length>0&&length<=8e6&&end<a.bytes);
   if(u.hostname==='github.com'){
     assert.equal(u.pathname,'/cstrohwork/aibank/releases/download/'+cfg.releaseTag+'/'+n);ev.origin.push({status:302,name:n,bytes:0});
     return new MFResponse(null,{status:302,headers:{Location:'https://release-assets.githubusercontent.com/github-production-release-asset/local-fixture/'+n}});
   }
   const p=pieces.get(n)?.find(x=>x.o<=start&&x.o+x.b.length>end);assert(p,'unretained range requested '+n);
   const body=p.b.slice(start-p.o,end-p.o+1);ev.origin.push({status:206,name:n,bytes:body.length});
   return new MFResponse(body,{status:206,headers:{'Content-Range':`bytes ${start}-${end}/${a.bytes}`,'Content-Length':String(length)}});
 }
 throw Error('Unapproved fixture egress '+u.hostname);
};
const opts={scriptPath:path.resolve(bundle),modules:true,compatibilityDate:runtimeDate,host:'127.0.0.1',port:0,outboundService};
let mf=new Miniflare({...opts,bindings});
const request=(url,t=valid,headers={},method='GET')=>mf.dispatchFetch(url,{method,headers:{...(t?{'Cf-Access-Jwt-Assertion':t}:{}),...headers}});
const snap=async res=>({status:res.status,headers:Object.fromEntries([...res.headers].filter(([k])=>!['date','server','connection','transfer-encoding'].includes(k))),body:await res.text()});
const legacy=['/','/investorprofiles/','/investorprofiles/0001067983/profile.json','/api/ownership/v1/positions','/existing-404'];
const old=[];
try{
 for(const p of legacy)for(const t of [valid,''])old.push(await snap(await request(host+p,t)));
 for(const p of [site,api+'serving-index.json'])assert.equal((await request(host+p,valid,{Range:'bytes=0-0'})).status,404);
}finally{await mf.dispose();}
mf=new Miniflare({...opts,bindings:{...bindings,NPX_ADMIN_PREVIEW_ENABLED:'true'}});
try{
 const after=[];
 for(const p of legacy)for(const t of [valid,''])after.push(await snap(await request(host+p,t)));
 assert.deepEqual(after,old);
 const {default:exactTemplate}=await import(pathToFileURL(path.resolve(template)));assert.equal(after[0].body,exactTemplate);
 let negative=0;for(const t of denied)for(const p of [site,site+'range-client.mjs',api+'serving-index.json']){
   const n=ev.origin.length;assert.equal((await request(host+p,t,{Range:'bytes=0-0'})).status,403);assert.equal(ev.origin.length,n);negative++;
 }
 for(const p of [site,site+'range-client.mjs',site+'range-release-pin.mjs'])assert.equal((await request(host+p)).status,200);
 assert.equal((await request(host+api+'serving-index.json',valid,{},'POST')).status,405);
 assert.equal((await request(host+api+'serving-index.json?foo=bar',valid,{Range:'bytes=0-0'})).status,404);
 assert.equal((await request('https://www.ainvestmentbank.ai'+site)).status,404);
 const reads=[];
 const read=async(n,o,len,total)=>{
   const t=performance.now(),r=await request(host+api+n,valid,{Range:`bytes=${o}-${o+len-1}`,Cookie:'synthetic-only',Authorization:'synthetic-only'});
   assert.equal(r.status,206);assert.equal(r.headers.get('Content-Range'),`bytes ${o}-${o+len-1}/${total}`);assert.equal(r.headers.get('Content-Length'),String(len));assert.match(r.headers.get('Cache-Control'),/private, no-store, no-transform/);
   assert.equal(r.headers.get('Access-Control-Allow-Origin'),null);
   const b=new Uint8Array(await r.arrayBuffer());assert.equal(b.length,len);reads.push({name:n,bytes:len,ms:Math.round((performance.now()-t)*100)/100});return b;
 };
 const idx=pins.get('serving-index.json'),src=await read(idx.name,0,idx.bytes,idx.bytes),client=await createRangeClient(src,idx.sha256,read);
 for(const n of Object.keys(cfg.bootstrap)){
   const a=pins.get(n),b=await read(n,0,a.bytes,a.bytes);assert.equal(await digest(b),a.sha256);
 }
 const search=await client.search('security','NVIDIA');assert.deepEqual([...new Set(search.rows.map(r=>r.id))].sort(),['cusip:57636Q104','cusip:67066G104','cusip:88160R101']);
 const kind='proposals',period='2026-06-30';
 const nv=await client.query({kind,period,security:'cusip:67066G104',limit:100,offset:0});assert.equal(nv.total_observed_rows,19223);
 const t=performance.now(),kdp=await client.query({kind,period,security:'cusip:49271V100',limit:100,offset:0});assert.equal(kdp.total_observed_rows,4446);const firstMs=Math.round((performance.now()-t)*100)/100;
 const full=[];for(let offset=0;offset<4446;offset+=1000){
   const r=await client.query({kind,period,security:'cusip:49271V100',offset,limit:1000});
   assert.equal(r.total_observed_rows,4446);assert.equal(r.coverage.held_error_accessions,419);assert(r.rows.every(x=>x.security_id==='cusip:49271V100'&&x.source_url.startsWith('https://www.sec.gov/Archives/')&&/^[a-f0-9]{64}$/.test(x.source_raw_sha256)));full.push(...r.rows);
 }
 assert.equal(full.length,4446);const seq=sha(JSON.stringify(full));assert.equal(seq,'3c9e80df895cacb8a8f234612857b0680fa0549eb9b991f6f9e4e0fc424ea244');
 const elapsedKDP=Math.round((performance.now()-t)*100)/100;
 const extraResults=[];
 if(additional){
   const names=['Apple Inc','S&P Global'];
   const stem='npx-range-proposals-security',root=JSON.parse(await readFile(path.join(data,'bootstrap',stem+'.root.json'),'utf8'));
   const exactRange=(name,off,len)=>{const p=pieces.get(name).find(x=>x.o<=off&&x.o+x.b.length>=off+len);assert(p);return p.b.slice(off-p.o,off-p.o+len);};
   for(const [i,g] of additional.groups.entries()){
     const found=await client.search('security',names[i],50);assert(found.rows.some(x=>x.id===g.security_id));
     const buck=root.buckets[sha(JSON.stringify([period,g.security_id])).slice(0,2)];
     const bucket=exactRange(stem+'.directory.bin',buck.offset,buck.length);assert.equal(sha(bucket),buck.sha256);
     const rawBucket=gunzipSync(bucket);assert.equal(sha(rawBucket),buck.raw_sha256);
     const d=JSON.parse(rawBucket).find(x=>x.id===g.security_id&&x.period===period);assert.equal(d.count,g.rows);
     const pg=d.pages[0],packed=exactRange(stem+'.bin',pg.offset,pg.length);assert.equal(sha(packed),pg.sha256);
     const raw=gunzipSync(packed);assert.equal(sha(raw),pg.raw_sha256);assert.equal(sha(raw),g.first_raw_page_sha256);
     const expected=JSON.parse(raw).map(x=>{delete x.category;delete x.topic_memberships;return x;});
     const r=await client.query({kind,period,security:g.security_id,limit:100,offset:0});
     assert.equal(r.total_observed_rows,g.rows);assert.equal(r.coverage.held_error_accessions,419);assert.deepEqual(r.rows,expected);
     extraResults.push({security_id:g.security_id,source_label_prefix:names[i],observed_rows:r.total_observed_rows,exact_first_page_rows:r.rows.length,first_page_response_sha256:sha(JSON.stringify(r.rows))});
   }
 }
 let browserEvidence=null;
 if(browserRunner){
   assert(chromePath&&browserOut&&additionalDir);
   // Test-only loopback bridge. The browser never sees the signed test JWT;
   // requests are replayed to the exact fixed Worker host, not an open proxy.
   const bridgeEvents=[];
   const bridge=createServer(async(req,res)=>{
     try{
       assert.equal(req.headers.host,'127.0.0.1:'+bridge.address().port);
       assert(req.url.startsWith('/')&&!req.url.startsWith('//'));
       const signed=req.headers['x-npx-fixture-identity']==='signed';
       const h=req.headers.range?{Range:req.headers.range}:{};
       const wr=await request(host+req.url,signed?valid:'',h,req.method);
       const bytes=Buffer.from(await wr.arrayBuffer());
       for(const [k,v] of wr.headers)if(!['connection','transfer-encoding','date','server'].includes(k))res.setHeader(k,v);
       if(wr.headers.has('Content-Length'))assert.equal(wr.headers.get('Content-Length'),String(bytes.length));
       res.statusCode=wr.status;res.end(bytes);
       bridgeEvents.push({path:req.url,status:wr.status,bytes:bytes.length,signed});
     }catch(error){console.error('loopback fixture failure',error.message);if(!res.headersSent)res.writeHead(500);res.end('fixture failure');}
   });
   bridge.requestTimeout=15000;
   await new Promise((resolve,reject)=>{bridge.once('error',reject);bridge.listen(0,'127.0.0.1',resolve)});
   try{
     const args=[browserRunner,'--origin','http://127.0.0.1:'+bridge.address().port,'--chrome',chromePath,'--data',data,'--additional',additionalDir,'--out',browserOut,...(adoptionDir?['--adoption',adoptionDir]:[]),...(scopeDir?['--scopes',scopeDir]:[])];
     await new Promise((resolve,reject)=>{const proc=spawn('python',args,{stdio:['ignore','ignore','inherit'],timeout:120000});proc.on('error',reject);proc.on('exit',(code,signal)=>code===0?resolve():reject(Error('Browser test failed: '+code+' '+signal)));});
     const raw=await readFile(browserOut);const b=JSON.parse(raw);
     assert.equal(b.KDP_full_export_rows,4446);assert.equal(Object.keys(b.browser_probes).length,6);if(scopeProof)assert.equal(b.additional_scope_browser.length,scopeProof.queries.length);
     assert.equal(bridgeEvents.filter(x=>!x.signed&&x.status===403).length,2);
     assert(!bridgeEvents.some(x=>x.status===500));
     browserEvidence={sha256:sha(raw),requests:bridgeEvents.length,actual_worker_206:bridgeEvents.filter(x=>x.status===206).length,anonymous_denials:bridgeEvents.filter(x=>!x.signed&&x.status===403).length};
   }finally{await new Promise(resolve=>bridge.close(resolve));}
 }
 console.log(JSON.stringify({scope:'Actual local bundled workerd through Miniflare; synthetic signed identity/cert and investor upstream; existing retained exact immutable N-PX range bytes; no external network, hosted latency, quota or release claim',bundle_sha256:sha(await readFile(bundle)),production_compatibility_date:"2026-11-24",compatibility_date_tested:opts.compatibilityDate,legacy_exact_response_parity:after.length,flag_off_404:2,invalid_signed_or_missing_denials:negative,authorized_static:3,wrong_method_query_host_denials:3,embedded_full_hashes:17,NVDA_rows:nv.total_observed_rows,KDP_rows:kdp.total_observed_rows,KDP_full_export_rows:full.length,KDP_sequence_sha256:seq,local_first_page_ms:firstMs,local_first_page_plus_export_ms:elapsedKDP,additional_exact_issuer_queries:extraResults,browserEvidence,origin_hops:ev.origin.length,origin_206:ev.origin.filter(e=>e.status===206).length,range_reads:reads.length,range_wall_times_ms:reads.map(r=>r.ms),source_pin:idx.sha256},null,2));
}finally{await mf.dispose();}

// Actual local workerd on exact Wrangler compiler output; no remote bindings,
// no credentials, synthetic RSA/cert, fixed loopback bridge. No provider call.
import assert from 'node:assert/strict';
import {createHash,generateKeyPairSync,sign} from 'node:crypto';
import fs from 'node:fs';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {pathToFileURL} from 'node:url';
const [miniflareEntry,bundle,root,chrome,browserScript,browserOut]=process.argv.slice(2);
const {Miniflare,convertV4MiniflareOptions,Response:MFResponse}=await import(pathToFileURL(miniflareEntry));
const {PREVIEW_CANDIDATE:c}=await import(pathToFileURL(root+'/preview-candidate.mjs'));
const sha=b=>createHash('sha256').update(b).digest('hex');
const id='33333333-3333-3333-3333-333333333333',aud='synthetic-workerd-only',identity='test@example.invalid',issuer='https://aibank-ai.cloudflareaccess.com',host='https://dashboard.ainvestmentbank.ai';
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const jwk={...publicKey.export({format:'jwk'}),kid:'local-test',alg:'RS256',use:'sig'};
const enc=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
function jwt(email){const msg=enc({alg:'RS256',kid:jwk.kid})+'.'+enc({iss:issuer,aud:[aud],email,exp:Math.floor(Date.now()/1000)+600});return msg+'.'+sign('RSA-SHA256',Buffer.from(msg),privateKey).toString('base64url')}
const yes=jwt(identity),no=jwt('wrong-role@example.invalid');
let certs=0,otherOrigin=0;
const outboundService=async request=>{if(request.url===issuer+'/cdn-cgi/access/certs'){certs++;return MFResponse.json({keys:[jwk]})}otherOrigin++;throw Error('Unexpected local fixture egress')};
const opts={modules:[{type:'ESModule',path:bundle,contents:fs.readFileSync(bundle,'utf8')}],compatibilityDate:'2026-11-24',outboundService};
const bindings={CF_ACCESS_AUD:aud,ADMIN_EMAIL_SHA256:sha(identity),NPX_ADMIN_PREVIEW_ENABLED:'true',CF_VERSION_METADATA:{id}};
// Miniflare v5 migration helper used by Wrangler itself; explicit single compiled module, no discovery.
assert.equal(typeof convertV4MiniflareOptions,'function');
const make=b=>new Miniflare(convertV4MiniflareOptions({host:'127.0.0.1',port:0,...opts,bindings:b}));
let mf=make(bindings);
const dispatch=(p,t,range)=>mf.dispatchFetch(host+p,{headers:{...(t?{'Cf-Access-Jwt-Assertion':t}:{}),...(range?{Range:range}:{})}});
const body=async r=>Buffer.from(await r.arrayBuffer());
const rangeTimes=[],bridgeEvents=[];
let full=0,boundaries=0,denials=0,bytes=0;
try{
  // Workerd can differ from Node Response wrappers, notably Content-Length.
  for(const a of c.assets){
    const p='/api/npx/v1/asset/'+a.name,b=Buffer.from(c.embeddedSlice[a.name],'base64');
    assert.equal(sha(b),a.sha256);
    for(const [start,end] of [[0,a.bytes-1],[0,0],[a.bytes-1,a.bytes-1]]){
      const t=performance.now(),r=await dispatch(p,yes,'bytes='+start+'-'+end),got=await body(r);
      assert.equal(r.status,206);assert.equal(r.headers.get('x-npx-worker-version'),id);
      assert.equal(r.headers.get('content-type'),'application/octet-stream');
      assert.equal(r.headers.get('content-range'),'bytes '+start+'-'+end+'/'+a.bytes);
      assert.equal(r.headers.get('content-length'),String(end-start+1));assert.deepEqual(got,b.subarray(start,end+1));
      rangeTimes.push(performance.now()-t);bytes+=got.length;boundaries++;
    }
    full++;
    for(const t of [undefined,no]){const r=await dispatch(p,t,'bytes=0-0');assert.equal(r.status,403);assert.equal(r.headers.get('x-npx-worker-version'),null);await body(r);denials++}
  }
  const {default:template}=await import(pathToFileURL(root+'/dashboard-template.mjs'));
  let rootRes=await dispatch('/',yes);
  assert.equal(rootRes.status,200);assert.equal(await rootRes.text(),template);assert.equal(rootRes.headers.get('x-npx-worker-version'),null);
  console.log("NPX_RUNTIME_PRE_BROWSER "+JSON.stringify({compiled_sha256:sha(fs.readFileSync(bundle)),compiled_bytes:fs.statSync(bundle).size,full_assets:full,exact_ranges:boundaries,range_bytes:bytes,auth_denials:denials,incumbent_root_exact:true,other_origin_requests:otherOrigin}));
  const bridge=createServer(async(req,res)=>{
    try{
      assert.equal(req.headers.host,'127.0.0.1:'+bridge.address().port);
      assert(req.url.startsWith('/')&&!req.url.startsWith('//'));
      // Restrict to governance only; never proxy arbitrary upstream URLs.
      const url=new URL(req.url,'http://127.0.0.1:'+bridge.address().port);
      if(!url.pathname.startsWith('/CapitalSignal/corpgov/')&&!url.pathname.startsWith('/api/npx/v1/asset/')){res.writeHead(404);res.end();return}
      assert.equal(req.method,'GET');
      const signed=req.headers['x-npx-fixture-identity']==='signed';
      const start=performance.now(),wr=await dispatch(req.url,signed?yes:undefined,req.headers.range),b=await body(wr);
      if(wr.status===206){assert.equal(wr.headers.get('content-length'),String(b.length));assert.equal(wr.headers.get('x-npx-worker-version'),id)}
      for(const [k,v] of wr.headers)if(!['connection','transfer-encoding','date','server'].includes(k))res.setHeader(k,v);
      res.statusCode=wr.status;res.end(b);
      bridgeEvents.push({status:wr.status,bytes:b.length,ms:performance.now()-start,signed});
    }catch(e){console.error('loopback test-only bridge failure',e.message);if(!res.headersSent)res.writeHead(500);res.end('fixture failure')}
  });
  bridge.requestTimeout=15000;
  await new Promise((resolve,reject)=>{bridge.once('error',reject);bridge.listen(0,'127.0.0.1',resolve)});
  try{
    const url='http://127.0.0.1:'+bridge.address().port;
    let anonymous=await fetch(url+'/CapitalSignal/corpgov/');
    assert.equal(anonymous.status,403);await anonymous.arrayBuffer();
    await new Promise((resolve,reject)=>{const child=spawn('python3',[browserScript,'--origin',url,'--reader',root+'/reader.sqlite','--chrome',chrome,'--out',browserOut],{stdio:['ignore','inherit','inherit'],timeout:70000});child.once('error',reject);child.once('exit',(n,s)=>n===0?resolve():reject(Error('Chromium fixture failed '+n+' '+s)))});
    assert(!bridgeEvents.some(x=>x.status===500));
  }finally{bridge.closeAllConnections();await new Promise(resolve=>bridge.close(resolve))}
}finally{await mf.dispose()}
// Verify the gate fails with no metadata and with gate off in workerd itself.
mf=make({...bindings,CF_VERSION_METADATA:{}});
try{let r=await dispatch('/CapitalSignal/corpgov/research.html',yes);assert.equal(r.status,503);await body(r)}finally{await mf.dispose()}
mf=make({...bindings,NPX_ADMIN_PREVIEW_ENABLED:'false'});
try{let r=await dispatch('/CapitalSignal/corpgov/research.html',yes);assert.equal(r.status,404);await body(r)}finally{await mf.dispose()}
assert.equal(otherOrigin,0);
const b=JSON.parse(fs.readFileSync(browserOut,'utf8'));
assert.equal(b.page_rows_exact,205);assert.equal(b.full_export_rows_exact,205);assert.equal(b.sql_cells_compared,15170);
const p95=arr=>{const a=[...arr].sort((x,y)=>x-y);return Math.round(a[Math.ceil(a.length*.95)-1]*100)/100};
const r={compiled_sha256:sha(fs.readFileSync(bundle)),compiled_bytes:fs.statSync(bundle).size,actual_local_workerd:true,compatibility_date:opts.compatibilityDate,synthetic_metadata_binding:true,full_assets:full,exact_ranges:boundaries,range_bytes:bytes,range_local_wall_p95_ms:p95(rangeTimes),auth_denials:denials,missing_metadata_503:true,flag_off_404:true,incumbent_root_exact:true,browser_bridge_requests:bridgeEvents.length,browser_bridge_206:bridgeEvents.filter(x=>x.status===206).length,browser_bridge_206_bytes:bridgeEvents.filter(x=>x.status===206).reduce((a,x)=>a+x.bytes,0),browser_bridge_denials:bridgeEvents.filter(x=>x.status===403).length,browser_bridge_local_wall_p95_ms:p95(bridgeEvents.map(x=>x.ms)),synthetic_cert_reads:certs,other_origin_requests:otherOrigin,browser:b,hosted_acceptance:false,canonical_admission:false};
console.log('NPX_WORKERD_RECEIPT '+JSON.stringify(r));

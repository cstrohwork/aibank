import {createHash,generateKeyPairSync,sign} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {gzipSync} from 'node:zlib';
const [bundle,root]=process.argv.slice(2);
const h=b=>createHash('sha256').update(b).digest('hex');
const bytes=readFileSync(bundle);
const {default:worker}=await import(pathToFileURL(bundle));
const {PREVIEW_CANDIDATE:c}=await import(pathToFileURL(root+'/preview-candidate.mjs'));
const {default:incumbent}=await import(pathToFileURL(root+'/current-worker.mjs'));
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const jwk={...publicKey.export({format:'jwk'}),kid:'local-test',alg:'RS256',use:'sig'};
const aud='synthetic-dry-run-only',identity='test@example.invalid',issuer='https://aibank-ai.cloudflareaccess.com',host='https://dashboard.ainvestmentbank.ai';
const id='33333333-3333-3333-3333-333333333333';
const env={CF_ACCESS_AUD:aud,ADMIN_EMAIL_SHA256:h(identity),NPX_ADMIN_PREVIEW_ENABLED:'true',CF_VERSION_METADATA:{id}};
const enc=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
function jwt(email){const msg=enc({alg:'RS256',kid:jwk.kid})+'.'+enc({iss:issuer,aud:[aud],email,exp:Math.floor(Date.now()/1000)+600});return msg+'.'+sign('RSA-SHA256',Buffer.from(msg),privateKey).toString('base64url')}
const yes=jwt(identity),no=jwt('wrong-role@example.invalid');
let reads=0,origins=0;
const f=async u=>{if(u===issuer+'/cdn-cgi/access/certs'){reads++;return Response.json({keys:[jwk]})}origins++;throw Error('unexpected origin')};
const request=(p,t,range)=>new Request(host+p,{headers:{...(t?{'Cf-Access-Jwt-Assertion':t}:{}),...(range?{Range:range}:{})}});
const get=(p,t,range,e=env)=>worker.fetch(request(p,t,range),e,f);
const body=r=>r.arrayBuffer().then(Buffer.from);
let observations=0,full=0,rangeBytes=0;
for(const a of c.assets){
  const p='/api/npx/v1/asset/'+a.name,b=Buffer.from(c.embeddedSlice[a.name],'base64');
  assert.equal(h(b),a.sha256);
  for(const [start,end] of [[0,a.bytes-1],[0,0],[a.bytes-1,a.bytes-1]]){
    const r=await get(p,yes,'bytes='+start+'-'+end);
    assert.equal(r.status,206);assert.equal(r.headers.get('x-npx-worker-version'),id);assert.equal(r.headers.get('content-range'),'bytes '+start+'-'+end+'/'+a.bytes);
    assert.equal(r.headers.get('content-length'),String(end-start+1));assert.deepEqual(await body(r),b.subarray(start,end+1));
    observations++;rangeBytes+=end-start+1;
  } full++;
  for(const t of [undefined,no]){const r=await get(p,t,'bytes=0-0');assert.equal(r.status,403);assert.equal(r.headers.get('x-npx-worker-version'),null);observations++}
}
for(const [name,src] of Object.entries(c.staticText)){
  const p='/CapitalSignal/corpgov/'+name,r=await get(p,yes);
  assert.equal(r.status,200);assert.equal(r.headers.get('x-npx-worker-version'),id);assert.equal(await r.text(),src);observations++;
}
let p='/CapitalSignal/corpgov/research.html';assert.equal((await get(p,yes,undefined,{...env,CF_VERSION_METADATA:undefined})).status,503);observations++;
assert.equal((await get(p,yes,undefined,{...env,NPX_ADMIN_PREVIEW_ENABLED:'false'})).status,404);observations++;
const current=await incumbent.fetch(request('/',yes),env,f),same=await get('/',yes);assert.equal(same.status,current.status);assert.deepEqual(await body(same),await body(current));assert.deepEqual([...same.headers],[...current.headers]);observations++;
assert.equal(origins,0);
assert.ok(bytes.length<64*1024*1024);
console.log('NPX_COMPILED_RECEIPT '+JSON.stringify({bundle_bytes:bytes.length,bundle_sha256:h(bytes),gzip_bytes:gzipSync(bytes).length,full_assets:full,exact_range_responses:full*3,range_bytes:rangeBytes,observations,synthetic_cert_reads:reads,other_origin_requests:origins,hosted_acceptance:false,canonical_admission:false,provider_upload:false}));

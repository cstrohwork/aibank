// Exact actual old/new operator binding serialization crossed with exact
// retained local Worker source and current Watch template. No real network.
import assert from 'node:assert/strict';
import {createHash, webcrypto} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {resolve,join} from 'node:path';
if(!globalThis.crypto)globalThis.crypto=webcrypto;
let attemptedRealNetwork=0;
globalThis.fetch=async()=>{attemptedRealNetwork++;throw Error('Network disabled');};
const [folder,oldPath,newPath]=process.argv.slice(2);
const imp=n=>import(pathToFileURL(resolve(folder,n)).href);
const [worker,incumbent,html,{PREVIEW_CANDIDATE:witness}]=await Promise.all([
 imp('worker.mjs'),imp('current-worker.mjs'),imp('dashboard-template.mjs'),imp('preview-candidate.mjs')]);
const [oldConfig,newConfig]=await Promise.all([oldPath,newPath].map(async p=>JSON.parse(await readFile(p,'utf8'))));
const digest=b=>createHash('sha256').update(b).digest('hex');
assert.equal(oldConfig.candidate_source_sha256,digest(await readFile(join(folder,'worker.mjs'))));
assert.equal(newConfig.candidate_source_sha256,oldConfig.candidate_source_sha256);
const pair=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
const key={...await crypto.subtle.exportKey('jwk',pair.publicKey),kid:'binding-test-key',alg:'RS256',use:'sig'};
const enc=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
const admin='binding-admin@example.invalid',nonadmin='binding-nonadmin@example.invalid';
const base={CF_ACCESS_AUD:'local-binding-audience',ADMIN_EMAIL_SHA256:digest(admin)};
const cid='22222222-2222-4222-8222-222222222222';
function fromPayload(config) {
 const env={};
 for(const b of config.bindings){
  assert.equal(b.name in env,false);
  if(b.type==='inherit'){assert.equal(b.version_id,config.synthetic_incumbent);assert.ok(b.name in base);env[b.name]=base[b.name];}
  else if(b.type==='version_metadata'){assert.equal(b.name,'CF_VERSION_METADATA');env[b.name]={id:cid};}
  else if(b.type==='plain_text'){assert.equal(b.name,'NPX_ADMIN_PREVIEW_ENABLED');env[b.name]=b.text;}
  else throw Error('Unexpected binding type');
 }
 return env;
}
const oldEnv=fromPayload(oldConfig),newEnv=fromPayload(newConfig);
assert.equal('NPX_ADMIN_PREVIEW_ENABLED' in oldEnv,false);
assert.equal(newEnv.NPX_ADMIN_PREVIEW_ENABLED,'true');
assert.deepEqual({...newEnv,NPX_ADMIN_PREVIEW_ENABLED:undefined},{...oldEnv,NPX_ADMIN_PREVIEW_ENABLED:undefined});
async function sign(email){
 const s=enc({alg:'RS256',kid:key.kid})+'.'+enc({iss:'https://aibank-ai.cloudflareaccess.com',aud:[base.CF_ACCESS_AUD],email,exp:Math.floor(Date.now()/1000)+300});
 return s+'.'+Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',pair.privateKey,Buffer.from(s))).toString('base64url');
}
const tokens={admin:await sign(admin),nonadmin:await sign(nonadmin)};
let certReads=0,otherFetches=0,calls=0;
async function upstream(url,opts){
 assert.equal(opts.redirect,'manual');
 if(url==='https://aibank-ai.cloudflareaccess.com/cdn-cgi/access/certs'){certReads++;return Response.json({keys:[key]});}
 otherFetches++;throw Error('Unexpected fetch');
}
const obs={};
const site='/CapitalSignal/corpgov/',asset='/api/npx/v1/asset/serving-index.json';
async function check(name,mod,env,path,status,role='admin',range){
 calls++;
 let r=await mod.default.fetch(new Request('https://dashboard.ainvestmentbank.ai'+path,{headers:{...(role?{'Cf-Access-Jwt-Assertion':tokens[role]}:{}),...(range?{Range:range}:{})}}),env,upstream);
 assert.equal(r.status,status,name);
 const b=Buffer.from(await r.arrayBuffer());
 obs[name]={status,bytes:b.length,sha256:digest(b),version_marker:r.headers.get('X-NPX-Worker-Version')};
 return {r,b};
}
for(const [mod,env,tag] of [[incumbent,base,'incumbent'],[worker,oldEnv,'old'],[worker,newEnv,'new']]){
 const x=await check(tag+'_root',mod,env,'/',200);
 assert.equal(x.b.toString(),html.default);
}
await check('old_serialized_page',worker,oldEnv,site,404);
await check('old_serialized_asset',worker,oldEnv,asset,404,'admin','bytes=0-0');
const x=await check('fixed_serialized_page',worker,newEnv,site,200);
assert.equal(x.b.toString(),witness.staticText['research.html']);
assert.equal(x.r.headers.get('X-NPX-Worker-Version'),cid);
const a=witness.assets.find(a=>a.name==='serving-index.json');
const b=Buffer.from(witness.embeddedSlice[a.name],'base64');
assert.equal(digest(b),a.sha256);
const r=await check('fixed_serialized_asset',worker,newEnv,asset,206,'admin','bytes=0-'+(b.length-1));
assert.deepEqual(r.b,b);
assert.equal(r.r.headers.get('Content-Range'),'bytes 0-'+(b.length-1)+'/'+b.length);
assert.equal(r.r.headers.get('X-NPX-Worker-Version'),cid);
for(const [tag,value] of [['uppercase','TRUE'],['boolean',true],['false','false']]){
 await check(tag+'_page',worker,{...newEnv,NPX_ADMIN_PREVIEW_ENABLED:value},site,404);
}
for(const [tag,role] of [['anonymous',null],['nonadmin','nonadmin']]){
 for(const [name,path] of [['root','/'],['page',site],['asset',asset]]){
  await check(tag+'_'+name,worker,newEnv,path,403,role);
 }
}
assert.equal(attemptedRealNetwork,0);assert.equal(otherFetches,0);
console.log(JSON.stringify({schema:'npx-operator-binding-runtime-local-v1',source_sha256:oldConfig.candidate_source_sha256,
 contract_sha256:newConfig.contract_sha256,checks:obs,requests:calls,synthetic_certificate_reads:certReads,
 real_network:attemptedRealNetwork,production:false,provider_version_created:false,canonical_admission:false,
 exact_asset_readback:true,retained_witness_only:true},null,2));

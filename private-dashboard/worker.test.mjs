import test from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import worker, { authenticate } from './worker.mjs';
if (!globalThis.crypto) globalThis.crypto = webcrypto;
const now = 1800000000;
const env = { CF_ACCESS_AUD: 'test-audience', ADMIN_EMAIL: 'admin@example.invalid' };
const issuer = 'https://aibank-ai.cloudflareaccess.com';
const pair = await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
const jwk = {...await crypto.subtle.exportKey('jwk',pair.publicKey),kid:'test-key',alg:'RS256',use:'sig'};
const enc = x=>Buffer.from(JSON.stringify(x)).toString('base64url');
const claims = {iss:issuer,aud:[env.CF_ACCESS_AUD],email:env.ADMIN_EMAIL,exp:now+60};
async function token(overrides={},header={}) {
 const data=enc({alg:'RS256',kid:'test-key',...header})+'.'+enc({...claims,...overrides});
 return data+'.'+Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',pair.privateKey,Buffer.from(data))).toString('base64url');
}
const keys=async (url,opts)=>{assert.equal(url,issuer+'/cdn-cgi/access/certs');assert.equal(opts.redirect,'manual');return Response.json({keys:[jwk]});};
test('valid signed JWT',async()=>assert.equal(await authenticate(await token(),env,keys,now),true));
for(const [name,override] of Object.entries({issuer:{iss:'https://wrong.invalid'},audience:{aud:['wrong']},expired:{exp:now},future:{nbf:now+1},email:{email:'other@example.invalid'}})){
 test('reject '+name,async()=>assert.equal(await authenticate(await token(override),env,keys,now),false));
}
test('reject wrong algorithm and unknown key',async()=>{
 for(const h of [{alg:'none'},{kid:'unknown'},{crit:['x']}]) assert.equal(await authenticate(await token({},h),env,keys,now),false);
});
test('reject tampered payload and missing config',async()=>{
 const t=await token(); const [h,p,s]=t.split('.');
 assert.equal(await authenticate(h+'.'+enc({...claims,exp:now+999})+'.'+s,env,keys,now),false);
 assert.equal(await authenticate(t,{},keys,now),false);
 assert.equal(await authenticate(null,env,keys,now),false);
});
test('fail closed on certificate outage or duplicate key',async()=>{
 const t=await token();
 assert.equal(await authenticate(t,env,async()=>{throw Error('offline')},now),false);
 assert.equal(await authenticate(t,env,async()=>Response.json({keys:[jwk,jwk]}),now),false);
});
test('require signed authorized assertion before fetching dashboard data',async()=>{
 const root='https://dashboard.ainvestmentbank.ai/';
 const noFetch=async()=>{throw Error('unexpected fetch');};
 assert.equal((await worker.fetch(new Request('https://alternate.invalid/'),env,noFetch)).status,404);
 assert.equal((await worker.fetch(new Request(root),env,noFetch)).status,403);
 assert.equal((await worker.fetch(new Request(root,{headers:{'Cf-Access-Jwt-Assertion':'invalid'}}),env,noFetch)).status,403);
 const exp=Math.floor(Date.now()/1000)+60;
 const signed=await token({exp});
 const fetcher=async(url,opts)=>url===issuer+'/cdn-cgi/access/certs'?keys(url,opts):Response.json({workflow_runs:[]});
 const r=await worker.fetch(new Request(root+'?login=1',{headers:{'Cf-Access-Jwt-Assertion':signed}}),env,fetcher);
 assert.equal(r.status,200);assert.equal(r.headers.get('Cache-Control'),'no-store');
 const html=await r.text();
 assert.match(html,/id="workflowRows"/); assert.match(html,/id="secArchived"/); assert.match(html,/Skunkworks/);
 assert.equal((await worker.fetch(new Request(root,{method:"POST"}),env,noFetch)).status,405);
 assert.equal((await worker.fetch(new Request(root+"other"),env,noFetch)).status,404);
 const denied=await token({exp,email:'other@example.invalid'});
 assert.equal((await worker.fetch(new Request(root,{headers:{'Cf-Access-Jwt-Assertion':denied}}),env,noFetch)).status,403);
});

test('pinned administrator digest accepts only matching signed identity',async()=>{
 const digest=Buffer.from(await crypto.subtle.digest('SHA-256',Buffer.from(env.ADMIN_EMAIL))).toString('hex');
 const pinned={CF_ACCESS_AUD:env.CF_ACCESS_AUD,ADMIN_EMAIL_SHA256:digest};
 assert.equal(await authenticate(await token(),pinned,keys,now),true);
 assert.equal(await authenticate(await token({email:'other@example.invalid'}),pinned,keys,now),false);
 assert.equal(await authenticate(await token(),{...pinned,ADMIN_EMAIL_SHA256:'0'.repeat(64)},keys,now),false);
});

test('production fetch is called with its required global receiver', async()=>{
  const old=globalThis.fetch;
  let certCalls=0;
  globalThis.fetch=async function(url,opts){
    assert.equal(this,globalThis,'runtime fetch must retain globalThis receiver');
    certCalls++;
    return keys(url,opts);
  };
  try {
    assert.equal(await authenticate(await token(),env,undefined,now),true);
    const signed=await token({exp:Math.floor(Date.now()/1000)+60});
    const response=await worker.fetch(new Request('https://dashboard.ainvestmentbank.ai/',{headers:{'Cf-Access-Jwt-Assertion':signed}}),env,{});
    assert.equal(response.status,200);
    assert.equal(certCalls,2);
  } finally { globalThis.fetch=old; }
});
test('certificate transport exceptions remain fail closed and diagnose stage',async()=>{
  const reasons=[];
  assert.equal(await authenticate(await token(),env,async()=>{throw new TypeError('test-only');},now,r=>reasons.push(r)),false);
  assert.deepEqual(reasons,['validation_exception_certificate_fetch']);
});

test('legacy Worker compatibility rejects redirect:error; manual mode still rejects 3xx without following',async()=>{
  const t=await token();
  let calls=0;
  const legacy=async(url,opts)=>{
    calls++;
    if(opts.redirect==='error') throw new TypeError('unsupported redirect mode');
    assert.equal(opts.redirect,'manual');
    return keys(url,opts);
  };
  assert.equal(await authenticate(t,env,legacy,now),true);
  const reasons=[];
  const redirect=async(url,opts)=>{
    calls++;
    assert.equal(url,issuer+'/cdn-cgi/access/certs');
    assert.equal(opts.redirect,'manual');
    return new Response(null,{status:302,headers:{location:'https://untrusted.example.invalid/certs'}});
  };
  assert.equal(await authenticate(t,env,redirect,now,r=>reasons.push(r)),false);
  assert.deepEqual(reasons,['certificate_fetch']);
  assert.equal(calls,2);
});

test('private public-evidence routes enforce signed admin; fixed upstream, no forwarding or redirects',async()=>{
 const root='https://dashboard.ainvestmentbank.ai/dashboard-evidence/ownership/';
 const exp=Math.floor(Date.now()/1000)+60;
 const signed=await token({exp});
 let calls=[];
 const evidence=async (url,opts)=>{
   if(url===issuer+'/cdn-cgi/access/certs')return keys(url,opts);
   calls.push(url);assert.deepEqual(opts,{redirect:'manual'});
   return Response.json({release_id:'test-release'});
 };
 const req=(suffix,bearer)=>new Request(root+suffix,{headers:bearer?{'Cf-Access-Jwt-Assertion':bearer,'Authorization':'Bearer must-not-forward'}:{}});
 assert.equal((await worker.fetch(req('coverage'),env,evidence)).status,403);
 assert.equal(calls.length,0);
 assert.equal((await worker.fetch(req('unknown',signed),env,evidence)).status,404);
 assert.equal((await worker.fetch(req('coverage?url=https://untrusted.invalid',signed),env,evidence)).status,400);
 assert.equal(calls.length,0);
 for(const [path,expected] of [['coverage','https://capitalsignal-ownership-pilot.cstrohwork.workers.dev/ownership/v1/coverage?include_counts=1'],['market-manifest','https://capitalsignal-ownership-pilot.cstrohwork.workers.dev/ownership/v2/manifest']]){
 const r=await worker.fetch(req(path,signed),env,evidence);
 assert.equal(r.status,200);assert.equal(r.headers.get('Cache-Control'),'no-store');assert.equal(calls.at(-1),expected);assert.deepEqual(await r.json(),{release_id:'test-release'});
 }
 for(const response of [new Response(null,{status:302,headers:{location:'https://untrusted.invalid'}}),new Response('not json'),Response.json({oversize:'x'.repeat(1024*1024)})]){
  const r=await worker.fetch(req('coverage',signed),env,(url,opts)=>url===issuer+'/cdn-cgi/access/certs'?keys(url,opts):response);
  assert.equal(r.status,503);
 }
});
test('generated private dashboard contains current public dashboard and safe data/navigation mapping',async()=>{
 const {readFileSync}=await import('node:fs');
 const {renderPrivateDashboard}=await import('./generate-dashboard.mjs');
 const {default:actual}=await import('./dashboard-template.mjs');
 const source=readFileSync(new URL('../CapitalSignal/workerdashboard/index.html',import.meta.url),'utf8');
 assert.equal(actual,renderPrivateDashboard(source));
 assert.match(actual,/Production database releases/);
 assert.match(actual,/December 22 owner priority/);
 assert.match(actual,/https:\/\/ainvestmentbank\.ai\/CapitalSignal\/ownership\//);
 assert.match(actual,/https:\/\/raw\.githubusercontent\.com\/cstrohwork\/aibank_public\/main\/CapitalSignal\/data\//);
 assert.match(actual,/\/dashboard-evidence\/ownership\/market-manifest/);
 assert.doesNotMatch(actual,/href="\.\.\/|href="\/CapitalSignal\/|["']\.\.\/data\//);
 const vm=await import('node:vm');
 for(const match of actual.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi))new vm.Script(match[1]);
});

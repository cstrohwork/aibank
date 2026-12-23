import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {makeWorker} from './worker.mjs';
import {verifyStripe,receiveWebhook,reconcileOne} from './billing.mjs';
const now=1800000000;
const issuer='https://identity.example/';
const envBase={OIDC_ISSUER:issuer,OIDC_AUDIENCE:'https://api.example',OIDC_CLIENT_ID:'browser-client',API_ORIGIN:'https://api.example',APP_ORIGIN:'https://app.example'};
const keys=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
const jwk={...await crypto.subtle.exportKey('jwk',keys.publicKey),kid:'test-key',alg:'RS256',use:'sig'};
const b64=v=>Buffer.from(JSON.stringify(v)).toString('base64url');
async function token(changes={},header={}){
  const claims={iss:issuer,aud:envBase.OIDC_AUDIENCE,azp:envBase.OIDC_CLIENT_ID,sub:'auth0|one',org_id:'org_One',scope:'read:capital-signal',iat:now-10,exp:now+120,...changes};
  const data=b64({alg:'RS256',kid:'test-key',...header})+'.'+b64(claims);
  return data+'.'+Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',keys.privateKey,Buffer.from(data))).toString('base64url');
}
function setup(){
  const sqlite=new DatabaseSync(':memory:');sqlite.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'));
  sqlite.exec(`INSERT INTO organizations(org_id,enabled) VALUES('org_One',1),('org_Two',1);
  INSERT INTO memberships VALUES('org_One','${issuer}','auth0|one',1),('org_Two','${issuer}','auth0|two',1);
  INSERT INTO product_grants VALUES('org_One','ownership','manual',1,0,NULL),('org_Two','fundamentals','manual',1,0,NULL);`);
  const db={
    withSession(mode){assert.equal(mode,'first-primary');return this;},
    prepare(sql){return {bind(...args){const s=sqlite.prepare(sql);return {
      first:async()=>s.get(...args),run:async()=>({meta:{changes:s.run(...args).changes}}),
      raw:()=>s.run(...args)
    };}};},
    batch:async statements=>{sqlite.exec('BEGIN');try{const results=statements.map(s=>({meta:{changes:s.raw().changes}}));sqlite.exec('COMMIT');return results;}catch(e){sqlite.exec('ROLLBACK');throw e;}}
  };
  let forwarded=[];
  const service={fetch:async r=>{forwarded.push(r);return new Response(JSON.stringify({ok:true}),{headers:{'Content-Type':'application/json','Cache-Control':'public,max-age=3600','Set-Cookie':'untrusted=1'}})}};
  const env={...envBase,ENTITLEMENTS_DB:db,READ_RATE_LIMITER:{limit:async()=>({success:true})},OWNERSHIP:service,FUNDAMENTALS:service,STRIPE_MODE:'test',STRIPE_WEBHOOK_SECRET:'whsec_fixture',STRIPE_API_KEY:'rk_test_fixture',BILLING_ORIGIN:'https://billing.example'};
  const worker=makeWorker({now,fetcher:async()=>Response.json({keys:[jwk]})});
  return {sqlite,env,forwarded,worker,request:async(o={})=>{
    const {jwt=await token(),path='/v1/ownership/positions?ticker=NVDA&lane=firm',...opts}=o;
    return worker.fetch(new Request('https://api.example'+path,{...opts,headers:{...(jwt?{Authorization:'Bearer '+jwt}:{}),...opts.headers}}),env);
  }};
}
test('authorized ownership request; no client auth or response cookies are forwarded/cached',async()=>{
  const s=setup();const r=await s.request({headers:{Cookie:'customer=secret','X-Tenant':'org_Two'}});
  assert.equal(r.status,200);assert.equal(s.forwarded.length,1);
  assert.equal(s.forwarded[0].url,'https://internal.invalid/ownership/v1/positions?ticker=NVDA&lane=firm');
  assert.equal(s.forwarded[0].headers.get('Authorization'),null);assert.equal(s.forwarded[0].headers.get('Cookie'),null);
  assert.equal(r.headers.get('Set-Cookie'),null);assert.equal(r.headers.get('Cache-Control'),'private, no-store');
  assert.equal((await s.request({path:'/v1/ownership/positions?ticker=KDP&lane=fund'})).status,200);
});
test('anonymous, invalid signature, expiry, issuer, audience, client, missing scope, organization and algorithm rejected',async()=>{
  const s=setup();const signed=await token();const signature=signed.split('.').at(-1);
  for(const jwt of [null,'bogus',signed.slice(0,-signature.length)+(signature[0]==='A'?'B':'A')+signature.slice(1),await token({exp:now}),await token({iss:'https://evil.example/'}),await token({aud:'other'}),await token({azp:'other'}),await token({scope:''}),await token({org_id:undefined}),await token({sub:'abc@clients'}),await token({nbf:now+1}),await token({exp:now+7200}),await token({}, {alg:'none'}),await token({}, {jku:'https://evil.example'})])assert.equal((await s.request({jwt})).status,401);
  assert.equal(s.forwarded.length,0);
});
test('org membership, tier, license expiration and revocation enforced even with valid token',async()=>{
  const s=setup();assert.equal((await s.request({jwt:await token({org_id:'org_Two'})})).status,403);
  assert.equal((await s.request({path:'/v1/fundamentals/summary?cik=0001418135'})).status,403);
  assert.equal((await s.request({path:'/v1/fundamentals/summary?cik=0001418135',jwt:await token({org_id:'org_Two',sub:'auth0|two'})})).status,200);
  s.sqlite.exec("UPDATE product_grants SET ends_at=1800000000 WHERE org_id='org_One'");assert.equal((await s.request()).status,403);
  s.sqlite.exec("UPDATE product_grants SET ends_at=NULL WHERE org_id='org_One'; UPDATE memberships SET enabled=0 WHERE org_id='org_One'");assert.equal((await s.request()).status,403);
});
test('unapproved host, arbitrary paths, write, unknown origin denied; allowed preflight only',async()=>{
  const s=setup();assert.equal((await s.worker.fetch(new Request('https://other.example/v1/ownership/positions'),s.env)).status,404);
  assert.equal((await s.request({path:'/admin'})).status,404);
  assert.equal((await s.request({method:'POST'})).status,405);
  assert.equal((await s.request({headers:{Origin:'https://evil.example'}})).status,403);
  assert.equal((await s.request({jwt:null,method:'OPTIONS',headers:{Origin:'https://app.example','Access-Control-Request-Method':'GET'}})).status,204);
  assert.equal(s.forwarded.length,0);
});
test('per-member rate limiter denies before data access',async()=>{const s=setup();s.env.READ_RATE_LIMITER.limit=async()=>({success:false});assert.equal((await s.request()).status,429);assert.equal(s.forwarded.length,0);});
test('configuration, unavailable database and missing backend fail closed',async()=>{
  const s=setup();delete s.env.ENTITLEMENTS_DB;assert.equal((await s.request()).status,503);
  s.env.ENTITLEMENTS_DB={prepare(){throw Error('unavailable')}};assert.equal((await s.request()).status,503);
  const t=setup();delete t.env.OWNERSHIP;assert.equal((await t.request()).status,503);
});
async function signature(raw,time=now){
  const key=await crypto.subtle.importKey('raw',Buffer.from('whsec_fixture'),{name:'HMAC',hash:'SHA-256'},false,['sign']);
  return 't='+time+',v1='+Buffer.from(await crypto.subtle.sign('HMAC',key,Buffer.concat([Buffer.from(time+'.'),raw]))).toString('hex');
}
test('signed Stripe event invalidates stale paid access, rejects tamper/expiry/wrong mode',async()=>{
  const s=setup();s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A',billing_state='current',billing_valid_until=1800000900 WHERE org_id='org_One'; DELETE FROM product_grants WHERE org_id='org_One'; INSERT INTO product_grants VALUES('org_One','ownership','stripe',1,0,NULL)");
  const raw=Buffer.from(JSON.stringify({object:'event',livemode:false,type:'entitlements.active_entitlement_summary.updated',data:{object:{customer:'cus_A'}}}));
  const req=async(body=raw,sig)=>new Request('https://billing.example/stripe/events',{method:'POST',body,headers:{'Stripe-Signature':sig??await signature(raw)}});
  assert.equal((await s.request()).status,200);
  assert.equal(await verifyStripe(raw,await signature(raw,now-301),'whsec_fixture',now),false);
  assert.equal((await receiveWebhook(await req(Buffer.concat([raw,Buffer.from(' ')])),s.env,now)).status,400);
  const wrong=Buffer.from(JSON.stringify({object:'event',livemode:true}));assert.equal((await receiveWebhook(await req(wrong,await signature(wrong)),s.env,now)).status,400);
  assert.equal((await receiveWebhook(await req(),s.env,now)).status,204);
  assert.equal((await s.request()).status,403);
  assert.equal((await receiveWebhook(await req(),s.env,now)).status,204);
  assert.equal(s.sqlite.prepare("SELECT billing_revision FROM organizations WHERE org_id='org_One'").get().billing_revision,2);
});
test('fresh provider reconciliation grants only mapped products and cancellation revokes',async()=>{
  const s=setup();s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A',billing_state='pending' WHERE org_id='org_One'; DELETE FROM product_grants WHERE org_id='org_One'");
  const org=()=>s.sqlite.prepare("SELECT * FROM organizations WHERE org_id='org_One'").get();
  const active=[{id:'ent_test_1',object:'entitlements.active_entitlement',lookup_key:'capital-signal-ownership',livemode:false},
  {id:'ent_test_2',object:'entitlements.active_entitlement',lookup_key:'unknown-product',livemode:false}];
  const fetcher=async url=>{assert.equal(url.origin,'https://api.stripe.com');return Response.json({object:'list',has_more:false,data:active});};
  assert.equal(await reconcileOne(s.env,org(),{fetcher,clock:()=>now}),true);
  assert.equal((await s.request()).status,200);assert.equal((await s.request({path:'/v1/fundamentals/summary'})).status,403);
  active.length=0;
  assert.equal(await reconcileOne(s.env,org(),{fetcher,clock:()=>now}),true);assert.equal((await s.request()).status,403);
});
test('concurrent webhook revision and provider failure never grant stale access',async()=>{
  const s=setup();s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A',billing_state='pending' WHERE org_id='org_One'; DELETE FROM product_grants WHERE org_id='org_One'");
  const org=()=>s.sqlite.prepare("SELECT * FROM organizations WHERE org_id='org_One'").get();
  const fetcher=async()=>{s.sqlite.exec("UPDATE organizations SET billing_revision=billing_revision+1 WHERE org_id='org_One'");return Response.json({object:'list',has_more:false,data:[{id:'ent_test_1',object:'entitlements.active_entitlement',lookup_key:'capital-signal-ownership',livemode:false}]});};
  assert.equal(await reconcileOne(s.env,org(),{fetcher,clock:()=>now}),false);assert.equal((await s.request()).status,403);
  await assert.rejects(reconcileOne(s.env,org(),{fetcher:async()=>new Response(null,{status:503}),clock:()=>now}));
  assert.equal((await s.request()).status,403);
});

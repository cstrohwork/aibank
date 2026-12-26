import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync,backup} from 'node:sqlite';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {makeWorker,authenticate,entitled} from './worker.mjs';
import {verifyStripe,receiveWebhook,reconcileOne} from './billing.mjs';
import {checkDenial} from './probe-live.mjs';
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
function setup(restored,mode='staging',deps={}){
  const sqlite=restored??new DatabaseSync(':memory:');sqlite.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'));
  if(!restored)sqlite.exec(`INSERT INTO access_environment VALUES(1,'${mode}');
  INSERT INTO organizations(org_id,enabled) VALUES('org_One',1),('org_Two',1);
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
  const env={...envBase,CS13_ENVIRONMENT:mode,ENTITLEMENTS_DB:db,READ_RATE_LIMITER:{limit:async()=>({success:true})},OWNERSHIP:service,FUNDAMENTALS:service,STRIPE_MODE:'test',STRIPE_WEBHOOK_SECRET:'whsec_fixture',STRIPE_API_KEY:'rk_test_fixture',BILLING_ORIGIN:'https://billing.example'};
  const worker=makeWorker({now,fetcher:async()=>Response.json({keys:[jwk]}),...deps});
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
  const s=setup();s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A' WHERE org_id='org_One'; UPDATE organizations SET billing_state='current',billing_valid_until=1800000900 WHERE org_id='org_One'; DELETE FROM product_grants WHERE org_id='org_One'; INSERT INTO product_grants VALUES('org_One','ownership','stripe',1,0,NULL)");
  const raw=Buffer.from(JSON.stringify({id:'evt_test_1',object:'event',livemode:false,type:'entitlements.active_entitlement_summary.updated',data:{object:{customer:'cus_A'}}}));
  const req=async(body=raw,sig)=>new Request('https://billing.example/stripe/events',{method:'POST',body,headers:{'Stripe-Signature':sig??await signature(raw)}});
  assert.equal((await s.request()).status,200);
  assert.equal(await verifyStripe(raw,await signature(raw,now-301),'whsec_fixture',now),false);
  assert.equal((await receiveWebhook(await req(Buffer.concat([raw,Buffer.from(' ')])),s.env,now)).status,400);
  const wrong=Buffer.from(JSON.stringify({object:'event',livemode:true}));assert.equal((await receiveWebhook(await req(wrong,await signature(wrong)),s.env,now)).status,400);
  assert.equal((await receiveWebhook(await req(),s.env,now)).status,204);
  assert.equal((await s.request()).status,403);
  assert.equal((await receiveWebhook(await req(),s.env,now)).status,204);
  assert.equal(s.sqlite.prepare("SELECT billing_revision FROM organizations WHERE org_id='org_One'").get().billing_revision,2);
  assert.equal(s.sqlite.prepare('SELECT count(*) AS n FROM stripe_webhook_events').get().n,1);
  // A valid redelivery after reconciliation cannot deny freshly verified grants.
  const org=s.sqlite.prepare("SELECT * FROM organizations WHERE org_id='org_One'").get();
  assert.equal(await reconcileOne(s.env,org,{fetcher:async()=>Response.json({object:'list',has_more:false,data:[{id:'ent_test_1',object:'entitlements.active_entitlement',lookup_key:'capital-signal-ownership',livemode:false}]}),clock:()=>now}),true);
  assert.equal((await s.request()).status,200);
  assert.equal((await receiveWebhook(await req(),s.env,now)).status,204);
  assert.equal((await s.request()).status,200);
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
test('known contract queries work; duplicate, cross-tenant, control and unexpected query fields are never forwarded',async()=>{
  const s=setup();
  for(const suffix of ['&org_id=org_Two','&tenant=org_Two','&ticker=AAPL','&%74icker=AAPL','&limit=','&cursor=%00','&cursor=%ZZ','&cursor=%FF','&redirect=https://evil.example']){
    assert.equal((await s.request({path:'/v1/ownership/positions?ticker=NVDA&lane=firm'+suffix})).status,400,suffix);
  }
  assert.equal((await s.request({path:'/v1/ownership/coverage?include_counts=1'})).status,200);
  assert.equal((await s.request({path:'/v1/ownership/reporters?lane=firm&q=JPMorgan'})).status,200);
  assert.equal((await s.request({path:'/v1/ownership/positions?reporter_id=cik%3A0000009631&lane=firm&release_id=release-a&cursor=abc'})).status,200);
  assert.equal(s.forwarded.length,3);
  assert.equal(s.forwarded.at(-1).redirect,'manual');
  const jwt=await token({org_id:'org_Two',sub:'auth0|two'});
  assert.equal((await s.request({jwt,path:'/v1/fundamentals/summary?cik=0001418135&frequency=annual'})).status,200);
  assert.equal((await s.request({jwt,path:'/v1/fundamentals/coverage?org_id=org_One'})).status,400);
  assert.equal((await s.request({jwt,path:'/v1/fundamentals/summary?cik=0001418135&%63ik=0000320193'})).status,400);
  assert.equal(s.forwarded.length,4);
});
test('safe error status, redirect rejection, strict JSON and response size boundaries',async()=>{
  const s=setup();
  for(const status of [400,404,409,413,302,206,500]){
    s.env.OWNERSHIP={fetch:async()=>new Response('private upstream details',{status,headers:{Location:'https://elsewhere.example', 'Set-Cookie':'private=1'}})};
    const result=await s.request();assert.equal(result.status,[400,404,409,413].includes(status)?status:503);
    assert.equal(result.headers.get('Location'),null);assert.equal(result.headers.get('Set-Cookie'),null);
    assert.ok(!(await result.text()).includes('private upstream details'));
  }
  for(const response of [new Response('{}',{headers:{'Content-Type':'application/jsonp'}}),new Response('not JSON',{headers:{'Content-Type':'application/json'}}),new Response('null',{headers:{'Content-Type':'application/json'}}),new Response('{}'.repeat(1048577),{headers:{'Content-Type':'application/json'}}),new Response('{}',{headers:{'Content-Type':'application/json','Content-Length':'2097153'}})]){
    s.env.OWNERSHIP={fetch:async()=>response};assert.equal((await s.request()).status,503);
  }
});
test('JWT grant type, org name, maximum lifetime and ID-token audience fail closed',async()=>{
  const s=setup();
  for(const jwt of [await token({gty:'client-credentials'}),await token({org_name:'wrong'}),await token({exp:now+891}),await token({aud:envBase.OIDC_CLIENT_ID}),await token({}, {typ:'unrecognized'})])assert.equal((await s.request({jwt})).status,401);
  assert.equal(s.forwarded.length,0);
  assert.equal((await s.request({jwt:await token({aud:[envBase.OIDC_AUDIENCE,issuer+'userinfo']})})).status,200);
});
test('JWKS cold concurrent validation shares one bounded fetch and invalid keys fail closed',async()=>{
  const freshIssuer='https://fresh-identity.example/';const jwt=await token({iss:freshIssuer});
  const env={...envBase,OIDC_ISSUER:freshIssuer};const settings={issuer:freshIssuer};let calls=0;
  const req=()=>new Request('https://api.example/',{headers:{Authorization:'Bearer '+jwt}});
  const fetcher=async(url,opts)=>{calls++;assert.equal(url.href,freshIssuer+'.well-known/jwks.json');assert.equal(opts.redirect,'manual');await new Promise(r=>setTimeout(r,15));return Response.json({keys:[jwk]});};
  const results=await Promise.all(Array.from({length:12},()=>authenticate(req(),env,settings,{now,fetcher})));
  assert.equal(calls,1);assert.ok(results.every(r=>r?.organization==='org_One'));
  assert.equal(await authenticate(req(),env,settings,{now:now+61,fetcher:async()=>new Response(null,{status:302})}),null);
  let retries=0;assert.equal(await authenticate(req(),env,settings,{now:now+62,fetcher:async()=>{retries++;return Response.json({keys:[jwk]});}}),null);assert.equal(retries,0);
  assert.equal(await authenticate(req(),env,settings,{now:now+67,fetcher:async()=>Response.json({keys:[jwk,jwk]})}),null);
});
test('billing mapping changes invalidate paid grants even if a reconciliation is in flight; unrelated manual grant stays active',async()=>{
  const s=setup();s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A' WHERE org_id='org_One'; DELETE FROM product_grants WHERE org_id='org_One'; INSERT INTO product_grants VALUES('org_One','fundamentals','manual',1,0,NULL)");
  const org=()=>s.sqlite.prepare("SELECT * FROM organizations WHERE org_id='org_One'").get();
  const grant=()=>Response.json({object:'list',has_more:false,data:[{id:'ent_test_1',object:'entitlements.active_entitlement',lookup_key:'capital-signal-ownership',livemode:false}]});
  assert.equal(await reconcileOne(s.env,org(),{fetcher:async()=>grant(),clock:()=>now}),true);
  assert.equal((await s.request()).status,200);
  s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_B' WHERE org_id='org_One'");
  assert.equal((await s.request()).status,403);
  assert.equal((await s.request({path:'/v1/fundamentals/coverage'})).status,200);
  assert.equal(await reconcileOne(s.env,org(),{fetcher:async()=>{s.sqlite.exec("UPDATE organizations SET stripe_customer_id=NULL WHERE org_id='org_One'");return grant();},clock:()=>now}),false);
  assert.equal((await s.request()).status,403);
  assert.equal((await s.request({path:'/v1/fundamentals/coverage'})).status,200);
  assert.equal(org().billing_state,'manual');
});
test('billing accepts restricted test credentials only; expired grants and malformed pagination deny access',async()=>{
  const s=setup();s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A' WHERE org_id='org_One'; DELETE FROM product_grants WHERE org_id='org_One'");
  const org=()=>s.sqlite.prepare("SELECT * FROM organizations WHERE org_id='org_One'").get();
  const item={id:'ent_test_1',object:'entitlements.active_entitlement',lookup_key:'capital-signal-ownership',livemode:false};
  let fetchCount=0;const fetcher=async url=>{fetchCount++;assert.equal(url.searchParams.get('customer'),'cus_A');return Response.json({object:'list',has_more:fetchCount===1,data:[item]});};
  await assert.rejects(reconcileOne({...s.env,STRIPE_MODE:'live',STRIPE_API_KEY:'rk_live_fixture'},org(),{fetcher,clock:()=>now}));
  await assert.rejects(reconcileOne({...s.env,STRIPE_API_KEY:'sk_test_fixture'},org(),{fetcher,clock:()=>now}));
  assert.equal(fetchCount,0);
  await assert.rejects(reconcileOne(s.env,org(),{fetcher,clock:()=>now}));assert.equal(fetchCount,2);
  assert.equal((await s.request()).status,403);
  assert.equal(await reconcileOne(s.env,org(),{fetcher:async()=>Response.json({object:'list',has_more:false,data:[item]}),clock:()=>now}),true);
  assert.equal(await entitled(s.env.ENTITLEMENTS_DB,{issuer,subject:'auth0|one',organization:'org_One'},'ownership',now+900,'staging'),false);
});
test('local SQLite backup and restore preserve membership, revocation and product separation',async()=>{
  const s=setup(),dir=mkdtempSync(join(tmpdir(),'cs13-fixture-'));let restored;
  try{
    s.sqlite.exec("UPDATE memberships SET enabled=0 WHERE org_id='org_One'");
    const file=join(dir,'backup.sqlite');await backup(s.sqlite,file);
    const db=new DatabaseSync(file);restored=setup(db);
    assert.equal(db.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    assert.equal((await restored.request()).status,403);
    const jwt=await token({org_id:'org_Two',sub:'auth0|two'});
    assert.equal((await restored.request({jwt,path:'/v1/fundamentals/coverage'})).status,200);
    assert.equal((await restored.request({jwt})).status,403);
  }finally{restored?.sqlite.close();s.sqlite.close();rmSync(dir,{recursive:true,force:true});}
});

test('environment marker is mandatory, immutable and blocks cross-environment bindings',async()=>{
  const s=setup();
  assert.equal((await s.request()).status,200);
  for(const stmt of ["UPDATE access_environment SET mode='production'","DELETE FROM access_environment","INSERT OR REPLACE INTO access_environment VALUES(1,'production')"])assert.throws(()=>s.sqlite.exec(stmt),/immutable access environment/);
  s.env.CS13_ENVIRONMENT='production';assert.equal((await s.request()).status,403);
  delete s.env.CS13_ENVIRONMENT;assert.equal((await s.request()).status,503);
  s.env.CS13_ENVIRONMENT='staging';assert.equal((await s.request()).status,200);
  const empty=new DatabaseSync(':memory:');const u=setup(empty);
  assert.equal((await u.request()).status,403);assert.equal(u.forwarded.length,0);
});
test('production manual licenses work but test Stripe state cannot grant production access',async()=>{
  const s=setup(undefined,'production');
  assert.equal((await s.request()).status,200);
  s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A' WHERE org_id='org_One'; UPDATE organizations SET billing_state='current',billing_valid_until=1800000900 WHERE org_id='org_One'; DELETE FROM product_grants WHERE org_id='org_One'; INSERT INTO product_grants VALUES('org_One','ownership','stripe',1,0,NULL)");
  assert.equal((await s.request()).status,403);
  const before=s.sqlite.prepare("SELECT billing_revision FROM organizations WHERE org_id='org_One'").get().billing_revision;
  const org=s.sqlite.prepare("SELECT * FROM organizations WHERE org_id='org_One'").get();
  let fetched=0;const fetcher=async()=>{fetched++;throw Error('unexpected network');};
  await assert.rejects(reconcileOne(s.env,org,{fetcher,clock:()=>now}),/staging configuration/);
  s.env.CS13_ENVIRONMENT='staging'; // even a staging worker accidentally pointed at production D1 fails
  await assert.rejects(reconcileOne(s.env,org,{fetcher,clock:()=>now}),/staging database/);
  const raw=Buffer.from(JSON.stringify({id:'evt_test_2',object:'event',livemode:false,type:'entitlements.active_entitlement_summary.updated',data:{object:{customer:'cus_A'}}}));
  assert.equal((await receiveWebhook(new Request('https://billing.example/stripe/events',{method:'POST',body:raw,headers:{'Stripe-Signature':await signature(raw)}}),s.env,now)).status,503);
  assert.equal(fetched,0);
  assert.equal(s.sqlite.prepare("SELECT billing_revision FROM organizations WHERE org_id='org_One'").get().billing_revision,before);
  assert.equal(s.sqlite.prepare('SELECT count(*) AS n FROM stripe_webhook_events').get().n,0);
});
test('membership or product revoked during upstream read is denied before sending data',async()=>{
  for(const stmt of ["UPDATE memberships SET enabled=0 WHERE org_id='org_One'","UPDATE product_grants SET enabled=0 WHERE org_id='org_One'","UPDATE organizations SET enabled=0 WHERE org_id='org_One'"]){
    const s=setup();s.env.OWNERSHIP={fetch:async()=>{s.sqlite.exec(stmt);return Response.json({premium:'fixture'});}};
    const r=await s.request();assert.equal(r.status,403);assert.deepEqual(await r.json(),{error:'subscription or membership required'});
    const jwt=await token({org_id:'org_Two',sub:'auth0|two'});assert.equal((await s.request({jwt,path:'/v1/fundamentals/coverage'})).status,200);
  }
});
test('token expiring during upstream read cannot return buffered premium data',async()=>{
  let time=now;const s=setup(undefined,'staging',{clock:()=>time});
  s.env.OWNERSHIP={fetch:async()=>{time=now+120;return Response.json({premium:'fixture'});}};
  const r=await s.request();assert.equal(r.status,401);assert.deepEqual(await r.json(),{error:'authentication required'});
});

test('live probe rejects a denial status carrying leaked, duplicated or redirected payloads',()=>{
  const response=(body,headers={})=>new Response(body,{status:403,headers:{'Content-Type':'application/json',...headers}});
  const valid='{"error":"subscription or membership required"}';
  assert.doesNotThrow(()=>checkDenial(response(valid),Buffer.from(valid),'fixture',403));
  for(const invalid of [valid+' ',valid.slice(0,-1)+',"data":"premium"}','{"error":"wrong","error":"subscription or membership required"}','{"error":"other"}','<html>premium</html>'])assert.throws(()=>checkDenial(response(invalid),Buffer.from(invalid),'fixture',403));
  assert.throws(()=>checkDenial(response(valid,{'Location':'https://example.invalid'}),Buffer.from(valid),'fixture',403));
  assert.throws(()=>checkDenial(response(valid,{'Content-Type':'text/html'}),Buffer.from(valid),'fixture',403));
});

test('binding deadline rejects nonresponsive headers, cancels late body and recovers next request',{timeout:2000},async()=>{
  const s=setup(undefined,'staging',{backendTimeoutMs:40});
  let resolveResponse,signal,canceled=0;
  s.env.OWNERSHIP={fetch:r=>{signal=r.signal;return new Promise(resolve=>{resolveResponse=resolve;});}};
  const result=await s.request();assert.equal(result.status,503);assert.deepEqual(await result.json(),{error:'service unavailable'});
  assert.equal(signal.aborted,true);
  resolveResponse(new Response(new ReadableStream({cancel(){canceled++;}}),{headers:{'Content-Type':'application/json'}}));
  await new Promise(resolve=>setImmediate(resolve));assert.equal(canceled,1);
  s.env.OWNERSHIP={fetch:async()=>Response.json({ok:true})};
  assert.equal((await s.request()).status,200);
});
test('stalled binding body and rejected responses cancel without waiting on cancel hook',{timeout:2000},async()=>{
  const s=setup(undefined,'staging',{backendTimeoutMs:40});
  let canceled=0;
  const stalled=()=>new ReadableStream({start(c){c.enqueue(new TextEncoder().encode('{"premium":'));},cancel(){canceled++;return new Promise(()=>{});}});
  for(const [status,headers,expected] of [
    [200,{'Content-Type':'application/json'},503],
    [302,{'Content-Type':'application/json'},503],
    [404,{'Content-Type':'application/json'},404],
    [200,{'Content-Type':'text/html'},503],
    [200,{'Content-Type':'application/json','Content-Length':'2097153'},503]
  ]){
    s.env.OWNERSHIP={fetch:async()=>new Response(stalled(),{status,headers})};
    const result=await s.request();assert.equal(result.status,expected);assert.ok(!(await result.text()).includes('premium'));
  }
  assert.equal(canceled,5);
});
test('expired identity after rate-limit wait never reaches private service',{timeout:2000},async()=>{
  let time=now;const s=setup(undefined,'staging',{clock:()=>time});
  s.env.READ_RATE_LIMITER.limit=async()=>{time=now+120;return {success:true};};
  assert.equal((await s.request()).status,401);assert.equal(s.forwarded.length,0);
});
test('JWKS body timeout rejects concurrent requests, cancels and recovers after negative cache',{timeout:2000},async()=>{
  const freshIssuer='https://stalled-identity.example/';const jwt=await token({iss:freshIssuer});
  const env={...envBase,OIDC_ISSUER:freshIssuer};const settings={issuer:freshIssuer};let requests=0,canceled=0;
  const req=()=>new Request('https://api.example/',{headers:{Authorization:'Bearer '+jwt}});
  const fetcher=async()=>{requests++;return new Response(new ReadableStream({cancel(){canceled++;return new Promise(()=>{});}}));};
  const results=await Promise.all(Array.from({length:4},()=>authenticate(req(),env,settings,{now,fetcher,jwksTimeoutMs:40})));
  assert.deepEqual(results,[null,null,null,null]);assert.equal(requests,1);assert.equal(canceled,1);
  const good=async()=>{requests++;return Response.json({keys:[jwk]});};
  assert.equal(await authenticate(req(),env,settings,{now:now+1,fetcher:good}),null);
  assert.equal(requests,1);
  assert.equal((await authenticate(req(),env,settings,{now:now+6,fetcher:good}))?.organization,'org_One');
  assert.equal(requests,2);
});
test('Stripe partial pagination with stalled second body never grants; retry and other organization remain intact',{timeout:2000},async()=>{
  const s=setup();s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A' WHERE org_id='org_One'; DELETE FROM product_grants WHERE org_id='org_One'");
  const org=()=>s.sqlite.prepare("SELECT * FROM organizations WHERE org_id='org_One'").get();
  const item={id:'ent_test_1',object:'entitlements.active_entitlement',lookup_key:'capital-signal-ownership',livemode:false};
  let calls=0,canceled=0;
  const fetcher=async(url)=>{calls++;if(calls===1)return Response.json({object:'list',has_more:true,data:[item]});
    assert.equal(url.searchParams.get('starting_after'),item.id);return new Response(new ReadableStream({cancel(){canceled++;return new Promise(()=>{});}}));};
  await assert.rejects(reconcileOne(s.env,org(),{fetcher,clock:()=>now,providerTimeoutMs:40}),/deadline exceeded/);
  assert.equal(calls,2);assert.equal(canceled,1);assert.equal(org().billing_state,'pending');assert.equal(org().billing_failures,1);assert.ok(org().billing_retry_at>now);
  assert.equal((await s.request()).status,403);
  const jwt=await token({org_id:'org_Two',sub:'auth0|two'});assert.equal((await s.request({jwt,path:'/v1/fundamentals/coverage'})).status,200);
  assert.equal(await reconcileOne(s.env,org(),{fetcher:async()=>Response.json({object:'list',has_more:false,data:[item]}),clock:()=>now+61}),true);
  assert.equal(org().billing_failures,0);assert.equal(await entitled(s.env.ENTITLEMENTS_DB,{issuer,subject:'auth0|one',organization:'org_One'},'ownership',now+61,'staging'),true);
});
test('uncompleted webhook body cannot make entitlement mutations',{timeout:2000},async()=>{
  const s=setup();s.sqlite.exec("UPDATE organizations SET stripe_customer_id='cus_A' WHERE org_id='org_One'");
  const before=s.sqlite.prepare("SELECT billing_revision FROM organizations WHERE org_id='org_One'").get().billing_revision;
  let canceled=0;
  const request=new Request('https://billing.example/stripe/events',{method:'POST',duplex:'half',body:new ReadableStream({cancel(){canceled++;return new Promise(()=>{});}})});
  assert.equal((await receiveWebhook(request,s.env,now,{bodyTimeoutMs:40})).status,400);assert.equal(canceled,1);
  assert.equal(s.sqlite.prepare("SELECT billing_revision FROM organizations WHERE org_id='org_One'").get().billing_revision,before);
  assert.equal(s.sqlite.prepare("SELECT count(*) AS n FROM stripe_webhook_events").get().n,0);
});

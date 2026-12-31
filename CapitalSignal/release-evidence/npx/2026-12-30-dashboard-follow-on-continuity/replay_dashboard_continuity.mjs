// Read-only local continuity replay of the exact retained 205-ballot witness.
// No production or network calls. The generated JWTs and version IDs are test-only.
import assert from 'node:assert/strict';
import {createHash, webcrypto} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
if (!globalThis.crypto) globalThis.crypto=webcrypto;
let attemptedRealNetwork=0;
globalThis.fetch=async()=>{attemptedRealNetwork++;throw Error('Real network is disabled in this replay');};
const [prior,current,configPath]=process.argv.slice(2);
const workflow=JSON.parse(await readFile(configPath,'utf8'));
const importFrom=(d,n)=>import(pathToFileURL(join(d,n)).href);
const [p,c,legacy,pLegacy,pHtml,cHtml,{PREVIEW_CANDIDATE:witness}]=await Promise.all([
  importFrom(prior,'worker.mjs'),importFrom(current,'worker.mjs'),
  importFrom(current,'current-worker.mjs'),importFrom(prior,'current-worker.mjs'),
  importFrom(prior,'dashboard-template.mjs'),importFrom(current,'dashboard-template.mjs'),
  importFrom(current,'preview-candidate.mjs')]);
const digest=b=>createHash('sha256').update(b).digest('hex');
const host='https://dashboard.ainvestmentbank.ai';
const site='/CapitalSignal/corpgov/';
const api='/api/npx/v1/asset/';
const certURL='https://aibank-ai.cloudflareaccess.com/cdn-cgi/access/certs';
const rootHeaders=['Cache-Control','Content-Type','X-Content-Type-Options','Content-Security-Policy','Referrer-Policy'];
const pair=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
const key={...await crypto.subtle.exportKey('jwk',pair.publicKey),kid:'continuity-test-key',alg:'RS256',use:'sig'};
const enc=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
const admin='continuity-admin@example.invalid', nonadmin='continuity-nonadmin@example.invalid';
const base={CF_ACCESS_AUD:'local-continuity-audience',ADMIN_EMAIL_SHA256:digest(admin)};
async function sign(email){
  const s=enc({alg:'RS256',kid:key.kid})+'.'+enc({iss:'https://aibank-ai.cloudflareaccess.com',aud:[base.CF_ACCESS_AUD],email,exp:Math.floor(Date.now()/1000)+300});
  return s+'.'+Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',pair.privateKey,Buffer.from(s))).toString('base64url');
}
const tokens={admin:await sign(admin),nonadmin:await sign(nonadmin)};
const envFor=id=>({...base,NPX_ADMIN_PREVIEW_ENABLED:'true',CF_VERSION_METADATA:{id}});
const priorEnv=envFor('11111111-1111-4111-8111-111111111111');
const currentEnv=envFor('22222222-2222-4222-8222-222222222222');
// Workflow source does not explicitly provide either binding. keep_vars
// behavior/actual provider vars are NOT inferred; the legacy source loss
// is reproduced independently even with both settings artificially present.
const workflowEnv={...base};
assert.equal(workflow.explicit_npx_feature_flag,false);
assert.equal(workflow.explicit_version_metadata_binding,false);
let certReads=0,investorReads=0,otherFetches=0;
async function upstream(url,opts){
  assert.equal(opts.redirect,'manual');
  if(url===certURL){certReads++;return Response.json({keys:[key]});}
  if(url==='https://www.ainvestmentbank.ai/CapitalSignal/spotlight/investors/research.html'){
    investorReads++;return new Response('<a href="/CapitalSignal/spotlight/">test</a>');
  }
  otherFetches++;throw Error('No unexpected or real upstream fetch permitted');
}
const observations={};
let calls=0;
async function req(worker,env,path,role='admin',range,method='GET'){
  const headers={...(role?{'Cf-Access-Jwt-Assertion':tokens[role]}:{}),...(range?{Range:range}:{})};
  calls++;return worker.default.fetch(new Request(host+path,{method,headers}),env,upstream);
}
async function check(name,worker,env,path,status,role='admin',range,method='GET'){
  const res=await req(worker,env,path,role,range,method);
  assert.equal(res.status,status,name);
  if(status!==200&&status!==206)assert.equal(res.headers.get('X-NPX-Worker-Version'),null,name);
  const b=Buffer.from(await res.arrayBuffer());
  observations[name]={status,bytes:b.length,sha256:digest(b)};
  return {res,b};
}
async function root(name,worker,env,expected){
  const x=await check(name,worker,env,'/',200);
  assert.equal(x.b.toString(),expected);
  return Object.fromEntries(rootHeaders.map(h=>[h,x.res.headers.get(h)]));
}
assert.notEqual(pHtml.default,cHtml.default,'Actual Watch template update expected');
const oldRootBaseline=await root('actual_prior_legacy_root',pLegacy,priorEnv,pHtml.default);
assert.deepEqual(await root('prior_overlay_root',p,priorEnv,pHtml.default),oldRootBaseline);
const newRootBaseline=await root('actual_follow_on_legacy_root',legacy,base,cHtml.default);
assert.deepEqual(await root('follow_on_continuity_overlay_root',c,currentEnv,cHtml.default),newRootBaseline);
const witnessPrior=await check('prior_overlay_witness',p,priorEnv,site,200);
assert.equal(witnessPrior.b.toString(),witness.staticText['research.html']);
assert.equal(witnessPrior.res.headers.get('X-NPX-Worker-Version'),priorEnv.CF_VERSION_METADATA.id);
await check('actual_next_workflow_source_witness_lost',legacy,workflowEnv,site,404);
await check('actual_next_workflow_source_witness_lost_even_with_preserved_vars_and_metadata',legacy,currentEnv,site,404);
await check('overlay_copied_but_no_explicit_feature_flag',c,{...base,CF_VERSION_METADATA:currentEnv.CF_VERSION_METADATA},site,404);
await check('overlay_copied_feature_flag_true_but_metadata_not_bound',c,{...base,NPX_ADMIN_PREVIEW_ENABLED:'true'},site,503);
const witnessCurrent=await check('retained_overlay_current_template_with_explicit_approved_config',c,currentEnv,site,200);
assert.deepEqual(witnessCurrent.b,witnessPrior.b);
assert.equal(witnessCurrent.res.headers.get('X-NPX-Worker-Version'),currentEnv.CF_VERSION_METADATA.id);
const securityHeaders=['Cache-Control','Content-Security-Policy','X-Content-Type-Options','X-Frame-Options','Cross-Origin-Resource-Policy','Referrer-Policy'];
for(const h of securityHeaders)assert.equal(witnessCurrent.res.headers.get(h),witnessPrior.res.headers.get(h),h);
const oldResearch=await check('next_legacy_investor_research',legacy,base,'/investorprofiles/',200);
const newResearch=await check('next_preserved_investor_research',c,currentEnv,'/investorprofiles/',200);
assert.deepEqual(oldResearch.b,newResearch.b);
for(const h of rootHeaders)assert.equal(oldResearch.res.headers.get(h),newResearch.res.headers.get(h));
for(const [role,tag] of [[null,'anonymous'],['nonadmin','nonadmin']]){
  for(const [worker,env,prefix] of [[p,priorEnv,'prior'],[c,currentEnv,'next']]){
    await check(prefix+'_'+tag+'_root',worker,env,'/',403,role);
    await check(prefix+'_'+tag+'_witness',worker,env,site,403,role);
    await check(prefix+'_'+tag+'_asset',worker,env,api+'serving-index.json',403,role,'bytes=0-0');
  }
}
await check('next_reject_post',c,currentEnv,site,405,'admin',undefined,'POST');
await check('next_unknown_asset',c,currentEnv,api+'not-approved.bin',404,'admin','bytes=0-0');
assert.equal(witness.assets.length,45);
let assetBytes=0,assetsVerified=0;
for(const a of witness.assets){
  const bytes=Buffer.from(witness.embeddedSlice[a.name],'base64');
  assert.equal(bytes.length,a.bytes);assert.equal(digest(bytes),a.sha256);
  const range='bytes=0-'+(a.bytes-1);
  const prev=await req(p,priorEnv,api+a.name,'admin',range);
  const next=await req(c,currentEnv,api+a.name,'admin',range);
  for(const [r,env] of [[prev,priorEnv],[next,currentEnv]]){
    assert.equal(r.status,206,a.name);assert.equal(r.headers.get('Content-Range'),range.replace('=',' ')+'/'+a.bytes);
    assert.equal(r.headers.get('Content-Length'),String(a.bytes));
    assert.equal(r.headers.get('X-NPX-Worker-Version'),env.CF_VERSION_METADATA.id);
    assert.equal(digest(Buffer.from(await r.arrayBuffer())),a.sha256);
  }
  assetBytes+=a.bytes;assetsVerified++;
}
await check('next_actual_workflow_source_asset_lost',legacy,currentEnv,api+'serving-index.json',404,'admin','bytes=0-0');
assert.equal(otherFetches,0);
assert.equal(attemptedRealNetwork,0);
assert.equal(investorReads,2);
console.log(JSON.stringify({schema:'npx-dashboard-follow-on-continuity-local-v1',production:false,actual_hosted_acceptance:false,actual_provider_vars_inferred:false,
  observations,local_requests:calls,synthetic_certificate_reads:certReads,synthetic_investor_reads:investorReads,real_network_requests:0,attempted_real_network:attemptedRealNetwork,other_fetches:otherFetches,
  exact_assets_per_template:assetsVerified,exact_full_asset_responses:2*assetsVerified,exact_asset_bytes_per_template:assetBytes,
  retained_witness_only:true,canonical_admission:false,rollback_provider_execution:false},null,2));

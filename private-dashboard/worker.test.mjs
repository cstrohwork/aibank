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

test('public and private dashboards never label a zero or failed quarter catalogue complete', async () => {
 const {readFileSync,existsSync}=await import('node:fs');
 const {default:privateHtml}=await import('./dashboard-template.mjs');
 // The production private Worker job intentionally sparse-checks out private-dashboard only.
 const publicPath=new URL('../CapitalSignal/workerdashboard/index.html',import.meta.url);
 const templates=existsSync(publicPath)?[['public',readFileSync(publicPath,'utf8')],['private',privateHtml]]:[['private',privateHtml]];
 const make=(catalogued, archived, index_errors=[], investorDiscovered=catalogued)=>({
  index_errors, live_feed:{status:'ok'}, investor_filings:{
   as_of_date:'2027-01-02',current_quarter_start:'2027-01-01',
   current_day:{discovered:0,archived:0},
   current_quarter:{discovered:investorDiscovered,archived:investorDiscovered===0?0:archived,
    by_form:archived<catalogued?{'13F-HR':{discovered:catalogued,archived}}:{}}
  },
  filing_quarter_tracker:{quarters:[{quarter:'2027Q1',window_status:'partial_current_quarter',
   catalogued,archived,remaining_not_archived:catalogued-archived,
   archive_coverage_pct:catalogued?100*archived/catalogued:null}]}
 });
 const cases=[
  ['empty failed index',make(0,0,[{quarter:'2027Q1',error:'Empty filing catalogue'}]),true],
  ['positive failed index',make(5,5,[{quarter:'2027Q1',error:'Index unavailable'}]),true],
  ['empty no index evidence',make(0,0),true],
  ['positive complete',make(5,5),false],
  ['positive residual',make(5,4),false],
  ['zero investor denominator',make(5,5,[],0),false]
 ];
 for(const [label,html] of templates){
  const cut=(first,next)=>{const a=html.indexOf('function '+first+'('),b=html.indexOf('function '+next+'(',a+10);assert.ok(a>=0&&b>a);return html.slice(a,b);};
  const start=html.indexOf('function renderQuarterTracker('),end=html.indexOf('\nfunction ',start+10);
  assert.ok(start>=0&&end>start);
  // Execute the exact shipped renderer functions, with a minimal DOM adapter.
  // The public fragment stops after the form-backlog card, before independent panels.
  const opsStart=html.indexOf('function renderOperations('),opsEnd=html.indexOf(' const rawQuarters=',opsStart);
  const ops=label==='public'?html.slice(opsStart,opsEnd)+'\n}':'';
  if(label==='public') assert.ok(opsStart>=0&&opsEnd>opsStart);
  const render=new Function('input',`
   const els={};const $=k=>els[k]??(els[k]={textContent:'',innerHTML:'',className:'',insertAdjacentHTML(_where,v){this.innerHTML+=v}});
   const fmtNum=x=>String(x??'—'),esc=x=>String(x??''),pill=(c,t)=>c+'|'+t,renderPeriod=()=>{},formatFilingForm=x=>x,opsBar=(l,v)=>l+':'+v;
   const validCount=x=>Number.isSafeInteger(x)&&x>=0;
   ${cut('quarterCatalogueUnavailable','renderInvestorMonitor')}
   ${cut('renderInvestorMonitor','renderQuarterTracker')}
   ${html.slice(start,end)}
   ${ops}
   renderInvestorMonitor(input);renderQuarterTracker(input);
   ${label==='public'?'renderOperations([{}, {}, {value:input}, {}, {}]);':''}
   return {unknown:currentCatalogueUnavailable(input),detail:$('quarterDetail').textContent,tracker:$('quarterTrackerRows').innerHTML,ops:$('opsForms').innerHTML};`);
  for(const [name,input,unknown] of cases){
   const r=render(input);assert.equal(r.unknown,unknown,label+' '+name);
   if(unknown){assert.match(r.detail,/coverage unavailable/);assert.match(r.tracker,/unknown\|Current partial quarter · coverage unavailable/);assert.doesNotMatch(r.ops,/No gaps/);}
   if(label==='public'&&name==='positive complete') assert.match(r.ops,/No gaps/);
   if(label==='public'&&name==='positive residual') assert.match(r.ops,/1 remaining/);
   if(name==='zero investor denominator'){assert.match(r.detail,/coverage unavailable/);assert.doesNotMatch(r.ops,/No gaps/);}
  }
 }
});

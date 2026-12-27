// Branch-only rehearsal of a minimal opt-in at the existing dashboard guard.
// Uses exact independent main source and ephemeral in-memory synthetic JWTs.
// Never import a production secret or modify the live Worker/router.
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {makeNpxPreviewRouter,isNpxPreviewPath} from '../CapitalSignal/corpgov/hosted-preview-router.mjs';
const [workerFile,candidateFile,indexFile,templateFile]=process.argv.slice(2);
assert(workerFile&&candidateFile&&indexFile,'Provide exact main worker, gated candidate module, and exact retained index');
const original=await readFile(workerFile),gitHash=b=>createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
assert.equal(gitHash(original),'c8d92dafed9d74997cffae572f72a27a855eb76f','Read exact reviewed shared source; do not adapt unknown source automatically');
const {PREVIEW_CANDIDATE}=await import(pathToFileURL(path.resolve(candidateFile)));
assert(PREVIEW_CANDIDATE,'Candidate is still held');
const idx=await readFile(indexFile);
const asset=PREVIEW_CANDIDATE.assets.find(a=>a.name==='serving-index.json');assert.equal(idx.length,asset.bytes);assert.equal(createHash('sha256').update(idx).digest('hex'),asset.sha256);
const dir=await mkdtemp(path.join(tmpdir(),'npx-admin-fixture-'));
try {
 const template=templateFile?await readFile(templateFile):Buffer.from('export default "<html>synthetic unrelated dashboard fixture</html>";\n');
 if(templateFile)assert.equal(gitHash(template),'cfc3648b4411ef46b45c811090bfed2df46347c4','Exact reviewed dashboard template required');
 await writeFile(path.join(dir,'dashboard-template.mjs'),template);
 await writeFile(path.join(dir,'baseline.mjs'),original);
 const routerURL=new URL('../CapitalSignal/corpgov/hosted-preview-router.mjs',import.meta.url).href;
 const candidateURL=pathToFileURL(path.resolve(candidateFile)).href;
 const anchor='  const researchPath = ';
 const source=original.toString('utf8');assert.equal(source.split(anchor).length,2);
 // Reviewer-owned opt-in only after authorization; deliberately absent from real main.
 const insertion=`  if (env.NPX_ADMIN_PREVIEW_ENABLED === "true" && isNpxPreviewPath(request)) {
    const route = makeNpxPreviewRouter({...PREVIEW_CANDIDATE, authorize: r =>
      authenticate(r.headers.get("Cf-Access-Jwt-Assertion"), env, fetcher)}, fetcher);
    const res = await route(request);
    if (res !== null) return res;
  }
`;
 const patched=`import {makeNpxPreviewRouter,isNpxPreviewPath} from ${JSON.stringify(routerURL)};\nimport {PREVIEW_CANDIDATE} from ${JSON.stringify(candidateURL)};\n`+source.replace(anchor,insertion+anchor);
 await writeFile(path.join(dir,'proposed.mjs'),patched);
 const baseline=(await import(pathToFileURL(path.join(dir,'baseline.mjs')))).default;
 const proposed=(await import(pathToFileURL(path.join(dir,'proposed.mjs')))).default;
 const keys=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},false,['sign','verify']);
 const cert={...await crypto.subtle.exportKey('jwk',keys.publicKey),kid:'fixture-key',alg:'RS256',use:'sig'};
 const now=Math.floor(Date.now()/1000),email='synthetic-admin@example.invalid',aud='synthetic-fixture-audience',iss='https://aibank-ai.cloudflareaccess.com';
 const encode=value=>Buffer.from(JSON.stringify(value)).toString('base64url'),token=async(claims={},key=keys.privateKey)=>{
   const body=encode({alg:'RS256',kid:cert.kid})+'.'+encode({iss,aud:[aud],email,exp:now+180,nbf:now-5,...claims});
   return body+'.'+Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',key,new TextEncoder().encode(body))).toString('base64url');
 };
 const valid=await token(),env={CF_ACCESS_AUD:aud,ADMIN_EMAIL_SHA256:createHash('sha256').update(email).digest('hex')},enabled={...env,NPX_ADMIN_PREVIEW_ENABLED:'true'};
 const ev=[];
 const fetcher=async(url,init)=>{
   ev.push({host:new URL(url).hostname,method:init?.method||'GET',headers:init?.headers||{}});
   if(url===iss+'/cdn-cgi/access/certs')return Response.json({keys:[cert]});
   if(url.startsWith('https://www.ainvestmentbank.ai/CapitalSignal/spotlight/investors/'))return new Response('<a href="/CapitalSignal/">synthetic investor fixture</a>');
   if(url.startsWith('https://github.com/cstrohwork/aibank/releases/download/')){
     assert.deepEqual(Object.keys(init.headers).sort(),['Accept-Encoding','Range']);
     assert.equal(init.headers.Range,`bytes=0-${idx.length-1}`);
     return new Response(idx,{status:206,headers:{'Content-Length':String(idx.length),'Content-Range':`bytes 0-${idx.length-1}/${idx.length}`}});
   }
   throw Error('Unexpected fixture fetch '+url);
 };
 const host='https://dashboard.ainvestmentbank.ai',site='/CapitalSignal/corpgov/',api='/api/npx/v1/asset/serving-index.json';
 const req=(p,t=valid,extra={})=>new Request(host+p,{headers:{...(t?{'Cf-Access-Jwt-Assertion':t}:{}),...extra}});
 const snapshot=async w=>({status:w.status,headers:Object.fromEntries(w.headers),body:await w.text()});
 let legacyCases=0;
 for(const p of ['/','/investorprofiles/','/investorprofiles/0001067983/profile.json','/api/ownership/v1/positions','/other',site,api])for(const t of [valid,'']){
  const a=await snapshot(await baseline.fetch(req(p,t),env,fetcher)),b=await snapshot(await proposed.fetch(req(p,t),env,fetcher));
  assert.deepEqual(a,b);legacyCases++;
  if(!p.startsWith(site)&&p!==api){assert.deepEqual(a,await snapshot(await proposed.fetch(req(p,t),enabled,fetcher)));legacyCases++;}
 }
 const badSignature=valid.slice(0,-2)+(valid.slice(-2)==='AA'?'BB':'AA');
 const invalid=['',badSignature,await token({exp:now-1}),await token({nbf:now+100}),await token({aud:['wrong']}),await token({iss:'https://fake.invalid'}),await token({email:'other@example.invalid'}),'garbage'];
 for(const t of invalid)for(const p of [site,site+'range-client.mjs',api]){
   const before=ev.filter(e=>e.host==='github.com').length;
   assert.equal((await proposed.fetch(req(p,t,{'Range':'bytes=0-0'}),enabled,fetcher)).status,403);
   assert.equal(ev.filter(e=>e.host==='github.com').length,before);
 }
 for(const p of [site,site+'range-client.mjs',site+'range-release-pin.mjs'])assert.equal((await proposed.fetch(req(p),enabled,fetcher)).status,200);
 const res=await proposed.fetch(req(api,valid,{'Range':`bytes=0-${idx.length-1}`,'Cookie':'synthetic-only','Authorization':'synthetic-only'}),enabled,fetcher);
 assert.equal(res.status,206);assert.deepEqual(Buffer.from(await res.arrayBuffer()),idx);
 assert.equal((await proposed.fetch(req(site+'?x=1'),enabled,fetcher)).status,404);
 assert.equal((await proposed.fetch(new Request(host+api,{method:'POST'}),enabled,fetcher)).status,405);
 assert.equal((await proposed.fetch(new Request('https://www.ainvestmentbank.ai'+site),enabled,fetcher)).status,404);
 console.log(JSON.stringify({scope:'Exact existing main router + '+(templateFile?'exact retained dashboard template':'synthetic dashboard template')+', synthetic investor remote response, ephemeral fixture JWT, actual immutable index bytes; local opt-in rehearsal, no deployment, no real credentials and no live auth or WAN claim',main_worker_git_blob:gitHash(original),dashboard_template_git_blob:templateFile?gitHash(template):null,candidate_index_sha256:asset.sha256,legacy_route_response_parity_cases:legacyCases,invalid_assertion_denials:invalid.length*3,authorized_static_cases:3,authorized_exact_index_bytes:idx.length,method_host_query_denial:true,no_auth_forwarding:true,rollback:'Remove opt-in or leave flag absent; exact old routes matched'},null,2));
}finally{await rm(dir,{recursive:true,force:true});}

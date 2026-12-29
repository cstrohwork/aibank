// Disposable exact predecessor and local-only overlay. Synthetic test key,
// no hosted auth, real Cloudflare CPU, WAN, or deployment inference.
import assert from "node:assert/strict";
import fs from "node:fs";
import {generateKeyPairSync,sign,createHash} from "node:crypto";
import {pathToFileURL} from "node:url";
const [predecessor,original,patched,output]=process.argv.slice(2);
const importAt=(p,n)=>import(new URL(n,pathToFileURL(p+"/")));
const {default:base}=await importAt(predecessor,"worker.mjs");
const {default:old}=await importAt(original,"worker.mjs");
const {default:next}=await importAt(patched,"worker.mjs");
const {PREVIEW_CANDIDATE:o}=await importAt(original,"preview-candidate.mjs");
const {PREVIEW_CANDIDATE:p}=await importAt(patched,"preview-candidate.mjs");
assert.deepEqual(p.assets,o.assets);assert.deepEqual(p.embeddedSlice,o.embeddedSlice);assert.equal(p.releaseTag,o.releaseTag);
const host="https://dashboard.ainvestmentbank.ai",issuer="https://aibank-ai.cloudflareaccess.com",
 site="/CapitalSignal/corpgov/";
const identity="test@example.invalid",sha=b=>createHash("sha256").update(b).digest("hex");
const enabled={CF_ACCESS_AUD:"synthetic-local",ADMIN_EMAIL_SHA256:sha(identity),NPX_ADMIN_PREVIEW_ENABLED:"true"};
const disabled={...enabled,NPX_ADMIN_PREVIEW_ENABLED:"false"};
const {privateKey,publicKey}=generateKeyPairSync("rsa",{modulusLength:2048});
const jwk={...publicKey.export({format:"jwk"}),kid:"local-test",alg:"RS256",use:"sig"};
const enc=v=>Buffer.from(JSON.stringify(v)).toString("base64url"),h=enc({alg:"RS256",kid:jwk.kid});
function jwt(email=identity){
 const msg=h+"."+enc({email,iss:issuer,aud:[enabled.CF_ACCESS_AUD],exp:Math.floor(Date.now()/1000)+600});
 return msg+"."+sign("RSA-SHA256",Buffer.from(msg),privateKey).toString("base64url");
}
const auth=jwt(),wrong=jwt("denied@example.invalid");let origin=0;
const fetcher=async(url,opts)=>{
 assert.equal(opts.redirect,"manual");
 if(url===issuer+"/cdn-cgi/access/certs")return Response.json({keys:[jwk]});
 assert.match(url,/^https:\/\/www\.ainvestmentbank\.ai\/CapitalSignal\/spotlight\/investors\//);
 origin++;return new Response(url.endsWith(".json")?'{"test":true}':'<a href="/CapitalSignal/ownership/">Existing investor research</a>');
};
async function request(w,path,token=auth,env=enabled,method="GET"){
 const headers={"Cf-Access-Authenticated-User-Email":identity};
 if(token)headers["Cf-Access-Jwt-Assertion"]=token;
 const r=await w.fetch(new Request(host+path,{method,headers}),env,fetcher);
 return {status:r.status,headers:Object.fromEntries(r.headers),body:await r.text()};
}
const results={},changed=[];
for(const name of Object.keys(o.staticText)){
 const route=site+(name==="research.html"?"":name);
 const a=await request(old,route),b=await request(next,route);
 assert.equal(a.status,200);assert.equal(b.status,200);assert.deepEqual(a.headers,b.headers);
 assert.equal(a.body,o.staticText[name]);assert.equal(b.body,p.staticText[name]);
 assert.match(b.headers["cache-control"],/private, no-store/);
 assert.match(b.headers["content-security-policy"],/script-src 'self'/);
 assert.equal(b.headers["x-content-type-options"],"nosniff");
 assert.equal(b.headers["access-control-allow-origin"],undefined);
 if(a.body!==b.body)changed.push(name);
 results[name]={original_sha256:sha(a.body),overlay_sha256:sha(b.body),bytes:Buffer.byteLength(b.body)};
 for(const w of [old,next]){
  for(const t of [null,wrong])assert.equal((await request(w,route,t)).status,403);
  assert.equal((await request(w,route,auth,disabled)).status,404);
 }
}
assert.deepEqual(changed.sort(),["range-client.mjs","research.js"]);
const a=await request(old,site+"range-release-pin.mjs"),b=await request(next,site+"range-release-pin.mjs");
assert.deepEqual(a,b);assert.match(a.body,/174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827/);
for(const w of [old,next]){
 for(const t of [null,wrong])assert.equal((await request(w,site+"range-release-pin.mjs",t)).status,403);
 assert.equal((await request(w,site+"range-release-pin.mjs",auth,disabled)).status,404);
}
const legacyPaths=["/","/?login=1","/investorprofiles/","/investorprofiles/0001903883/","/investorprofiles/0001903883/profile.json","/investorprofiles/0001903883/versions/"+"a".repeat(64)+".json","/not-authorized","/investorprofiles/invalid/"];
let regressions=0;
for(const path of legacyPaths)for(const t of [auth,null,wrong]){
 const ref=await request(base,path,t);
 for(const w of [old,next])for(const e of [enabled,disabled]){
  assert.deepEqual(await request(w,path,t,e),ref);regressions++;
 }
}
fs.writeFileSync(output,JSON.stringify({asset_roster:45,unchanged_pinned_data:true,static_readbacks:10,exact_changed_static_files:changed,static_and_release_pin_denials:24,static_and_pin_disabled:12,unchanged_release_pin_sha256:sha(a.body),legacy_response_body_header_status_comparisons:regressions,pinned_legacy_origin_fixture_reads:origin,files:results,hosted_acceptance:false,canonical_admission:false},null,2)+"\n");

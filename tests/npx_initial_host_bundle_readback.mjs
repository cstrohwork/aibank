import assert from "node:assert/strict";import {generateKeyPairSync,sign} from "node:crypto";import {pathToFileURL} from "node:url";
const base=process.argv[2],{default:w}=await import(pathToFileURL(base+"/worker.mjs"));
const env={CF_ACCESS_AUD:"test-only",ADMIN_EMAIL:"test@example.invalid"},host="https://dashboard.ainvestmentbank.ai",path="/CapitalSignal/corpgov/",api="/api/npx/v1/asset/serving-index.json";
const {privateKey,publicKey}=generateKeyPairSync("rsa",{modulusLength:2048}),jwk={...publicKey.export({format:"jwk"}),kid:"test",alg:"RS256",use:"sig"};
const now=Math.floor(Date.now()/1000),enc=x=>Buffer.from(JSON.stringify(x)).toString("base64url");
function token(overrides={}){const h=enc({alg:"RS256",kid:"test"}),p=enc({iss:"https://aibank-ai.cloudflareaccess.com",aud:[env.CF_ACCESS_AUD],email:env.ADMIN_EMAIL,exp:now+600,...overrides});return h+"."+p+"."+sign("RSA-SHA256",Buffer.from(h+"."+p),privateKey).toString("base64url");}
let origin=0,certs=0;const fetcher=async u=>{if(u==="https://aibank-ai.cloudflareaccess.com/cdn-cgi/access/certs"){certs++;return Response.json({keys:[jwk]});}origin++;throw Error("unexpected origin");};
const enabled={...env,NPX_ADMIN_PREVIEW_ENABLED:"true"},req=(p,t,e=enabled,options={})=>w.fetch(new Request(host+p,{...options,headers:{...(options.headers||{}),...(t?{"Cf-Access-Jwt-Assertion":t}:{})}}),e,fetcher);
const good=token();
assert.equal((await req(path,good,env)).status,404);
assert.equal((await req(api,good,env)).status,404);
assert.equal((await req("/",good,env)).status,200);
assert.equal((await req("/",good)).status,200);
for(const t of [null,token({aud:["wrong"]}),token({email:"other@example.invalid"}),token({exp:now-1}),good.slice(0,-8)+"AAAAAAAA"]){assert.equal((await req(path,t)).status,403);assert.equal((await req(api,t,enabled,{headers:{Range:"bytes=0-0"}})).status,403);}
const html=await req(path,good);assert.equal(html.status,200);assert.match(await html.text(),/initial release candidate/i);
const data=await req(api,good,enabled,{headers:{Range:"bytes=0-0"}});assert.equal(data.status,206);assert.match(data.headers.get("Content-Range"),/^bytes 0-0\//);assert.equal((await data.arrayBuffer()).byteLength,1);
assert.equal(origin,0);
console.log(JSON.stringify({scope:"Local current Worker synthetic signed access; actual hosted session not established",disabled_route:404,authorized_html:200,authorized_range:206,denials:10,legacy_200:2,data_origin_requests:origin,certificate_reads:certs,hosted_acceptance:false},null,2));

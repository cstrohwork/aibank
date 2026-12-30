import {generateKeyPairSync,sign,createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';import readline from 'node:readline';
const f=process.argv[2];
const {default:inc}=await import(pathToFileURL(f+'/current-worker.mjs'));
const {default:candidate}=await import(pathToFileURL(f+'/worker.mjs'));
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const jwk={...publicKey.export({format:'jwk'}),kid:'local-test',alg:'RS256',use:'sig'};
const issuer='https://aibank-ai.cloudflareaccess.com',identity='test@example.invalid',host='https://dashboard.ainvestmentbank.ai';
const env={CF_ACCESS_AUD:'synthetic-local',ADMIN_EMAIL_SHA256:createHash('sha256').update(identity).digest('hex')};
const enc=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
function token(email){const msg=enc({alg:'RS256',kid:jwk.kid})+'.'+enc({iss:issuer,aud:[env.CF_ACCESS_AUD],email,exp:Math.floor(Date.now()/1000)+600});return msg+'.'+sign('RSA-SHA256',Buffer.from(msg),privateKey).toString('base64url');}
const jwt=token(identity),other=token('non-admin@example.invalid');
const fetcher=async url=>{if(url===issuer+'/cdn-cgi/access/certs')return Response.json({keys:[jwk]});throw Error('unexpected origin');};
const a='11111111-1111-1111-1111-111111111111',b='33333333-3333-3333-3333-333333333333',dep='22222222-2222-2222-2222-222222222222';
const json=x=>Response.json({success:true,result:x});
for await(const line of readline.createInterface({input:process.stdin,crlfDelay:Infinity})){
try {
 const {url,headers,phase,mode}=JSON.parse(line);let r;
 if(url.startsWith('https://api.cloudflare.com/')){
  if(headers.Authorization!=='Bearer synthetic-control'||headers.Cookie||headers['Cloudflare-Workers-Version-Overrides'])throw Error('cross plane header');
  if(url.endsWith('/deployments'))r=json({deployments:[{id:dep,versions:[{version_id:a,percentage:mode==='split'?99:100},...(phase==='stage'?[{version_id:b,percentage:mode==='split'?1:0}]:[])]}]});
  else if(url.endsWith('/versions/'+a))r=json({id:a});
  else if(url.endsWith('/versions/'+b))r=json({id:b});
  else if(url.endsWith('/subdomain'))r=json({enabled:false,previews_enabled:false});
  else throw Error('unexpected CF route');
 }else if(url.startsWith(host+'/')){
  if(headers.Authorization)throw Error('cross plane header');
  const over=headers['Cloudflare-Workers-Version-Overrides'];
  if(over!==undefined&&over!=='aibank-dashboard="'+b+'"')throw Error('wrong override');
  if(headers.Cookie===undefined)r=new Response(null,{status:302,headers:{Location:issuer+'/cdn-cgi/access/login/dashboard.ainvestmentbank.ai'}});
  else{
   if(!['CF_Authorization=synthetic-session','CF_Authorization=synthetic-non-admin'].includes(headers.Cookie))throw Error('nonfixture credentials');
   const h={...headers,'Cf-Access-Jwt-Assertion':headers.Cookie.endsWith('non-admin')?other:jwt};delete h.Cookie;
   const selected=phase==='stage'&&over&&mode!=='ignored';
   const worker=selected?candidate:inc;
   const cfg={...env,...(selected?{NPX_ADMIN_PREVIEW_ENABLED:'true',...(mode==='missing-meta'?{}:{CF_VERSION_METADATA:{id:mode==='wrong-meta'?a:b}})}:{})};
   r=await worker.fetch(new Request(url,{headers:h}),cfg,fetcher);
  }
 }else throw Error('unexpected host');
 const body=Buffer.from(await r.arrayBuffer());
 console.log(JSON.stringify({status:r.status,headers:Object.fromEntries(r.headers),body:body.toString('base64')}));
}catch(e){console.log(JSON.stringify({error:'fixture failed'}));}
}

// Local synthetic Cloudflare edge + actual pinned Worker. Never use real secrets.
import {generateKeyPairSync,sign,createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';import fs from 'node:fs';import readline from 'node:readline';
const {default:w}=await import(pathToFileURL(process.argv[2]+'/worker.mjs'));
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const jwk={...publicKey.export({format:'jwk'}),kid:'local-test',alg:'RS256',use:'sig'};
const issuer='https://aibank-ai.cloudflareaccess.com',identity='test@example.invalid',host='https://dashboard.ainvestmentbank.ai';
const env={CF_ACCESS_AUD:'synthetic-local',ADMIN_EMAIL_SHA256:createHash('sha256').update(identity).digest('hex'),NPX_ADMIN_PREVIEW_ENABLED:'true'};
const enc=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
const msg=enc({alg:'RS256',kid:jwk.kid})+'.'+enc({iss:issuer,aud:[env.CF_ACCESS_AUD],email:identity,exp:Math.floor(Date.now()/1000)+600});
const jwt=msg+'.'+sign('RSA-SHA256',Buffer.from(msg),privateKey).toString('base64url');
const fetcher=async url=>{if(url===issuer+'/cdn-cgi/access/certs')return Response.json({keys:[jwk]});throw Error('unexpected origin');};
const version='11111111-1111-1111-1111-111111111111',dep='22222222-2222-2222-2222-222222222222';
const json=x=>Response.json({success:true,result:x});
for await(const line of readline.createInterface({input:process.stdin,crlfDelay:Infinity})){
 try{
  const {url,headers,phase}=JSON.parse(line);let r;
  if(url.startsWith('https://api.cloudflare.com/')){
    if(headers.Authorization!=='Bearer synthetic-control')throw Error('nonfixture credentials');
    if(url.endsWith('/deployments'))r=json({deployments:[{id:dep,versions:[{version_id:version,percentage:100}]}]});
    else if(url.endsWith('/versions/'+version))r=json({id:version});
    else if(url.endsWith('/subdomain'))r=json({enabled:false,previews_enabled:false});
    else throw Error('unexpected CF route');
  } else if(url.startsWith(host+'/')){
    if(headers.Cookie===undefined)r=new Response(null,{status:302,headers:{Location:issuer+'/cdn-cgi/access/login/dashboard.ainvestmentbank.ai'}});
    else{
      if(headers.Cookie!=='CF_Authorization=synthetic-session')throw Error('nonfixture credentials');
      const h={...headers,'Cf-Access-Jwt-Assertion':jwt};delete h.Cookie;
      r=await w.fetch(new Request(url,{headers:h}),{...env,NPX_ADMIN_PREVIEW_ENABLED:phase==='candidate'?'true':'false'},fetcher);
    }
  } else throw Error('unexpected host');
  const body=Buffer.from(await r.arrayBuffer());
  console.log(JSON.stringify({status:r.status,headers:Object.fromEntries(r.headers),body:body.toString('base64')}));
 }catch(e){console.log(JSON.stringify({error:'fixture failed'}));}
}

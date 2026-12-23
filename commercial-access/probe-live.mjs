// Read-only operator probe, deliberately not run by CI or on a schedule.
// Supply provider-issued test tokens through an approved secret manager/environment,
// never command-line arguments, Git, screenshots, or workflow logs.
import {decodeJwt} from 'jose';
import {createHash} from 'node:crypto';

const readEnv=name=>{const value=process.env[name];if(!value)throw Error(`missing ${name}`);return value;};
const httpsURL=(value,originOnly=false)=>{
  const url=new URL(value);
  if(url.protocol!=='https:'||url.username||url.password||url.hash||url.port||url.hostname.endsWith('.example')||url.hostname.endsWith('.invalid')||url.hostname==='localhost'||
    (originOnly&&value!==url.origin))throw Error('approved HTTPS location required');
  return url;
};
const requireThat=(condition,message)=>{if(!condition)throw Error(message);};
const digest=bytes=>createHash('sha256').update(bytes).digest('hex');
async function request(url,token){
  return fetch(url,{method:'GET',headers:token?{Authorization:'Bearer '+token}:undefined,redirect:'manual',cache:'no-store',signal:AbortSignal.timeout(15000)});
}
async function readBytes(response){
  const reader=response.body?.getReader();if(!reader)return Buffer.alloc(0);
  const parts=[];let size=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>2*1024*1024)throw Error('response size exceeded');parts.push(Buffer.from(value));}}
  catch(e){await reader.cancel().catch(()=>{});throw e;}finally{reader.releaseLock();}
  return Buffer.concat(parts);
}
async function main(){
  const host=httpsURL(readEnv('CS13_API_ORIGIN'),true);
  const issuer=readEnv('CS13_OIDC_ISSUER'),audience=readEnv('CS13_OIDC_AUDIENCE'),client=readEnv('CS13_OIDC_CLIENT_ID');
  const own=readEnv('CS13_TOKEN_OWNERSHIP'),fund=readEnv('CS13_TOKEN_FUNDAMENTALS'),removed=readEnv('CS13_TOKEN_REVOKED'),expired=readEnv('CS13_TOKEN_EXPIRED');
  const direct=JSON.parse(readEnv('CS13_APPROVED_DIRECT_ORIGINS_JSON'));
  requireThat(Array.isArray(direct)&&direct.length>0&&direct.length<=30,'approved complete direct-origin inventory required');
  const origins=direct.map(x=>httpsURL(x));
  const now=Math.floor(Date.now()/1000);
  // Decoding only sanity-checks operator inputs; actual signature/claims enforcement
  // is tested by the deployed customer API, not inferred from unverified decoding.
  const claims=[own,fund,removed,expired].map(t=>decodeJwt(t));
  for(const c of claims)requireThat(c.iss===issuer&&c.azp===client&&(Array.isArray(c.aud)?c.aud.includes(audience):c.aud===audience)&&Boolean(c.org_id)&&Boolean(c.sub),'incorrect input token context');
  requireThat(claims[0].org_id!==claims[1].org_id&&claims[0].sub!==claims[1].sub&&claims[2].sub!==claims[0].sub&&claims[2].sub!==claims[1].sub,'two distinct organizations and a separate revoked fixture are required');
  requireThat(claims.slice(0,3).every(c=>c.exp>now+45)&&claims[3].exp<=now,'fresh permitted/denied and expired token fixtures required');
  let passed=0;
  async function probe(label,path,token,expected,validate){
    const result=await request(new URL(path,host),token);
    requireThat(result.status===expected,`${label}: unexpected status ${result.status}`);
    requireThat(/\bno-store\b/i.test(result.headers.get('Cache-Control')||'')&&!result.headers.has('Set-Cookie'),`${label}: unsafe response caching/cookies`);
    const bytes=await readBytes(result);
    if(validate){requireThat((result.headers.get('Content-Type')||'').split(';')[0].trim().toLowerCase()==='application/json',`${label}: wrong response type`);validate(JSON.parse(bytes));}
    console.log(JSON.stringify({check:label,status:result.status,bytes:bytes.length,sha256:digest(bytes)}));passed++;
  }
  const ownership='/v1/ownership/coverage',fundamentals='/v1/fundamentals/coverage';
  const coverage=body=>requireThat(typeof body.release_id==='string'&&Array.isArray(body.issuers)&&body.issuers.length>0,'ownership release evidence missing');
  const generation=body=>requireThat(/^[a-f0-9]{64}$/.test(body.generation?.sha256||'')&&body.data!==null&&body.data!==undefined,'fundamentals generation evidence missing');
  await probe('anonymous ownership',ownership,null,401);
  await probe('anonymous fundamentals',fundamentals,null,401);
  await probe('expired bearer',ownership,expired,401);
  await probe('invalid bearer',ownership,'not-a-real-token',401);
  await probe('ownership organization licensed',ownership,own,200,coverage);
  await probe('ownership organization not licensed for fundamentals',fundamentals,own,403);
  await probe('fundamentals organization licensed',fundamentals,fund,200,generation);
  await probe('fundamentals organization not licensed for ownership',ownership,fund,403);
  await probe('revoked identity ownership',ownership,removed,403);
  await probe('revoked identity fundamentals',fundamentals,removed,403);
  await probe('caller-selected organization denied',ownership+'?org_id='+encodeURIComponent(claims[1].org_id),own,400);
  await probe('duplicate selection denied','/v1/ownership/positions?ticker=NVDA&ticker=KDP&lane=firm',own,400);
  await probe('admin route not exposed','/admin',own,404);
  for(const [ticker,cik] of [['NVDA','0001045810'],['AAPL','0000320193'],['KDP','0001418135'],['SPGI','0000064040']]){
    for(const lane of ['firm','fund'])await probe(`ownership ${ticker} ${lane}`,`/v1/ownership/positions?ticker=${ticker}&lane=${lane}&limit=2`,own,200,body=>{
      requireThat(typeof body.release_id==='string'&&Array.isArray(body.positions)&&body.positions.length<=2,'ownership page evidence missing');
    });
    await probe(`fundamentals ${ticker}`,`/v1/fundamentals/summary?cik=${cik}&frequency=annual`,fund,200,generation);
  }
  for(const [i,url] of origins.entries()){
    const res=await request(url,null);
    await res.body?.cancel();
    requireThat([401,403,404,410].includes(res.status),`direct origin ${i+1}: denial not established (${res.status})`);
    console.log(JSON.stringify({check:`approved direct origin ${i+1}`,status:res.status}));passed++;
  }
  // This receipt covers only requested HTTP probes. It does not assert that the
  // origin inventory is complete, login was interactive/MFA, a subscription
  // changed through Stripe, a restore worked, or release regressions passed.
  console.log(JSON.stringify({checkedAt:new Date().toISOString(),passed,scope:'read-only HTTP observations; other release gates require independent evidence'}));
}
main().catch(error=>{
  // Fetch/URL errors can contain confidential URLs; emit only controlled text.
  const message=typeof error?.message==='string'&&/^(missing CS13_|approved |incorrect input |two distinct |fresh permitted|[a-zA-Z -]+(?:NVDA|KDP|AAPL|SPGI)?[a-zA-Z -]*: unexpected status \d{3}|direct origin \d+: denial not established)/.test(error.message)?error.message:'probe failed; review approved configuration and controlled provider logs';
  console.error(message);process.exitCode=1;
});

// Isolated billing reconciler; no customer creation or charging. The webhook only
// invalidates stale grants. A fresh Stripe API read is authoritative, not event order.
const products=new Map([['capital-signal-ownership','ownership'],['capital-signal-fundamentals','fundamentals']]);
const customerId=id=>typeof id==='string'&&/^cus_[A-Za-z0-9]{1,128}$/.test(id);
const encode=new TextEncoder();
const nowSeconds=()=>Math.floor(Date.now()/1000);
const response=(status)=>new Response(null,{status,headers:{'Cache-Control':'no-store'}});
async function readLimited(request,max=262144){
  if(!request.body)throw Error('body');
  const chunks=[];let size=0;const reader=request.body.getReader();
  try{
    for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;
      if(size>max)throw Error('size');chunks.push(value);}
  }catch(e){await reader.cancel().catch(()=>{});throw e;}finally{reader.releaseLock();}
  const raw=new Uint8Array(size);let i=0;for(const part of chunks){raw.set(part,i);i+=part.length;}return raw;
}
export async function verifyStripe(raw,header,secret,now=nowSeconds()){
  if(!Number.isSafeInteger(now)||typeof secret!=='string'||!secret.startsWith('whsec_')||!header||header.length>4096)return false;
  const fields=header.split(',').map(x=>x.split('='));
  const times=fields.filter(p=>p.length===2&&p[0]==='t').map(p=>p[1]);
  const signatures=fields.filter(p=>p.length===2&&p[0]==='v1').map(p=>p[1]).filter(s=>/^[a-f0-9]{64}$/.test(s));
  if(times.length!==1||!/^\d{1,12}$/.test(times[0])||Math.abs(now-Number(times[0]))>300||!signatures.length)return false;
  const prefix=encode.encode(times[0]+'.');const signed=new Uint8Array(prefix.length+raw.length);signed.set(prefix);signed.set(raw,prefix.length);
  const key=await crypto.subtle.importKey('raw',encode.encode(secret),{name:'HMAC',hash:'SHA-256'},false,['verify']);
  for(const sig of signatures){
    const bytes=Uint8Array.from(sig.match(/../g),s=>parseInt(s,16));
    if(await crypto.subtle.verify('HMAC',key,bytes,signed))return true;
  }
  return false;
}
export async function receiveWebhook(request,env,now=nowSeconds()){
  try{
    const url=new URL(request.url);
    if(url.origin!==env.BILLING_ORIGIN||url.protocol!=='https:'||url.pathname!=='/stripe/events'||url.search)return response(404);
    if(request.method!=='POST')return response(405);
    if(!env.ENTITLEMENTS_DB||!['test','live'].includes(env.STRIPE_MODE)||!env.STRIPE_WEBHOOK_SECRET)return response(503);
    let raw;try{raw=await readLimited(request);}catch{return response(400);}
    if(!await verifyStripe(raw,request.headers.get('Stripe-Signature'),env.STRIPE_WEBHOOK_SECRET,now))return response(400);
    let event;try{event=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));}catch{return response(400);}
    if(event.object!=='event'||event.livemode!==(env.STRIPE_MODE==='live'))return response(400);
    if(event.type!=='entitlements.active_entitlement_summary.updated')return response(204);
    const id=event.data?.object?.customer;
    if(!customerId(id))return response(400);
    // Duplicate and out-of-order events are safe: invalidate rather than grant.
    // Atomic revision bump invalidates any reconciliation already in flight.
    await env.ENTITLEMENTS_DB.prepare("UPDATE organizations SET billing_state='pending',billing_valid_until=0,billing_retry_at=0,billing_revision=billing_revision+1 WHERE stripe_customer_id=?").bind(id).run();
    return response(204);
  }catch{return response(503);}
}
async function fetchActive(env,id,fetcher){
  if(!customerId(id)||!['test','live'].includes(env.STRIPE_MODE)||typeof env.STRIPE_API_KEY!=='string'||
    !new RegExp('^(?:sk|rk)_'+env.STRIPE_MODE+'_').test(env.STRIPE_API_KEY))throw Error('configuration');
  const result=new Set();const seen=new Set();let cursor;
  for(let page=0;page<10;page++){
    const url=new URL('https://api.stripe.com/v1/entitlements/active_entitlements');
    url.searchParams.set('customer',id);url.searchParams.set('limit','100');
    if(cursor)url.searchParams.set('starting_after',cursor);
    const res=await fetcher(url,{headers:{Authorization:'Bearer '+env.STRIPE_API_KEY,'Stripe-Version':'2026-12-16.endive'},redirect:'manual',signal:AbortSignal.timeout(10000)});
    if(!res.ok)throw Error('stripe');
    const data=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await readLimited(res,1048576)));
    if(data.object!=='list'||!Array.isArray(data.data)||typeof data.has_more!=='boolean'||data.data.length>100)throw Error('stripe result');
    for(const item of data.data){
      if(item.object!=='entitlements.active_entitlement'||typeof item.id!=='string'||!/^ent_[A-Za-z0-9_]{1,160}$/.test(item.id)||seen.has(item.id)||item.livemode!==(env.STRIPE_MODE==='live'))throw Error('stripe result');
      seen.add(item.id); if(products.has(item.lookup_key))result.add(products.get(item.lookup_key));
    }
    if(!data.has_more)return result;
    if(!data.data.length)throw Error('pagination');
    cursor=data.data.at(-1).id;
  }
  throw Error('pagination limit');
}
export async function reconcileOne(env,org,{fetcher=globalThis.fetch.bind(globalThis),clock=nowSeconds}={}){
  const db=env.ENTITLEMENTS_DB;
  // Claim a new revision, so concurrent refreshes cannot overwrite newer state.
  // A failure denies paid access until a successful bounded reconciliation.
  const claim=await db.prepare("UPDATE organizations SET billing_revision=billing_revision+1,billing_state='pending',billing_valid_until=0,billing_retry_at=? WHERE org_id=? AND stripe_customer_id=? AND billing_revision=? RETURNING billing_revision").bind(clock()+120,org.org_id,org.stripe_customer_id,org.billing_revision).first();
  if(!claim)return false;
  const version=claim.billing_revision;
  let active;
  try{active=await fetchActive(env,org.stripe_customer_id,fetcher);}
  catch(e){
    const backoff=Math.min(3600,60*2**Math.min(6,org.billing_failures||0));
    await db.prepare("UPDATE organizations SET billing_failures=billing_failures+1,billing_retry_at=? WHERE org_id=? AND stripe_customer_id=? AND billing_revision=?").bind(clock()+backoff,org.org_id,org.stripe_customer_id,version).run();
    throw e;
  }
  const now=clock();
  const guard="EXISTS(SELECT 1 FROM organizations WHERE org_id=? AND stripe_customer_id=? AND billing_revision=?)";
  const queries=[db.prepare("UPDATE product_grants SET enabled=0 WHERE org_id=? AND source='stripe' AND "+guard).bind(org.org_id,org.org_id,org.stripe_customer_id,version)];
  for(const product of active){
    queries.push(db.prepare("INSERT INTO product_grants(org_id,product,source,enabled,starts_at,ends_at) SELECT ?,?,'stripe',1,?,NULL WHERE "+guard+" ON CONFLICT(org_id,product,source) DO UPDATE SET enabled=1,starts_at=excluded.starts_at,ends_at=NULL").bind(org.org_id,product,now,org.org_id,org.stripe_customer_id,version));
  }
  queries.push(db.prepare("UPDATE organizations SET billing_state='current',billing_valid_until=?,billing_failures=0,billing_retry_at=0 WHERE org_id=? AND stripe_customer_id=? AND billing_revision=?").bind(now+900,org.org_id,org.stripe_customer_id,version));
  const result=await db.batch(queries);
  return result.at(-1)?.meta?.changes===1;
}
// Bounded refresh loop. Operator must provision and verify a cron trigger separately.
export async function reconcileDue(env,clock=nowSeconds){
  const now=clock();
  const due=await env.ENTITLEMENTS_DB.withSession('first-primary').prepare(
   "SELECT org_id,stripe_customer_id,billing_revision,billing_failures FROM organizations WHERE enabled=1 AND stripe_customer_id IS NOT NULL AND billing_retry_at<=? AND (billing_state!='current' OR billing_valid_until<=?) ORDER BY billing_valid_until,org_id LIMIT 10").bind(now,now+300).all();
  let refreshed=0,failed=0;
  for(const org of due.results){
    try{if(await reconcileOne(env,org,{clock}))refreshed++;}catch{failed++;}
  }
  return {examined:due.results.length,refreshed,failed};
}
export default {fetch(request,env){return receiveWebhook(request,env);},scheduled(_controller,env,ctx){ctx.waitUntil(reconcileDue(env).then(result=>{console.log('billing_reconcile',result);if(result.failed)throw Error('billing refresh incomplete');}));}};

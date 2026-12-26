// Isolated billing reconciler; no customer creation or charging. The webhook only
// invalidates stale grants. A fresh Stripe API read is authoritative, not event order.
import {deadline,discardBody,readBounded} from './bounded-io.mjs';
const products=new Map([['capital-signal-ownership','ownership'],['capital-signal-fundamentals','fundamentals']]);
const customerId=id=>typeof id==='string'&&/^cus_[A-Za-z0-9]{1,128}$/.test(id);
const encode=new TextEncoder();
const nowSeconds=()=>Math.floor(Date.now()/1000);
const response=(status)=>new Response(null,{status,headers:{'Cache-Control':'no-store'}});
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
async function assertTestDatabase(env) {
  if(env.CS13_ENVIRONMENT!=='staging'||env.STRIPE_MODE!=='test'||!env.ENTITLEMENTS_DB)throw Error('isolated staging configuration required');
  const row=await env.ENTITLEMENTS_DB.withSession('first-primary').prepare("SELECT mode FROM access_environment WHERE singleton=?").bind(1).first();
  if(row?.mode!=='staging')throw Error('isolated staging database required');
}
export async function receiveWebhook(request,env,now=nowSeconds(),{bodyTimeoutMs=5000}={}){
  try{
    const url=new URL(request.url);
    if(url.origin!==env.BILLING_ORIGIN||url.protocol!=='https:'||url.pathname!=='/stripe/events'||url.search)return response(404);
    if(request.method!=='POST')return response(405);
    // This release candidate is test-only. Live provider configuration requires
    // a distinct reviewed release; no mode switch through environment alone.
    if(!env.STRIPE_WEBHOOK_SECRET)return response(503);
    if(env.CS13_ENVIRONMENT!=='staging'||env.STRIPE_MODE!=='test'||!env.ENTITLEMENTS_DB)return response(503);
    const limit=deadline(bodyTimeoutMs);let raw;
    try{raw=await readBounded(request,262144,limit);}catch{return response(400);}finally{discardBody(request);limit.close();}
    if(!await verifyStripe(raw,request.headers.get('Stripe-Signature'),env.STRIPE_WEBHOOK_SECRET,now))return response(400);
    let event;try{event=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));}catch{return response(400);}
    if(event.object!=='event'||event.livemode!==false)return response(400);
    await assertTestDatabase(env);
    if(event.type!=='entitlements.active_entitlement_summary.updated')return response(204);
    const id=event.data?.object?.customer;
    if(!customerId(id)||typeof event.id!=='string'||!/^evt_[A-Za-z0-9_]{1,160}$/.test(event.id))return response(400);
    // D1 batch is transactional: an event is consumed exactly once, and the
    // revision bump invalidates any in-flight reconciliation. Unmapped customers
    // are ignored without creating records. Out-of-order events can only invalidate.
    const db=env.ENTITLEMENTS_DB;
    await db.batch([
      db.prepare("INSERT OR IGNORE INTO stripe_webhook_events(event_id,customer_id,received_at) SELECT ?,?,? WHERE EXISTS(SELECT 1 FROM organizations WHERE stripe_customer_id=?)").bind(event.id,id,now,id),
      db.prepare("UPDATE organizations SET billing_state='pending',billing_valid_until=0,billing_retry_at=0,billing_revision=billing_revision+1 WHERE stripe_customer_id=? AND EXISTS(SELECT 1 FROM stripe_webhook_events WHERE event_id=? AND customer_id=? AND processed=0)").bind(id,event.id,id),
      db.prepare("UPDATE stripe_webhook_events SET processed=1 WHERE event_id=? AND customer_id=? AND processed=0").bind(event.id,id),
    ]);
    return response(204);
  }catch{return response(503);}
}
async function fetchActive(env,id,fetcher,providerTimeoutMs){
  if(!customerId(id)||env.STRIPE_MODE!=='test'||typeof env.STRIPE_API_KEY!=='string'||
    !/^rk_test_/.test(env.STRIPE_API_KEY))throw Error('configuration');
  const result=new Set(),seen=new Set();let cursor;
  // One deadline for the entire paginated customer read. Never extend grant
  // validity from a partial or slow list; a failed refresh stays pending.
  const limit=deadline(providerTimeoutMs);
  try{
    for(let page=0;page<10;page++){
      const url=new URL('https://api.stripe.com/v1/entitlements/active_entitlements');
      url.searchParams.set('customer',id);url.searchParams.set('limit','100');
      if(cursor)url.searchParams.set('starting_after',cursor);
      let res,data;
      try{
        res=await limit.fetchResponse(signal=>fetcher(url,{headers:{Authorization:'Bearer '+env.STRIPE_API_KEY,'Stripe-Version':'2026-12-16.endive'},redirect:'manual',signal}));
        if(res.status!==200)throw Error('stripe');
        data=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await readBounded(res,1048576,limit)));
      }finally{discardBody(res);}
      if(data.object!=='list'||!Array.isArray(data.data)||typeof data.has_more!=='boolean'||data.data.length>100)throw Error('stripe result');
      for(const item of data.data){
        if(item.object!=='entitlements.active_entitlement'||typeof item.id!=='string'||!/^ent_[A-Za-z0-9_]{1,160}$/.test(item.id)||seen.has(item.id)||item.livemode!==false||typeof item.lookup_key!=='string')throw Error('stripe result');
        seen.add(item.id); if(products.has(item.lookup_key))result.add(products.get(item.lookup_key));
      }
      if(!data.has_more)return result;
      if(!data.data.length)throw Error('pagination');
      cursor=data.data.at(-1).id;
    }
    throw Error('pagination limit');
  }finally{limit.close();}
}
export async function reconcileOne(env,org,{fetcher=globalThis.fetch.bind(globalThis),clock=nowSeconds,providerTimeoutMs=12000}={}){
  if(env.STRIPE_MODE!=='test'||typeof env.STRIPE_API_KEY!=='string'||!/^rk_test_/.test(env.STRIPE_API_KEY))throw Error('test billing configuration required');
  await assertTestDatabase(env);
  const db=env.ENTITLEMENTS_DB;
  // Claim a new revision, so concurrent refreshes cannot overwrite newer state.
  // A failure denies paid access until a successful bounded reconciliation.
  const claim=await db.prepare("UPDATE organizations SET billing_revision=billing_revision+1,billing_state='pending',billing_valid_until=0,billing_retry_at=? WHERE org_id=? AND stripe_customer_id=? AND billing_revision=? RETURNING billing_revision").bind(clock()+120,org.org_id,org.stripe_customer_id,org.billing_revision).first();
  if(!claim)return false;
  const version=claim.billing_revision;
  let active;
  try{active=await fetchActive(env,org.stripe_customer_id,fetcher,providerTimeoutMs);}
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
  if(env.STRIPE_MODE!=='test'||typeof env.STRIPE_API_KEY!=='string'||!/^rk_test_/.test(env.STRIPE_API_KEY))throw Error('test billing configuration required');
  await assertTestDatabase(env);
  // Bounded retention sweep; longer than Stripe's normal webhook resend window.
  await env.ENTITLEMENTS_DB.prepare("DELETE FROM stripe_webhook_events WHERE event_id IN (SELECT event_id FROM stripe_webhook_events WHERE received_at<? ORDER BY received_at LIMIT 1000)").bind(now-35*86400).run();
  const due=await env.ENTITLEMENTS_DB.withSession('first-primary').prepare(
   "SELECT org_id,stripe_customer_id,billing_revision,billing_failures FROM organizations WHERE enabled=1 AND stripe_customer_id IS NOT NULL AND billing_retry_at<=? AND (billing_state!='current' OR billing_valid_until<=?) ORDER BY billing_valid_until,org_id LIMIT 10").bind(now,now+300).all();
  let refreshed=0,failed=0;
  for(const org of due.results){
    try{if(await reconcileOne(env,org,{clock}))refreshed++;}catch{failed++;}
  }
  return {examined:due.results.length,refreshed,failed};
}
export default {fetch(request,env){return receiveWebhook(request,env);},scheduled(_controller,env,ctx){ctx.waitUntil(reconcileDue(env).then(result=>{console.log('billing_reconcile',result);if(result.failed)throw Error('billing refresh incomplete');}));}};

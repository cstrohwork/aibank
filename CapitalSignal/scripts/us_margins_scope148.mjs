// Cache-only trailing margin extension to the Scope137-147 supplemental
// census. Scope137 had no 35/35 controls. Never backfill a projection cell.
import {match} from "./us_revenue_scope131.mjs";
import {visible} from "./us_cash_scope130.mjs";
import {complete as cash138} from "./us_delta_scope138.mjs";
import {complete as cash139} from "./us_delta_scope139.mjs";
import {complete as cash140} from "./us_delta_scope140.mjs";
import {complete as cash141} from "./us_delta_scope141.mjs";
import {complete as cash142} from "./us_delta_scope142.mjs";
import {complete as cash143} from "./us_delta_scope143.mjs";
import {complete as cash144} from "./us_delta_scope144.mjs";
import {complete as cash145} from "./us_delta_scope145.mjs";
import {complete as cash146} from "./us_delta_scope146.mjs";
import {complete as cash147} from "./us_delta_scope147.mjs";
const sources=[[138,cash138,10],[139,cash139,13],[140,cash140,9],[141,cash141,5],[142,cash142,11],[143,cash143,8],[144,cash144,2],[145,cash145,6],[146,cash146,10],[147,cash147,3]];

const revision="f49df45ea0f3b185ffc9fd8b2da00d6789a374a1",vintage="2026-12-23";
const version="cs227.us.ttm_margin.148.1";
const tag="RevenueFromContractWithCustomerExcludingAssessedTax";
const ok=(b,m)=>{if(!b)throw Error(m);};
const day=s=>Date.parse(s)/86400000;
const same=(a,b)=>["accession","filed","form","start_date","end_date"].every(k=>a[k]===b[k]);
const catalog={
  version,as_of:vintage,period_type:"ttm",currency:"USD",
  revenue:"FY plus current YTD less matched prior YTD. Tie to three reported quarters plus FY less nine months, including off-calendar FYs.",
  fcf_margin:"(OCF minus positive-outflow capex) / positive revenue for the same four quarters. No quarterly ratio averaging.",
  yoy:"100 times current unrounded ratio less 100 times prior unrounded ratio, in percentage points. Adjacent comparable years only.",
  precision:"Safe integer USD operands. Round review outputs to 12 decimal places.",
  evidence:"One-based Companyfacts ordinals per field. Dates describe filing days only. No publication or historical cache availability inferred."
};

export function bindCash(cache,r){
  const f=cache.fields[r.cache_metric]?.[r.cache_ordinal-1];
  ok(f && visible(f) && r.cik===cache.cik && r.source_url===cache.source_url &&
    !r.source_url_override && !r.conflict && !r.mapping_hold && Number.isSafeInteger(f.val) &&
    f.accn===r.accession && f.filed===r.filed && f.form===r.form && f.start===r.start_date &&
    f.end===r.end_date && f.taxonomy===r.taxonomy && f.tag===r.tag && f.unit===r.unit &&
    f.val===r.value && (f.frame??null)===(r.cache_frame??null),"cash ordinal");
  return r;
}

export function ratio(fcf,revenue){
  if(!Number.isSafeInteger(fcf)||!Number.isSafeInteger(revenue))return {reason:"unsafe_or_missing_amount"};
  if(revenue<=0)return {reason:revenue===0?"zero_revenue":"negative_revenue"};
  return {reason:null,margin:fcf/revenue,sign:Math.sign(fcf)};
}

export function windowFor(cash,q,series,i){
  const oc=cash.bridges["operating_cash_flow/"+i],cap=cash.bridges["capital_expenditure/"+i];
  const [start,end]=cash.windows["free_cash_flow/ttm/"+i];
  const audit=[],reasons=[];
  function leg(b){
    ok(!b.reason && b.ids.length===3,"cash bridge");
    const refs=b.ids.map(id=>cash.evidence[id]);
    const [fy,now,then]=refs.map(r=>r.value);
    ok(Number.isSafeInteger(fy-then) && Number.isSafeInteger(b.amount) &&
      fy-then+now===b.amount,"cash tie");
    return refs;
  }
  const anchors=leg(oc),cost=leg(cap);
  if(!anchors.every((a,k)=>same(a,cost[k]) && a.form===(k?"10-Q":"10-K")))
    reasons.push("cash_basis");
  if(cost.some(r=>r.value<0)||cap.amount<0)reasons.push("negative_capex");
  const [fy,now,then]=anchors;
  const widths=[now,then].map(a=>day(a.end_date)-day(a.start_date)+1);
  const yearEnd=q.periods.indexOf(fy.end_date,i),offset=yearEnd-i;
  ok([1,2,3].includes(offset),"annual boundary");
  const flow=q.statements.cash_flow;
  const [oc9,cap9]=["operating_cash_flow","capital_expenditure"].map(name=>{
    const cell=flow[name][yearEnd];
    ok(cell[3]==="cumulative_difference" && cell[4].length===2,"Q4 basis");
    return "q/"+cell[4][1];
  });
  const nine=cash.evidence[oc9],q4start=flow.operating_cash_flow[yearEnd][2];
  const days=day(end)-day(start)+1,q4days=day(fy.end_date)-day(q4start)+1;
  const nineDays=day(nine.end_date)-day(nine.start_date)+1;
  if(!same(nine,cash.evidence[cap9]) || nine.form!=="10-Q" || nine.start_date!==fy.start_date ||
     day(q4start)!==day(nine.end_date)+1 || !(nineDays>=266 && nineDays<=280) ||
     fy.start_date!==then.start_date || day(start)!==day(then.end_date)+1 ||
     now.end_date!==end || end!==q.periods[i] || day(now.start_date)!==day(fy.end_date)+1 ||
     !(q4days>=84 && q4days<=98) || !(days>=364 && days<=366) ||
     widths.some(n=>!(n>=84*offset && n<=98*offset)) ||
     Math.abs(widths[0]-widths[1])>3)reasons.push("fiscal_mismatch");

  function revenue(label,ref){
    const z=match(series,ref);
    audit.push({label,candidates:z.rows.map(f=>f.ordinal),selected:z.fact?.ordinal??null,reason:z.reason??null});
    if(z.reason)reasons.push(z.reason);
    return z.fact?.val??null;
  }
  const [annual,current,prior]=anchors.map((r,k)=>revenue(["fy","current_ytd","prior_ytd"][k],r));
  const cells=q.statements.income_statement.revenue;
  const nineMonths=revenue("fy_9m",nine);
  let last=then.end_date,before=0,after=0;
  for(let j=i+3;j>=i;j--){
    if(j===yearEnd){
      if(day(last)+1!==day(q4start))reasons.push("q4_boundary");
      last=fy.end_date;
      continue;
    }
    const cell=cells[j];
    if(!cell || cell[3]!=="reported" || cell[4].length!==1){reasons.push("missing_discrete_quarter");break;}
    const [a,filed,form,tax,t,s,e,v,u,override]=q.sources[cell[4][0]];
    const amount=revenue("quarter_"+j,{accession:a,filed,form,start_date:s,end_date:e});
    const days=day(e)-day(last);
    const aligned=["operating_cash_flow","capital_expenditure"].every(name=>{
      const cashCell=q.statements.cash_flow[name][j];
      const ref=cashCell && q.sources[cashCell[4][0]];
      return ref && ref[0]===a && ref[1]===filed && ref[2]===form && ref[6]===e && cashCell[2]===s;
    });
    if(!aligned || t!==tag || tax!=="us-gaap" || form!=="10-Q" || override!==null ||
       v!==amount || cell[0]!==amount || u!=="USD" || cell[1]!==u || cell[2]!==s ||
       e!==q.periods[j] || day(s)!==day(last)+1 || !(days>=84 && days<=98))reasons.push("quarter_basis");
    last=e;
    if(j>yearEnd)before+=v;
    else after+=v;
    if(!Number.isSafeInteger(before)||!Number.isSafeInteger(after))reasons.push("unsafe_amount");
  }
  if(after!==current || prior===null || nineMonths===null || nineMonths-prior!==before)
    reasons.push("ytd_reconciliation");
  const q4=annual===null||nineMonths===null?null:annual-nineMonths;
  const direct=series.filter(r=>visible(r) && r.start===q4start && r.end===fy.end_date);
  audit.push({label:"q4_crosscheck",candidates:direct.map(r=>r.ordinal),selected:null});
  if(direct.some(r=>r.val!==q4))reasons.push("direct_disagreement");
  const cell=cells[yearEnd];
  if(cell!==null){
    const refs=direct.filter(r=>r.tag===tag && JSON.stringify(q.sources[cell[4][0]])===
      JSON.stringify([r.accn,r.filed,r.form,r.taxonomy,r.tag,r.start,r.end,r.val,r.unit,null]));
    if(refs.length!==1 || cell[4].length!==1 || cell[3]!=="reported" || cell[0]!==q4 ||
      cell[1]!=="USD" || cell[2]!==q4start)reasons.push("reported_q4_basis");
    else audit.at(-1).selected=refs[0].ordinal;
  }
  if(!reasons.length && (!Number.isSafeInteger(q4)||q4<=0))
    reasons.push(!Number.isSafeInteger(q4)?"unsafe_amount":q4===0?"zero_q4":"negative_q4");
  const ttm=annual===null||prior===null||current===null?null:annual-prior+current,fcf=oc.amount-cap.amount;
  if(!reasons.length && (!Number.isSafeInteger(annual-prior)||ttm!==before+q4+after))reasons.push("strip_reconciliation");
  const result=ratio(fcf,ttm);
  if(result.reason)reasons.push(result.reason);
  const reason=reasons[0]??null;
  return {start_date:start,period_end:end,days,offset,q4_start:q4start,q4_end:fy.end_date,projection_q4_missing:cell===null,
    strip:{before_q4:before,after_q4:after,annual,current_ytd:current,prior_ytd:prior,nine_months:nineMonths,
      before_difference:prior===null||nineMonths===null?null:before-(nineMonths-prior),
      after_difference:current===null?null:after-current},
    cash_ids:[...new Set([...oc.ids,...cap.ids,oc9,cap9])],audit,reason,reasons:[...new Set(reasons)],fcf,
    revenue:reason?null:ttm,margin:reason?null:result.margin,sign:reason?null:result.sign};
}

export function change(a,b){
  const reason=a.reason||b.reason||(![a,b].every(w=>w.days>=364 && w.days<=366) ||
    a.offset!==b.offset || day(b.period_end)+1!==day(a.start_date) ||
    Math.abs(a.days-b.days)>3?"incomparable_years":null);
  return {reason,points:reason?null:100*(a.margin-b.margin),
    sign_change:reason?null:a.sign*b.sign<0};
}

function build(io,b,n,files){
  const {cik}=b,{projection,gzip}=files;
  const d=JSON.parse(io.text(projection)),plain=io.unpack(gzip),cache=JSON.parse(plain);
  ok(d.issuer.cik===cik && cache.cik===cik && d.as_of===vintage &&
    /^[a-f0-9]{64}$/.test(cache.source_sha256),"source");
  ok(!["0000002809","0001389170","0001825088"].includes(cik),"upstream hold");
  const series=cache.fields.revenue.map((r,j)=>({...r,ordinal:j+1}));
  const cash=b.metrics.filter(m=>m.period_type==="ttm" && m.metric==="free_cash_flow");
  const actual=cash.find(m=>m.calculation==="actual"),yoy=cash.find(m=>m.calculation==="yoy");
  const windows=[0,4].map(i=>windowFor(b,d.views.quarterly.statement_history,series,i));
  const [a,z]=windows,delta=change(a,z);
  ok(a.fcf===actual.review_value && z.fcf>0 &&
    Number((a.fcf/z.fcf-1).toFixed(12))===yoy.review_value,"FCF reconciliation");
  const evidence={};
  for(const id of yoy.input_ids)evidence[id]=bindCash(cache,b.evidence[id]);
  windows.forEach((w,j)=>{
    const ids=j?yoy.input_ids.filter(id=>!actual.input_ids.includes(id)):actual.input_ids.slice();
    for(const ordinal of new Set(w.audit.flatMap(x=>x.candidates))){
      const f=series[ordinal-1],id="revenue/"+ordinal;
      evidence[id]={...f,cache_metric:"revenue",cache_ordinal:ordinal,accession:f.accn,
        source_url:cache.source_url,cik,value:f.val,start_date:f.start,end_date:f.end};
      ids.push(id);
    }
    w.input_ids=[...new Set([...ids,...w.cash_ids])];
  });
  function metric(indices,reason,value){
    const first=windows[indices[0]],calculation=indices.length===2?"yoy":"actual";
    const input_ids=[...new Set(indices.flatMap(i=>windows[i].input_ids))];
    const last=input_ids.map(id=>evidence[id].filed).sort().at(-1);
    ok(last<=vintage,"future source");
    return {key:[cik,"ttm",first.period_end,"fcf_margin",calculation,vintage,version],
      cik,period_type:"ttm",metric:"fcf_margin",calculation,formula_version:version,
      currency:"USD",unit:calculation==="yoy"?"percentage_points":"ratio",as_of:vintage,
      start_date:first.start_date,period_end:first.period_end,end_date:first.period_end,
      windows:indices,input_ids,last_input_filed_on:reason?null:last,reason,
      sign_change:calculation==="yoy"?delta.sign_change:null,
      status:reason?"held":"source_review",review_value:reason?null:Number(value.toFixed(12)),
      value:null,exportable:false};
  }
  return {cik,scope:n,source_url:cache.source_url,retrieved_at:cache.retrieved_at,source_sha256:cache.source_sha256,
    packed:io.sha(gzip),decoded:io.sha(plain),projection:io.sha(projection),parent:io.sha(JSON.stringify(b)+"\n"),
    evidence,windows,metrics:[metric([0],a.reason,a.margin),metric([1],z.reason,z.margin),
      metric([0,1],delta.reason,delta.points)]};
}

export function prepare(io){
  const issuers=[];
  for(const [n,complete,count] of sources){
    const start=issuers.length;
    for(let i=0;i<Math.ceil(count/4);i++){
      // Reuse the exact bytes already checked by the parent packet digests.
      const files=new Map();
      const read=path=>{
        const bytes=io.read(path);
        const m=/\/(companyfacts|read_projection)\/(\d{10})[.-]/.exec(path);
        if(m){
          if(!files.has(m[2]))files.set(m[2],{});
          files.get(m[2])[m[1]==="companyfacts"?"gzip":"projection"]=bytes;
        }
        return bytes;
      };
      const lines=complete({...io,read},"full"+(i+1)).trimEnd().split("\n");
      for(const line of lines){
        const b=JSON.parse(line);
        issuers.push(build(io,b,n,files.get(b.cik)));
      }
    }
    ok(issuers.length===start+count,"scope denominator");
  }
  ok(issuers.length===77 && new Set(issuers.map(x=>x.cik)).size===77,"issuer denominator");
  return {revision,catalog,supplemental_ranks:862,issuers,approved:false,admitted:0};
}

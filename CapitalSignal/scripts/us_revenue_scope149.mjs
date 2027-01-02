// Offline Scope149. No changes to normalized projections or parent decisions.
import {complete} from "./us_delta_scope143.mjs";
import {windowFor,change} from "./us_margins_scope148.mjs";
import {match} from "./us_revenue_scope131.mjs";
const parent="6020526bd9e61eb3197ecb7fc388245f592b6ef74b2be0b390ebf25266722015";
const revision="073d08d5fad51316d9d4748cd7bda829df152a94",vintage="2026-12-23",version="cs227.us.revenue.149.1";
const root="CapitalSignal/data/fundamentals/";
const ok=(v,m)=>{if(!v)throw Error(m);};
const catalog={version,vintage,currency:"USD",
  actual:"Trailing revenue from FY plus current YTD less prior YTD, checked against the four fiscal quarters.",
  yoy:"Current / prior - 1 on adjacent comparable positive windows. Retain all parent reconciliation holds.",
  elf:"Separate review only. Same-value discrete Q3 10-Q from both cash legs in place of later 10-K reference. Rerun Scope148. FCF margin change in percentage points.",
  dates:"Earliest retained filing per interval is diagnostic. No assertion of original availability, intraday knowledge or publication."};

// Both cash legs must identify the exact same filing. A matching amount
// without the filing, period and concept is insufficient.
export function aligned(series,reported,oc,cap){
  ok(oc[2]==="10-Q" && [0,1,2,5,6].every(i=>oc[i]===cap[i]) &&
    reported[2]==="10-K" && reported[6]===oc[6] && reported[9]===null,"basis");
  const ref={accession:oc[0],filed:oc[1],form:oc[2],start_date:reported[5],end_date:reported[6]};
  const {fact,reason}=match(series,ref);
  ok(!reason && fact.taxonomy===reported[3] && fact.tag===reported[4] &&
    fact.val===reported[7] && fact.unit===reported[8] && fact.filed<reported[1],"conflicting or missing discrete filing");
  return fact;
}
function elf(io,b){
  const cash=complete(io,"full2").trimEnd().split("\n").map(x=>JSON.parse(x)).find(x=>x.cik===b.cik);
  ok(io.sha(JSON.stringify(cash)+"\n")===b.parent,"cash packet");
  const raw=io.read(root+"read_projection/"+b.cik+"-"+b.projection+".json");
  const gz=io.read(root+"companyfacts/"+b.cik+".json.gz");
  ok(io.sha(raw)===b.projection && io.sha(gz)===b.packed,"generation");
  const series=JSON.parse(io.unpack(gz)).fields.revenue.map((x,j)=>({...x,ordinal:j+1}));
  const q=JSON.parse(io.text(raw)).views.quarterly.statement_history;
  const links=[];
  for(const j of [3,7]){
    const cell=q.statements.income_statement.revenue[j],old=q.sources[cell[4][0]];
    const [oc,cap]=["operating_cash_flow","capital_expenditure"].map(k=>
      q.sources[q.statements.cash_flow[k][j][4][0]]);
    const r=aligned(series,old,oc,cap),item=b.windows[j===3?0:1].audit.find(x=>x.label==="quarter_"+j);
    ok(item.candidates.includes(r.ordinal) && b.evidence["revenue/"+r.ordinal].accn===r.accn &&
      b.evidence["revenue/"+item.selected].accn===old[0],"audit");
    links.push({quarter:j,projection_ordinal:item.selected,matched_ordinal:r.ordinal,accession:r.accn,filed:r.filed});
    // Only the local reference changes. Keep the reported number and period.
    cell[4]=[q.sources.push([r.accn,r.filed,r.form,r.taxonomy,r.tag,r.start,r.end,r.val,r.unit,null])-1];
  }
  const windows=[0,4].map((i,j)=>{
    const w=windowFor(cash,q,series,i),prior=b.windows[j];
    ok(prior.reasons.join()==="quarter_basis" && !w.reason && w.fcf===prior.fcf &&
      JSON.stringify(w.strip)===JSON.stringify(prior.strip),"rebinding");
    return {...w,input_ids:prior.input_ids};
  });
  return {links,windows};
}

function chronology(b,w){
  const observations=w.audit.map(item=>{
    const rows=item.candidates.map(n=>b.evidence["revenue/"+n]).sort((a,b)=>
      a.filed<b.filed?-1:a.filed>b.filed?1:a.ordinal-b.ordinal);
    const selected=item.selected===null?null:b.evidence["revenue/"+item.selected];
    const first=rows[0]?.filed??null;
    return {label:item.label,earliest_retained:first,matched_filed:selected?.filed??null,
      later_reference:selected?selected.filed>first:null,competing:new Set(rows.map(r=>r.val)).size>1,
      ordinals:rows.map(r=>r.ordinal)};
  });
  return {observations,first_public_at:null,prior_reason:w.reason,
    before_difference:w.strip.before_difference,after_difference:w.strip.after_difference};
}

export function growth(now,prior){
  if(!Number.isSafeInteger(now)||!Number.isSafeInteger(prior))return {reason:"missing_or_unsafe"};
  if(prior===0)return {reason:"zero_base"};
  if(Math.sign(now)*Math.sign(prior)<0)return {reason:"sign_change"};
  if(prior<0)return {reason:"negative_base"};
  return {reason:null,amount:now/prior-1};
}
function issuer(io,b){
  const extra=b.cik==="0001600033"?elf(io,b):null;
  const windows=extra?.windows??b.windows,[a,z]=windows;
  const compare=change(a,z);
  const metrics=[];
  function add(metric,indices,reason,amount){
    const yoy=indices.length===2,calculation=yoy?"yoy":"actual",w=windows[indices[0]];
    const input_ids=[...new Set(indices.flatMap(i=>windows[i].input_ids))];
    const last=input_ids.map(id=>b.evidence[id].filed).sort().at(-1);
    ok(last<=vintage && (reason||Number.isFinite(amount)),"metric");
    const unit=metric==="revenue"?(yoy?"ratio":"USD"):(yoy?"percentage_points":"ratio");
    metrics.push({key:[b.cik,"ttm",w.period_end,metric,calculation,vintage,version],cik:b.cik,
      formula_version:version,as_of:vintage,period_type:"ttm",start_date:w.start_date,period_end:w.period_end,
      end_date:w.period_end,metric,calculation,currency:"USD",unit,windows:indices,input_ids,
      last_input_filed_on:reason?null:last,status:reason?"held":"source_review",reason,
      review_value:reason?null:unit==="USD"?amount:Number(amount.toFixed(12)),value:null,exportable:false});
  }
  windows.forEach((w,i)=>add("revenue",[i],w.reason,w.revenue));
  const g=growth(a.revenue,z.revenue);
  add("revenue",[0,1],compare.reason||g.reason,g.amount);
  if(extra){
    windows.forEach((w,i)=>add("fcf_margin",[i],w.reason,w.margin));
    add("fcf_margin",[0,1],compare.reason,compare.points);
  }
  const {cik,source_url,source_sha256,packed,decoded,projection,retrieved_at,evidence}=b;
  return {cik,source_url,source_sha256,packed,decoded,projection,retrieved_at,
    original_audit:b.windows.map(w=>chronology(b,w)),links:extra?.links??[],evidence,windows,metrics};
}
export function prepare(io,bytes){
  ok(io.sha(bytes)===parent,"parent digest");
  const data=JSON.parse(io.text(bytes));
  ok(data.issuers.length===77 && !data.approved && data.admitted===0,"parent");
  return {revision,parent,catalog,issuers:data.issuers.map(b=>issuer(io,b)),approved:false,admitted:0};
}

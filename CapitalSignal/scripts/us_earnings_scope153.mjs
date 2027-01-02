// Offline #227 current-US income review. Keep parent and consolidated concepts distinct.
import {visible} from "./us_cash_vintage_scope122.mjs";
import {growth} from "./us_revenue_scope149.mjs";
import {comparable} from "./us_fiscal_scope151.mjs";
import {match} from "./us_gross_scope152.mjs";

const revision="b943251a5f2d82b7b1ea737d497b054a51ce242b";
const parent="ca5761f95cc7791782234b6ba8dfccfcf3cf14d041bded989f972bf0e58a4472";
const receipt="8239075c9ab3b4eb43d93a93da8c50e4bfee4ab826c5fb5e35713590d7855ec8";
const version="cs227.us.earnings.153.1",vintage="2026-12-23",root="CapitalSignal/data/fundamentals/";
const catalog={version,vintage,currency:"USD",
  net_income:"Parent earnings, us-gaap NetIncomeLoss. Keep ProfitLoss observations outside the arithmetic. Match revenue accession, form, filed day and duration.",
  quarterly:"Reported discrete quarters and Q4 as FY minus nine months. Require exact bridge and YTD sums, matching direct observations and projection cells. Scope151 duration and offset guards.",
  ttm:"FY plus current YTD less prior YTD, tied to four contiguous quarters. Adjacent aligned 364–366 day windows.",
  growth:"Current over positive prior minus one. Explicit zero, negative-base and reversal holds.",
  net_margin:"Parent earnings over positive revenue. Changes in percentage points from unrounded ratios.",
  evidence:"Filing-day cutoff. Conflicts hold the whole affected window. Gross and operating exceptions remain separate."};
const ok=(v,m)=>{if(!v)throw Error(m);};
const unique=a=>[...new Set(a)];
const day=d=>Date.parse(d)/86400000;

// The cost figures are attributed to #84's rendered review only. Do not backfill
// cached cost or replace the quarterly observations with cumulative differences.
function reyn(b,c,body){
  const docs=body.trimEnd().split("\n");
  const columns=[
    [0,"030951","2026-01-01","2026-03-31",71,92,"quarter_2"],
    [1,"050419","2026-04-01","2026-06-30",73,94,"quarter_1"],
    [1,"050419","2026-01-01","2026-06-30",72,93,null],
    [2,"069822","2026-07-01","2026-09-30",75,96,"quarter_0"],
    [2,"069822","2026-01-01","2026-09-30",74,95,"current_ytd"]
  ].map(([i,suffix,start,end,r,g,label])=>{
    const accession="0001628280-26-"+suffix;
    const url="https://www.sec.gov/Archives/edgar/data/1786431/"+accession.replaceAll("-","")+"/R2.htm";
    const amounts=[...docs[i].matchAll(/revenue (\d+), cost (\d+), GP (\d+)/g)][label?.startsWith("quarter_")?0:1];
    const [revenue,cost,gross]=amounts.slice(1).map(x=>Number(x)*1000000);
    ok(docs[i].startsWith("- "+url+" ") && revenue-cost===gross,"rendered");
    const a=c.fields.revenue[r-1],z=c.fields.gross_profit[g-1];
    ok(a.val===revenue && z.val===gross && z.tag==="GrossProfit" && a.filed===z.filed &&
      [a,z].every(x=>visible(x) && x.accn===accession && x.start===start && x.end===end && x.form==="10-Q"),"ordinal");
    if(label){
      const o=b.windows[0].observations.find(x=>x.label===label);
      ok(o.revenue==="revenue/"+r && o.gross==="gross_profit/"+g,"prior selection");
    }
    return {url,accession,form:a.form,filed:a.filed,start,end,revenue_ordinal:r,gross_ordinal:g,
      revenue,cost_rendered_only:cost,gross,label};
  });
  const [q1,q2,h1,q3,nine]=columns;
  const delta=(total,parts)=>["revenue","cost_rendered_only","gross"].map(k=>
    total[k]-parts.reduce((s,x)=>s+x[k],0));
  const residuals=[delta(h1,[q1,q2]),delta(nine,[q1,q2,q3]),delta(nine,[h1,q3])];
  ok(b.windows[0].reason==="ytd_reconciliation" && b.windows[0].amount===null &&
    JSON.stringify(residuals)==="[[0,-1000000,1000000],[0,-1000000,1000000],[0,0,0]]","gross hold");
  return {source:"https://github.com/cstrohwork/aibank/issues/84#issuecomment-8309378593",
    receipt,cik:b.cik,columns,residuals,unit:"USD",order:["revenue","cost","gross"],
    residual_basis:["H1-Q1-Q2","9M-Q1-Q2-Q3","9M-H1-Q3"],reason:"ytd_reconciliation",
    xml_verified:false,unrounded_precision_known:false,adjustment:null,approved:false};
}

export function select(series,ref){
  const options=series.filter(x=>visible(x) && x.start===ref.start && x.end===ref.end);
  const eligible=options.filter(x=>x.tag==="NetIncomeLoss");
  const {selected,reason}=match(eligible,ref,"NetIncomeLoss");
  return {options,eligible,selected,reason:reason?reason+"_parent_earnings":null};
}

function windowOf(b,w,q,series,evidence){
  const reasons=[],observations=[],validation_ids=[],excluded_ids=[],lookup={};
  function keep(x){
    evidence[x.id]=x;
    (x.tag==="NetIncomeLoss"?validation_ids:excluded_ids).push(x.id);
  }
  for(const obs of w.observations){
    const ref=b.evidence[obs.revenue];
    ok(visible(ref) && ref.cik===b.cik && ref.value===ref.val && ref.accn===ref.accession,"revenue");
    validation_ids.push(obs.revenue);
    evidence[obs.revenue]=ref;
    const {options,selected,reason}=select(series,ref);
    options.forEach(keep);
    if(reason)reasons.push(reason);
    observations.push({label:obs.label,revenue_id:obs.revenue,selected:selected?.id??null,
      candidates:options.map(x=>x.id),reason});
    lookup[obs.label]=selected;
  }
  const {fy,fy_9m,current_ytd,prior_ytd}=lookup;
  const parts=w.parts.map(x=>{
    const j=q.periods.indexOf(x.end);
    ok(j>=0,"projection period");
    const refs=x.derived?[fy,fy_9m]:[lookup["quarter_"+j]];
    const amount=refs.every(Boolean)?refs[0].val-(x.derived?refs[1].val:0):null;
    if(amount!==null){
      if(!Number.isSafeInteger(amount))reasons.push("unsafe_quarter");
      ok(refs[0].end===x.end && (x.derived?refs[0].start===refs[1].start &&
        day(refs[1].end)+1===day(x.start):refs[0].start===x.start),"period");
      const cell=q.statements.income_statement.net_income?.[j];
      if(cell && (cell[0]!==amount || cell[1]!=="USD" || cell[2]!==x.start ||
        !cell[4].every(id=>q.sources[id][4]==="NetIncomeLoss")))reasons.push("projection_disagreement");
      if(x.derived){
        const direct=series.filter(r=>visible(r)&&r.start===x.start&&r.end===x.end);
        direct.forEach(keep);
        if(direct.some(r=>r.tag==="NetIncomeLoss" && r.val!==amount))reasons.push("q4_conflict");
      }
    }
    return {start:x.start,end:x.end,derived:x.derived,offset:x.offset,amount,revenue:x.revenue,
      income_ids:refs.filter(Boolean).map(t=>t.id),revenue_ids:x.revenue_ids};
  });
  ok(parts.length===4 && parts[0].end===w.end && parts[3].start===w.start &&
    parts.every((x,j)=>!j||day(x.end)+1===day(parts[j-1].start)) &&
    parts.reduce((s,x)=>s+x.revenue,0)===w.revenue && w.days>=364 && w.days<=366,"continuity");
  let amount=null;
  if(parts.every(x=>x.amount!==null) && current_ytd && prior_ytd){
    const split=parts.findIndex(x=>x.derived),sum=a=>a.reduce((s,x)=>s+x.amount,0);
    const early=sum(parts.slice(split+1)),late=sum(parts.slice(0,split)),base=fy.val-prior_ytd.val;
    amount=base+current_ytd.val;
    if(![amount,base,early,late,sum(parts),fy_9m.val-prior_ytd.val].every(Number.isSafeInteger))
      reasons.push("unsafe_sum");
    if(early!==fy_9m.val-prior_ytd.val || late!==current_ytd.val || sum(parts)!==amount)
      reasons.push("ytd_reconciliation");
  }
  const reason=reasons[0]??null;
  ok(reason || Number.isSafeInteger(amount),"missing status");
  for(const x of parts){x.reason=reason;if(reason)x.amount=null;}
  return {start:w.start,end:w.end,amount:reason?null:amount,revenue:w.revenue,reason,reasons:unique(reasons),
    parts,observations,validation_ids:unique(validation_ids),excluded_ids:unique(excluded_ids),
    income_ids:[fy,current_ytd,prior_ytd].filter(Boolean).map(x=>x.id),revenue_ids:w.revenue_ids,
    separate_gross_hold:w.reason,separate_operating_hold:w.separate_operating_hold};
}

function issuer(io,b,body){
  const {cik,packed,decoded,projection,source_sha256,source_url}=b;
  const gz=io.read(root+"companyfacts/"+cik+".json.gz"),view=io.read(root+"read_projection/"+cik+"-"+projection+".json");
  ok(io.sha(gz)===packed && io.sha(view)===projection,"input digest");
  const raw=io.unpack(gz),c=JSON.parse(raw),d=JSON.parse(view);
  ok(io.sha(raw)===decoded && c.cik===cik && d.issuer.cik===cik && d.as_of===vintage &&
    c.source_url===source_url && c.source_sha256===source_sha256,"issuer");
  const series=(c.fields.net_income??[]).map((r,i)=>({...r,id:"net_income/"+(i+1),cik,source_url,
    cache_metric:"net_income",cache_ordinal:i+1,accession:r.accn,value:r.val,start_date:r.start,end_date:r.end}));
  const evidence={},q=d.views.quarterly.statement_history;
  const windows=b.windows.map(w=>windowOf(b,w,q,series,evidence)),strip=windows.flatMap(w=>w.parts);
  ok(day(windows[1].end)+1===day(windows[0].start) && strip[0].offset===strip[4].offset,"TTM basis");
  const metrics=[];
  function emit(period_type,axis,j,lag){
    const a=axis[j],z=axis[j+lag],periods=lag?[a,z]:[a],slots=lag?[j,j+lag]:[j];
    const indices=unique(slots.map(s=>period_type==="ttm"?s:Math.floor(s/4)));
    const validation_ids=unique(indices.flatMap(i=>windows[i].validation_ids));
    const calculation=!lag?"actual":lag===1&&period_type==="quarterly"?"qoq":"yoy";
    const basis=lag && period_type==="quarterly"?comparable(a,z,lag):a.reason||z.reason;
    for(const metric of ["net_income","net_margin"]){
      const margin=metric==="net_margin",unit=margin?(lag?"percentage_points":"ratio"):(lag?"ratio":"USD");
      const input_ids=unique(periods.flatMap(x=>margin?[...x.income_ids,...x.revenue_ids]:x.income_ids));
      const last=input_ids.map(id=>evidence[id].filed).sort().at(-1);
      let reason=basis,v=null;
      if(!reason && margin && periods.some(x=>x.revenue<=0))reason="nonpositive_revenue";
      if(!reason && margin)v=lag?100*(a.amount/a.revenue-z.amount/z.revenue):a.amount/a.revenue;
      if(!reason && !margin){
        if(lag){const g=growth(a.amount,z.amount);reason=g.reason;v=g.amount;}
        else v=a.amount;
      }
      ok(reason || Number.isFinite(v) && last<=vintage,"value");
      metrics.push({key:[cik,period_type,a.end,metric,calculation,vintage,version],cik,period_type,
        metric,calculation,formula_version:version,as_of:vintage,start_date:a.start,end_date:a.end,
        period_end:a.end,slots,windows:indices,unit,currency:"USD",input_ids,validation_ids,
        last_input_filed_on:reason?null:last,negative_income:a.amount===null?null:a.amount<0,
        sign_change:lag && a.amount!==null && z.amount!==null?Math.sign(a.amount)*Math.sign(z.amount)<0:null,
        reason,status:reason?"held":"source_review",review_value:reason?null:unit==="USD"?v:Number(v.toFixed(12)),
        value:null,exportable:false});
    }
  }
  for(const lag of [0,1,4])for(let j=0;j+lag<8;j++)emit("quarterly",strip,j,lag);
  for(const j of [0,1])emit("ttm",windows,j,0);
  emit("ttm",windows,0,1);
  return {cik,packed,decoded,projection,source_sha256,source_url,retrieved_at:c.retrieved_at,
    evidence,windows,metrics,gross_exception:cik==="0001786431"?reyn(b,c,body):null};
}

export function prepare(io,bytes,body){
  ok(io.sha(bytes)===parent && io.sha(body)===receipt,"pins");
  const p=JSON.parse(bytes);
  ok(!p.approved && p.admitted===0 && p.issuers.length===66,"scope");
  const issuers=p.issuers.map(b=>issuer(io,b,body.toString()));
  return {revision,parent,catalog,issuers,approved:false,admitted:0};
}

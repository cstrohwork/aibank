// Scope132. Incremental quarterly review only. Scope130 owns most recent
// FCF margin and changes. Scope131 owns the Q4 revenue YoY comparison.
import {replay as revenue} from "./us_revenue_scope131.mjs";
import {calculate} from "./us_cash_scope130.mjs";
const source="71ba223e828df2a3d28e26062c561056cfed5ee6",version="cs227.us.quarter.132.1";
const root="CapitalSignal/data/fundamentals/";
const ok=(v,s)=>{if(!v)throw Error(s);};
const line=x=>JSON.stringify(x)+"\n";
const day=s=>Date.parse(s)/86400000;
const catalog={
  basis:"Native USD. Cash from operations less positive-spend capex. Q4 revenue is FY less prior nine months with the Scope131 conflict veto.",
  margin:"FCF divided by positive revenue. Preserve signed FCF. Absolute changes are percentage points.",
  growth:"Revenue divided by prior positive revenue minus one. No annualization. Consecutive quarters only.",
  duration:"84 to 98 days per quarter. At most three days difference between endpoints. YoY requires four steps and 362 to 371 days between ends.",
  availability:"Dec23 2026 snapshot. Last selected filing day is separate from other observations used to check competing values. No time-of-day availability or trade signal.",
  input_ids:"Quarter indices newest first. Revenue ordinals one-based in cache. Cash keys are projection indices with underlying one-based field ordinals."};

export function compare(quarters,index,step,metric){
  ok([0,1,4].includes(step) && ["revenue","fcf_margin"].includes(metric) &&
    Number.isInteger(index) && index>=0 && index+step<quarters.length,"comparison");
  const current=quarters[index],prior=quarters[index+step];
  const endpoints=step?[current,prior]:[current];
  function hold(reason){return {reason,review_value:null,sign:null};}
  for(let n=index;n<=index+step;n++){
    const a=quarters[n],length=day(a.end)-day(a.start)+1;
    if(!(length>=84 && length<=98) || (n>index && day(a.end)+1!==day(quarters[n-1].start)))
      return hold("noncontiguous_quarters");
  }
  const distance=day(current.end)-day(prior.end);
  if(Math.abs(distance-(day(current.start)-day(prior.start)))>3 ||
    (step===4 && (distance<362 || distance>371)))return hold("duration_mismatch");
  for(const q of endpoints){
    if(q.reason)return hold(q.reason);
    if(!Number.isSafeInteger(q.revenue))return hold("missing_revenue");
    if(q.revenue<=0)return hold(q.revenue===0?"zero_revenue":"negative_revenue");
    if(metric==="fcf_margin" && !Number.isSafeInteger(q.fcf))return hold("missing_cash");
  }
  const margin=metric==="fcf_margin";
  const f=q=>margin?q.fcf/q.revenue:q.revenue;
  const value=!step?f(current):margin?100*(f(current)-f(prior)):f(current)/f(prior)-1;
  const sign=!margin?"positive":current.fcf===0 || prior.fcf===0?"zero":
    Math.sign(current.fcf)!==Math.sign(prior.fcf)?"sign_change":current.fcf<0?"negative":"positive";
  return {reason:null,review_value:Number(value.toFixed(12)),sign};
}

function build(io,parent,i){
  const d=JSON.parse(io.text(io.read(root+"read_projection/"+i.file)));
  const cache=JSON.parse(io.unpack(io.read(root+"companyfacts/"+i.cik+".json.gz")));
  const cash=calculate(d,cache);
  ok(io.sha(line(cash))===i.cash_sha256,"cash dependency");
  const history=d.views.quarterly.statement_history,cf=history.statements.cash_flow;
  const evidence={},quarters=[],metrics=[];
  for(let j=0;j<8;j++){
    const w=i.windows[j>>2],fourth=j%4===3;
    const start=cf.operating_cash_flow[j][2],end=history.periods[j];
    const audit=fourth?w.audit.filter(r=>["fy","prior_ytd","q4_crosscheck"].includes(r.name)):
      w.audit.filter(r=>r.name==="quarter_"+j);
    ok(audit.length===(fourth?3:1),"revenue evidence");
    const rev=audit.map(x=>i.revenue.find(r=>r.ordinal===x.selected));
    const reason=fourth?w.reason:audit[0].reason;
    const amount=reason?null:fourth?w.q4:rev[0].val;
    const selected=rev.filter(Boolean);
    if(!reason){
      ok(rev[0].end===end && (fourth?rev[0].start===rev[1].start &&
        day(rev[1].end)+1===day(start) && amount===rev[0].val-rev[1].val:
        rev[0].start===start && history.statements.income_statement.revenue[j][0]===amount),"revenue period");
    }
    function leg(name){
      const [v,unit,s,method,ids]=cf[name][j];
      const keys=ids.map(n=>"q/"+n);
      const refs=keys.map(k=>evidence[k]=cash.evidence[k]);
      ok(unit==="USD" && s===start && Number.isSafeInteger(v) &&
        refs.every(x=>x && x.unit===unit && x.cache_metric===name && !x.conflict && x.filed<=parent.vintage) &&
        refs[0].end_date===end &&
        (refs.length===1?method==="reported_discrete" && refs[0].start_date===s && refs[0].value===v:
          refs.length===2 && method==="cumulative_difference" && refs[0].start_date===refs[1].start_date &&
          day(refs[1].end_date)+1===day(s) && refs[0].value-refs[1].value===v),"cash period");
      return {keys,refs,v};
    }
    const a=leg("operating_cash_flow"),b=leg("capital_expenditure");
    ok(a.refs.length===b.refs.length && a.refs.every((r,n)=>["accession","filed","form","start_date","end_date"]
      .every(k=>r[k]===b.refs[n][k])) && b.v>=0,"cash basis");
    if(!reason)ok(selected.every((r,n)=>r.accn===a.refs[n].accession && r.filed===a.refs[n].filed &&
      r.form===a.refs[n].form && r.unit==="USD" && r.tag===parent.catalog.tag),"cross filing");
    quarters.push({start,end,reason,revenue:amount,fcf:a.v-b.v,audit,
      revenue_ids:selected.map(r=>r.ordinal),cash_ids:[...a.keys,...b.keys],
      revenue_date:reason?null:selected.map(r=>r.filed).sort().at(-1),
      cash_date:a.refs.map(r=>r.filed).sort().at(-1)});
  }
  for(let j=0;j<8;j++)for(const step of [0,1,4]){
    if(j+step>=8)continue;
    for(const metric of ["revenue","fcf_margin"]){
      if(metric==="revenue"?(!step || (step===4 && j===3)):j===0)continue;
      const q=quarters[j],calc=step===4?"yoy":step?"qoq":"actual";
      const result=compare(quarters,j,step,metric);
      const ids=step?[j,j+step]:[j];
      const dates=ids.flatMap(k=>metric==="revenue"?[quarters[k].revenue_date]:
        [quarters[k].cash_date,quarters[k].revenue_date]);
      metrics.push({key:[i.cik,"quarterly",q.end,metric,calc,parent.vintage,version],
        cik:i.cik,period_type:"quarterly",start_date:q.start,period_end:q.end,end_date:q.end,
        metric,calculation:calc,as_of:parent.vintage,formula_version:version,currency:"USD",
        unit:step && metric==="fcf_margin"?"percentage_points":"ratio",input_ids:ids,
        last_input_filed_on:result.reason?null:dates.sort().at(-1),...result,
        status:result.reason?"held":"source_review",value:null,exportable:false});
    }
  }
  const existing=new Set([...cash.metrics,...i.metrics].map(x=>line(x.key.slice(0,6))));
  ok(metrics.length===26 && metrics.every(x=>!existing.has(line(x.key.slice(0,6)))),"overlap");
  return {cik:i.cik,file:i.file,blob:i.blob,packed:i.packed,decoded:i.decoded,source_url:i.source_url,
    cash_sha256:i.cash_sha256,revenue_sha256:io.sha(line(i)),revenue:i.revenue,evidence,quarters,metrics};
}
export function prepare(io,group="all"){
  const files=new Map();
  const memo={...io,read:path=>{
    if(!files.has(path))files.set(path,io.read(path));
    return files.get(path);
  }};
  const data=revenue(memo,group),parent=JSON.parse(data);
  return {version,source,group,catalog,directory:parent.directory,as_of:parent.vintage,
    scope131:io.sha(data),issuers:parent.issuers.map(i=>build(memo,parent,i)),
    approved:false,exportable:false,admitted:0};
}

const pins={
  "1": "2d4e6161cb47a84d260f6ca0dc91a817792789bc4539bc9ca14a489261aad731",
  "2": "0696ca09ca401d11e1dab4eeba2cbdfbbfd7ce0d7effe3511a18513ed498c50c",
  "3": "132f5f48dfc42ee1e008bc9ba74db9fef9dc96ea41e5340ac7b386f6628a0d9b",
  "4": "f6657ce04f861bf68347bb111d00047a5e94728920ba919a039275713f47a1d4",
  "all": "9e108e26eee591229b4651ee737a2d56596503da2d266bd4fd4a0921842d11c5"
};
export function replay(io,group="all"){
  const data=line(prepare(io,group));
  ok(io.sha(data)===pins[group],"quarter digest");
  return data;
}

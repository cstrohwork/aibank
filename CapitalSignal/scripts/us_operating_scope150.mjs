// Offline extension to #787. Rendered-document witnesses never confer
// approval on another field or turn a later comparative into an earlier fact.
import {growth} from "./us_revenue_scope149.mjs";
import {visible} from "./us_cash_vintage_scope122.mjs";
const revision="a04130c9c257e53f7e7fbf83d47bdc06dd0153a7";
const parent="0b7d1de67a90ab9cdec86768c48f4efd62eabe8d00cfb1cea87c8ec0bded24cd";
const receipt="1e98a4173cbd8475ed8432def04088a2b6890dd8ee23178e65bf507f4e0be1ae";
const root="CapitalSignal/data/fundamentals/",vintage="2026-12-23",version="cs227.us.operating.150.1";
const ok=(v,m)=>{if(!v)throw Error(m);};
const day=d=>Date.parse(d)/86400000;
const catalog={version,vintage,currency:"USD",period_type:"ttm",
  operating_income:"US GAAP OperatingIncomeLoss. FY plus current YTD less prior YTD. Require exact tie to three discrete quarters and FY less nine months.",
  operating_margin:"Operating income / matched positive TTM revenue. Use unrounded ratios to compute changes in percentage points.",
  yoy:"Adjacent comparable windows only. Income change is current / positive prior minus one. Hold sign reversals and nonpositive bases.",
  evidence:"Filing-day cutoff. Retain competing observations. No intraday or knowledge-time assertion."};

// Keyed by projection index. USD thousands from the five document summaries
// in the pinned #84 comment. OCF and positive-outflow capex are cumulative.
const documents=[
  ["0001600033-26-000007","20251231","376–404",{81:110053,198:-2260,83:20564,200:7461}],
  ["0001600033-26-000020","20260331","2372–2376;3612–3633",
    {80:212511,197:133840,82:22449,199:18520,36:449292,121:332645,37:489505,156:355320}],
  ["0001600033-26-000050","20260930","235–237;404–408",
    {0:520816,62:343936,23:126310,144:50648,25:3981,146:13944}],
  ["0001600033-26-000040","20260630","234–236;388–392",
    {35:479373,92:353739,24:111665,145:27233,26:1431,147:7095}],
  ["0001600033-25-000058","20250930","234–236;400–404",
    {115:50648,232:12449,116:13944,233:2409}]
];
const url=(a,date)=>"https://www.sec.gov/Archives/edgar/data/1600033/"+a.replaceAll("-","")+"/elf-"+date+".htm";

function witness(b,cache,q,body){
  const lookup=new Map(),cells=[];
  for(const [a,date,lines,values] of documents){
    const link=url(a,date);
    ok(body.includes(link),"document");
    for(const [k,amount] of Object.entries(values)){
      ok(!lookup.has(+k),"duplicate witness");
      lookup.set(+k,{link,lines,amount,accession:a});
    }
  }
  const used=new Set();
  for(const metric of ["revenue","operating_cash_flow","capital_expenditure"]){
    const axis=q.statements[metric==="revenue"?"income_statement":"cash_flow"][metric];
    for(const [j,cell] of axis.entries()){
      const refs=cell[4].map(index=>{
        const doc=lookup.get(index),[a,filed,form,tax,tag,s,e,v,u,override]=q.sources[index];
        ok(doc && doc.accession===a && doc.amount*1000===v && override===null && u==="USD" && filed<=vintage,"rendered input");
        const found=cache.fields[metric].flatMap((r,i)=>
          r.accn===a && r.filed===filed && r.form===form && r.taxonomy===tax && r.tag===tag &&
          r.start===s && r.end===e && r.val===v && r.unit===u?[i+1]:[]);
        ok(found.length===1,"source ordinal");
        used.add(index);
        return {...doc,index,ordinal:found[0],filed,form,tax,tag,start:s,end:e,usd:v};
      });
      ok(refs.length===(cell[3]==="cumulative_difference"?2:1) &&
        refs[0].end===q.periods[j] && (refs.length===1?refs[0].start===cell[2]:
          refs[0].start===refs[1].start && day(refs[1].end)+1===day(cell[2])) &&
        refs[0].usd-(refs[1]?.usd??0)===cell[0] && cell[1]==="USD","cell");
      cells.push({metric,j,period_end:q.periods[j],amount:cell[0],refs});
    }
  }
  const links=b.links.map(l=>{
    const r=cache.fields.revenue[l.matched_ordinal-1],old=cells.find(x=>x.metric==="revenue" && x.j===l.quarter).refs[0];
    ok(old.ordinal===l.projection_ordinal && old.form==="10-K" && r.form==="10-Q" &&
      r.accn===documents[0][0] && r.filed===l.filed && r.filed<old.filed && r.accn===l.accession &&
      r.start===old.start && r.end===old.end && r.tag===old.tag && r.unit==="USD" && r.val===old.usd,"earlier Q3");
    return {...l,link:url(r.accn,documents[0][1]),lines:"233–236",usd:r.val};
  });
  ok(used.size===28 && cells.length===24 && links.length===2,"coverage");
  for(const [j,w] of b.windows.entries()){
    const sum=k=>cells.filter(c=>c.metric===k && Math.floor(c.j/4)===j).reduce((s,c)=>s+c.amount,0);
    ok(sum("revenue")===w.revenue && sum("operating_cash_flow")-sum("capital_expenditure")===w.fcf,"source tie");
  }
  return {source:"https://github.com/cstrohwork/aibank/issues/84#issuecomment-8306134501",
    receipt,links,cells,operating_income_rendered:false,xml_verified:false,approved:false};
}

export function bind(series,ref){
  const options=series.filter(x=>visible(x) && x.start===ref.start && x.end===ref.end);
  const chosen=options.filter(r=>r.accn===ref.accn && r.form===ref.form &&
    r.filed===ref.filed && r.tag==="OperatingIncomeLoss");
  const reason=!chosen.length?"missing_operating_tuple":chosen.length!==1?"duplicate_operating_tuple":
    !Number.isSafeInteger(chosen[0].val)?"unsafe_amount":
    options.some(x=>x.val!==chosen[0].val)?"competing_operating_values":null;
  return {options,selected:reason?null:chosen[0],reason};
}

function period(b,w,q,series,evidence){
  const reasons=[],observations=[],values={},quarters=[];
  for(const a of w.audit){
    if(a.label==="q4_crosscheck")continue;
    const ref=b.evidence["revenue/"+a.selected];
    ok(ref && ref.cik===b.cik && ref.unit==="USD" && visible(ref),"revenue");
    const {options,selected,reason}=bind(series,ref);
    for(const r of options)evidence["oi/"+r.ordinal]=r;
    observations.push({label:a.label,revenue_id:"revenue/"+a.selected,
      candidates:options.map(r=>"oi/"+r.ordinal),selected:selected?"oi/"+selected.ordinal:null,reason});
    if(reason){reasons.push(reason);continue;}
    values[a.label]=selected.val;
    if(a.label.startsWith("quarter_")){
      const j=Number(a.label.slice(8)),cell=q.statements.income_statement.operating_income?.[j];
      if(cell && (cell[0]!==selected.val || cell[1]!=="USD" || cell[2]!==selected.start ||
        q.periods[j]!==selected.end))reasons.push("projection_disagreement");
      quarters.push({start:selected.start,end:selected.end,amount:selected.val});
    }
  }
  const direct=series.filter(x=>visible(x) && x.start===w.q4_start && x.end===w.q4_end);
  for(const x of direct)evidence["oi/"+x.ordinal]=x;
  const crosscheck=direct.map(x=>"oi/"+x.ordinal);
  let income=null,q4=null;
  if(!reasons.length){
    const {fy,current_ytd,prior_ytd,fy_9m}=values;
    q4=fy-fy_9m;
    income=fy-prior_ytd+current_ytd;
    const directCell=q.statements.income_statement.operating_income?.[q.periods.indexOf(w.q4_end)];
    if(direct.some(x=>x.val!==q4) || directCell &&
       (directCell[0]!==q4 || directCell[1]!=="USD" || directCell[2]!==w.q4_start))reasons.push("q4_conflict");
    quarters.push({start:w.q4_start,end:w.q4_end,amount:q4});
    quarters.sort((a,b)=>day(a.start)-day(b.start));
    if(quarters.length!==4 || quarters[0].start!==w.start_date || quarters[3].end!==w.period_end ||
       quarters.some((x,i)=>i && day(x.start)!==day(quarters[i-1].end)+1))reasons.push("quarter_alignment");
    const before=quarters.filter(x=>x.end<w.q4_start).reduce((s,x)=>s+x.amount,0);
    const after=quarters.filter(x=>x.start>w.q4_end).reduce((s,x)=>s+x.amount,0);
    if(![q4,income,fy-prior_ytd,before,after,fy_9m-prior_ytd,before+after+q4].every(Number.isSafeInteger))
      reasons.push("unsafe_amount");
    if(before!==fy_9m-prior_ytd || after!==current_ytd || before+after+q4!==income)reasons.push("ytd_reconciliation");
  }
  const reason=reasons[0]??null;
  return {start:w.start_date,end:w.period_end,observations,crosscheck,reasons,reason,
    input_ids:[...new Set([...w.input_ids,...observations.flatMap(o=>o.candidates),...crosscheck])],
    revenue:w.revenue,income:reason?null:income,margin:reason?null:income/w.revenue,
    q4:reason?null:q4,quarters:reason?null:quarters};
}

function issuer(io,b,body){
  const {cik,packed,decoded,projection,source_url,source_sha256}=b;
  const gz=io.read(root+"companyfacts/"+cik+".json.gz"),raw=io.read(root+"read_projection/"+cik+"-"+projection+".json");
  ok(io.sha(gz)===packed && io.sha(raw)===projection,"input digest");
  const plain=io.unpack(gz),cache=JSON.parse(plain),d=JSON.parse(io.text(raw));
  ok(io.sha(plain)===decoded && cache.cik===cik && d.issuer.cik===cik && d.as_of===vintage &&
    cache.source_sha256===source_sha256 && cache.source_url===source_url &&
    b.metrics.every(r=>!r.reason && !r.exportable && r.value===null),"parent basis");
  const q=d.views.quarterly.statement_history,evidence={...b.evidence};
  const series=(cache.fields.operating_income??[]).map((x,i)=>({...x,cik,cache_metric:"operating_income",
    ordinal:i+1,cache_ordinal:i+1,accession:x.accn,value:x.val,start_date:x.start,end_date:x.end,source_url}));
  const windows=b.windows.map(w=>period(b,w,q,series,evidence));
  const [a,z]=windows,metrics=[];
  ok(day(z.end)+1===day(a.start) && b.windows[0].offset===b.windows[1].offset &&
    windows.every(w=>w.revenue>0 && day(w.end)-day(w.start)+1>=364 && day(w.end)-day(w.start)+1<=366),"fiscal basis");
  function emit(metric,indices,reason,v){
    const first=windows[indices[0]],yoy=indices.length===2,calculation=yoy?"yoy":"actual";
    const input_ids=[...new Set(indices.flatMap(i=>windows[i].input_ids))];
    const last=input_ids.map(id=>evidence[id].filed).sort().at(-1);
    ok(last<=vintage && (reason || Number.isFinite(v)),"availability");
    const unit=metric==="operating_income"?(yoy?"ratio":"USD"):(yoy?"percentage_points":"ratio");
    metrics.push({key:[cik,"ttm",first.end,metric,calculation,vintage,version],metric,cik,period_type:"ttm",
      calculation,formula_version:version,as_of:vintage,start_date:first.start,end_date:first.end,period_end:first.end,
      unit,currency:"USD",input_ids,windows:indices,last_input_filed_on:reason?null:last,
      reason,status:reason?"held":"source_review",review_value:reason?null:unit==="USD"?v:Number(v.toFixed(12)),
      sign_change:yoy&&!a.reason&&!z.reason?Math.sign(a.income)*Math.sign(z.income)<0:null,
      value:null,exportable:false});
  }
  for(const [i,w] of windows.entries()){
    emit("operating_income",[i],w.reason,w.income);
    emit("operating_margin",[i],w.reason,w.margin);
  }
  const g=growth(a.income,z.income);
  emit("operating_income",[0,1],a.reason||z.reason||g.reason,g.amount);
  emit("operating_margin",[0,1],a.reason||z.reason,100*(a.margin-z.margin));
  return {cik,packed,decoded,projection,source_url,source_sha256,retrieved_at:cache.retrieved_at,
    evidence,windows,metrics,rendered:cik==="0001600033"?witness(b,cache,q,body):null};
}
export function prepare(io,bytes,body){
  ok(io.sha(bytes)===parent && io.sha(body)===receipt,"review pins");
  const issuers=io.text(bytes).trimEnd().split("\n").map(s=>issuer(io,JSON.parse(s),io.text(body)));
  ok(issuers.length===66 && new Set(issuers.map(x=>x.cik)).size===66 && issuers.filter(x=>x.rendered).length===1,"scope");
  return {revision,parent,catalog,issuers,approved:false,admitted:0};
}

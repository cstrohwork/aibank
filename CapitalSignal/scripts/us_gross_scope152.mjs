// Standalone #227 review material. No serving or promotion flags.
import {createHash} from "node:crypto";
import {growth} from "./us_revenue_scope149.mjs";
import {comparable} from "./us_fiscal_scope151.mjs";
import {visible} from "./us_cash_vintage_scope122.mjs";

const parent="f190c083eca9850f910f451c72e338b8e2b983bda84d99a340b8542bd244e0c8";
const previous="231941831ce224e607bc0b91dc59d4bd23f008b3",revision="95f24ad5f89ef52ef1ce5264418d0c87d82c93a1";
const trees=["d3045f58fb8f51751f544a5e166103bcbab8e00c","e80aa481653ca85d97cf708e58bf8bb09dbf445a",
  "901e669be19f11fae4cf697639ca95f5a80cb7d5"];
const version="cs227.us.gross.152.1",vintage="2026-12-23",root="CapitalSignal/data/fundamentals/";
const catalog={version,vintage,currency:"USD",
  actual:"US GAAP GrossProfit only, matched to revenue by accession, period, filing and form. Check CostOfRevenue where reported. No residual gross profit substitution.",
  quarterly:"Three discrete observations and Q4 as FY minus nine months. Require exact before/after FY YTD ties. Scope151 fiscal comparison rules.",
  ttm:"FY plus current YTD less prior YTD. Require four adjacent quarters, exact revenue and gross profit ties. Compare consecutive 364–366 day strips.",
  growth:"Current / positive prior less one. Hold zero, negative bases and sign changes.",
  margin:"Gross profit / positive revenue. Change in percentage points using unrounded ratios.",
  vintage_basis:"Filing day only. Suppress whole window for competing observations. Operating income exceptions remain separate."};
const ok=(v,m)=>{if(!v)throw Error(m);};
const unique=a=>[...new Set(a)];
const day=d=>Date.parse(d)/86400000;
const git=(kind,b)=>createHash("sha1").update(kind+" "+b.length+"\0").update(b).digest("hex");

// Accept plain git ls-tree output for the three flat directories. Recompute
// each complete tree so an API compare cap cannot silently undercount drift.
export function parseTree(raw,pin){
  const entries=new Map(),pieces=[];
  for(const line of raw.trimEnd().split("\n")){
    const m=/^100644 blob ([0-9a-f]{40})\t([a-z0-9_.-]+)$/.exec(line);
    ok(m && !entries.has(m[2]),"tree entry");
    entries.set(m[2],m[1]);
    pieces.push(Buffer.from("100644 "+m[2]+"\0"),Buffer.from(m[1],"hex"));
  }
  ok(git("tree",Buffer.concat(pieces))===pin,"tree digest");
  return entries;
}

export function match(series,ref,tag){
  const candidates=series.filter(x=>visible(x) && x.start===ref.start && x.end===ref.end);
  const exact=candidates.filter(x=>x.tag===tag && x.accn===ref.accn && x.form===ref.form && x.filed===ref.filed);
  const reason=!exact.length?"missing":exact.length!==1?"duplicate":
    !Number.isSafeInteger(exact[0].val)?"unsafe":
    candidates.some(x=>x.tag!==tag || x.val!==exact[0].val)?"competing":null;
  return {candidates,selected:reason?null:exact[0],reason};
}

function windowOf(b,i,q,series,evidence){
  const w=b.windows[i],reasons=[],lookup={},observations=[],validation_ids=[];
  for(const o of w.observations){
    const ref=b.evidence[o.revenue_id];
    ok(visible(ref) && Number.isSafeInteger(ref.val),"revenue");
    evidence[o.revenue_id]=ref;
    const g=match(series.gross_profit,ref,"GrossProfit"),c=match(series.cost_of_revenue,ref,"CostOfRevenue");
    const candidates=[...g.candidates,...c.candidates];
    for(const x of candidates)evidence[x.id]=x;
    const ids=candidates.map(x=>x.id);
    validation_ids.push(o.revenue_id,...ids);
    const entry={label:o.label,revenue:o.revenue_id,gross:g.selected?.id??null,cost:c.selected?.id??null,
      candidates:ids,reasons:[]};
    if(g.reason)entry.reasons.push(g.reason+"_gross");
    if(c.candidates.length && c.reason)entry.reasons.push(c.reason+"_cost");
    if(c.selected && g.selected && (c.selected.val<0 ||
       !Number.isSafeInteger(g.selected.val+c.selected.val) || ref.val!==g.selected.val+c.selected.val))
      entry.reasons.push("cost_reconciliation");
    reasons.push(...entry.reasons);
    observations.push(entry);
    lookup[o.label]=entry;
  }
  const val=x=>evidence[x.gross].val;
  const parts=b.strip.slice(i*4,i*4+4).map(x=>{
    const refs=x.derived?[lookup.fy,lookup.fy_9m]:[lookup["quarter_"+x.j]];
    ok(refs.every((r,k)=>r.revenue===x.revenue_ids[k]),"period ids");
    const amount=refs.every(r=>r.gross)?val(refs[0])-(x.derived?val(refs[1]):0):null;
    if(amount!==null){
      const cell=q.statements.income_statement.gross_profit?.[x.j];
      if(cell && (cell[0]!==amount || cell[1]!=="USD" || cell[2]!==x.start))reasons.push("projection_conflict");
      if(!Number.isSafeInteger(amount))reasons.push("unsafe_quarter");
      if(x.derived){
        const direct=series.gross_profit.filter(t=>visible(t)&&t.start===x.start&&t.end===x.end);
        for(const t of direct){
          evidence[t.id]=t;
          validation_ids.push(t.id);
          if(t.tag!=="GrossProfit"||t.val!==amount)reasons.push("direct_q4_conflict");
        }
      }
    }
    return {start:x.start,end:x.end,offset:x.offset,derived:x.derived,amount,revenue:x.revenue,
      gross_ids:refs.map(r=>r.gross).filter(Boolean),revenue_ids:x.revenue_ids};
  });
  const days=day(w.end)-day(w.start)+1;
  ok(days>=364 && days<=366 && parts[0].end===w.end && parts[3].start===w.start &&
    parts.every((x,j)=>q.periods[i*4+j]===x.end && (!j||day(x.end)+1===day(parts[j-1].start))) &&
    parts.reduce((s,x)=>s+x.revenue,0)===w.revenue,"strip");
  const {fy,fy_9m,current_ytd,prior_ytd}=lookup;
  let amount=null;
  if(observations.every(r=>r.gross)){
    const split=parts.findIndex(x=>x.derived);
    const sum=a=>a.reduce((s,x)=>s+x.amount,0);
    const late=sum(parts.slice(0,split)),early=sum(parts.slice(split+1));
    const base=val(fy)-val(prior_ytd);
    amount=base+val(current_ytd);
    if(![early,late,base,amount,sum(parts),val(fy_9m)-val(prior_ytd)].every(Number.isSafeInteger))
      reasons.push("unsafe_sum");
    if(late!==val(current_ytd)||early!==val(fy_9m)-val(prior_ytd)||sum(parts)!==amount)
      reasons.push("ytd_reconciliation");
  }
  const reason=reasons[0]??null;
  for(const x of parts){x.reason=reason;if(reason)x.amount=null;}
  return {start:w.start,end:w.end,days,observations,parts,reason,reasons:unique(reasons),
    amount:reason?null:amount,revenue:w.revenue,validation_ids:unique(validation_ids),
    gross_ids:[fy,current_ytd,prior_ytd].map(r=>r.gross).filter(Boolean),
    revenue_ids:[fy,current_ytd,prior_ytd].map(r=>r.revenue),separate_operating_hold:w.reason};
}

function issuer(io,b,old,now,projections){
  const {cik,packed,decoded,projection,source_url,source_sha256}=b;
  const file=cik+".json.gz",view=cik+"-"+projection+".json";
  const gz=io.read(root+"companyfacts/"+file),raw=io.read(root+"read_projection/"+view);
  ok(old.get(file)===now.get(file) && git("blob",gz)===now.get(file) &&
    git("blob",raw)===projections.get(view) && io.sha(gz)===packed && io.sha(raw)===projection,"cache digest");
  const plain=io.unpack(gz),d=JSON.parse(raw),c=JSON.parse(plain);
  ok(io.sha(plain)===decoded && d.issuer.cik===cik && c.cik===cik && d.as_of===vintage &&
    c.source_sha256===source_sha256 && c.source_url===source_url,"identity");
  const evidence={},series={};
  for(const metric of ["gross_profit","cost_of_revenue"]){
    series[metric]=(c.fields[metric]??[]).map((r,k)=>({...r,cik,id:metric+"/"+(k+1),cache_metric:metric,
      cache_ordinal:k+1,source_url,accession:r.accn,start_date:r.start,end_date:r.end,value:r.val}));
  }
  const q=d.views.quarterly.statement_history;
  const windows=[0,1].map(i=>windowOf(b,i,q,series,evidence)),strip=windows.flatMap(w=>w.parts);
  ok(day(windows[1].end)+1===day(windows[0].start) && strip[0].offset===strip[4].offset,"annual offset");
  const metrics=[];
  function emit(period_type,axis,j,lag){
    const a=axis[j],z=axis[j+lag],periods=lag?[a,z]:[a],slots=lag?[j,j+lag]:[j];
    const indices=unique(slots.map(s=>period_type==="ttm"?s:Math.floor(s/4)));
    const validation_ids=unique(indices.flatMap(k=>windows[k].validation_ids));
    const calculation=lag===0?"actual":period_type==="quarterly"&&lag===1?"qoq":"yoy";
    const basis=lag && period_type==="quarterly"?comparable(a,z,lag):a.reason||z.reason;
    for(const metric of ["gross_profit","gross_margin"]){
      const margin=metric==="gross_margin";
      const input_ids=unique(periods.flatMap(x=>margin?[...x.gross_ids,...x.revenue_ids]:x.gross_ids));
      const last=input_ids.map(id=>evidence[id].filed).sort().at(-1);
      const unit=margin?(lag?"percentage_points":"ratio"):(lag?"ratio":"USD");
      let reason=basis,v=null;
      if(!reason && margin && periods.some(x=>x.revenue<=0))reason="nonpositive_revenue";
      if(!reason && margin)v=lag?100*(a.amount/a.revenue-z.amount/z.revenue):a.amount/a.revenue;
      if(!reason && !margin){
        if(lag){const g=growth(a.amount,z.amount);reason=g.reason;v=g.amount;}
        else v=a.amount;
      }
      ok(reason || Number.isFinite(v) && last<=vintage,"numeric");
      metrics.push({key:[cik,period_type,a.end,metric,calculation,vintage,version],
        cik,period_type,metric,calculation,as_of:vintage,formula_version:version,
        start_date:a.start,end_date:a.end,period_end:a.end,slots,windows:indices,unit,currency:"USD",
        input_ids,validation_ids,last_input_filed_on:reason?null:last,
        negative_gross:a.amount===null?null:a.amount<0,
        sign_change:lag && a.amount!==null && z.amount!==null?Math.sign(a.amount)*Math.sign(z.amount)<0:null,
        reason,status:reason?"held":"source_review",review_value:reason?null:unit==="USD"?v:Number(v.toFixed(12)),
        value:null,exportable:false});
    }
  }
  for(const lag of [0,1,4])for(let j=0;j+lag<8;j++)emit("quarterly",strip,j,lag);
  for(const j of [0,1])emit("ttm",windows,j,0);
  emit("ttm",windows,0,1);
  return {cik,packed,decoded,projection,source_url,source_sha256,retrieved_at:c.retrieved_at,
    cache_blob:now.get(file),view_blob:projections.get(view),evidence,windows,metrics};
}

export function prepare(io,bytes,lists){
  ok(io.sha(bytes)===parent && lists.length===3,"parent pins");
  const [old,now,views]=lists.map((raw,i)=>parseTree(raw,trees[i]));
  ok(old.size===now.size && [...old.keys()].every(x=>now.has(x)),"membership");
  const changed=[...now].filter(([p,h])=>old.get(p)!==h).map(([p,h])=>[p,old.get(p),h]);
  const p=JSON.parse(bytes);
  ok(!p.approved && p.admitted===0 && p.issuers.length===66,"parent");
  const issuers=p.issuers.map(b=>issuer(io,b,old,now,views));
  const drift={previous,revision,trees,files:now.size,changed,unchanged:now.size-changed.length,
    pilots:["0001045810","0000320193","0001418135","0000064040"].map(cik=>{
      const path=cik+".json.gz";
      ok(now.has(path) && now.get(path)===old.get(path),"pilot changed");
      return [cik,now.get(path)];
    })};
  return {revision,parent,catalog,drift,issuers,approved:false,admitted:0};
}

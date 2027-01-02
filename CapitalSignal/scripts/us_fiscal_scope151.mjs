// Offline #227 handoff. All amounts remain review-only at the filing-day cutoff.
import {growth} from "./us_revenue_scope149.mjs";
const parent="61bc580796e875f680fb59ad5fce5b82938d605af8f490549a0f867251dab718";
const receipt="1e9b4d751c20c6e642385469822f77b82292a47d69a8d7d1f8da496c051eef3f";
const revision="231941831ce224e607bc0b91dc59d4bd23f008b3";
const root="CapitalSignal/data/fundamentals/",version="cs227.us.fiscal.151.1",vintage="2026-12-23";
const ok=(v,m)=>{if(!v)throw Error(m);};
const day=d=>Date.parse(d)/86400000;
const next=d=>new Date((day(d)+1)*86400000).toISOString().slice(0,10);
const unique=a=>[...new Set(a)];
const catalog={version,vintage,period_type:"quarterly",currency:"USD",
  actual:"OperatingIncomeLoss and revenue from matching discrete quarters. Q4 derived as FY minus nine months for both. Require two four-quarter revenue ties and each usable income tie to Scope150.",
  margin:"Quarterly operating income / positive revenue. Changes in percentage points from unrounded ratios.",
  change:"Adjacent QoQ or four slots YoY. 84–98 days, at most seven days length difference. YoY starts and ends displaced 364–366 days with matching fiscal offset.",
  growth:"Current / positive prior less one. Hold sign changes, negative and zero bases. Inherit window holds before computing changes.",
  evidence:"Filing-day cutoff only. Arithmetic ids separate from period validation and competing observations. No earliest-knowledge claim."};

// #84/8307154209 rendered operating income in USD thousands.
// The two September 2025 YTD witnesses come from different filings.
const docs=[
  ["0001600033-26-000050","20260930",243,[[141,52426],[135,7716],[140,154867],[133,56425]]],
  ["0001600033-26-000040","20260630",242,[[139,102441],[131,48709]]],
  ["0001600033-26-000007","20251231",241,[[137,67540],[127,35085],[136,123965],[125,113711]]],
  ["0001600033-26-000020","20260331",2262,[[138,73632],[129,158027]]],
  ["0001600033-25-000058","20250930",241,[[132,56425],[121,78626]]]
];
function elf(b,body,strip){
  const selected=new Set(b.windows.flatMap(w=>w.observations.map(o=>o.selected)));
  const cells=docs.flatMap(([a,date,line,values],i)=>{
    const url="https://www.sec.gov/Archives/edgar/data/1600033/"+a.replaceAll("-","")+"/elf-"+date+".htm";
    const bullet=body.split("\n")[i];
    ok(bullet.startsWith("- "+url+" line "+line+":"),"citation");
    return values.map(([ord,thousands])=>{
      const id="oi/"+ord,r=b.evidence[id];
      ok(selected.delete(id) && r.accession===a && r.cache_ordinal===ord &&
        r.tag==="OperatingIncomeLoss" && r.value===thousands*1000 &&
        bullet.includes(String(thousands).replace(/\B(?=(\d{3})+(?!\d))/g,",")),"witness");
      return {id,url,line,accession:a,filed:r.filed,start:r.start,end:r.end,thousands};
    });
  });
  ok(!selected.size && strip[2].income===-50333000 && strip[6].income===44316000 &&
    strip[2].derived && strip[6].derived,"March differences");
  return {source:"https://github.com/cstrohwork/aibank/issues/84#issuecomment-8307154209",
    receipt,cells,xml_verified:false,approved:false};
}

export function comparable(a,b,lag){
  if(a.reason||b.reason)return a.reason||b.reason;
  const length=x=>day(x.end)-day(x.start)+1;
  if(![a,b].every(x=>length(x)>=84 && length(x)<=98) || Math.abs(length(a)-length(b))>7)
    return "duration_mismatch";
  if(lag===1)return day(a.start)===day(b.end)+1?null:"nonadjacent";
  if(lag!==4 || a.offset!==b.offset || !["start","end"].every(k=>{
    const diff=day(a[k])-day(b[k]);
    return diff>=364 && diff<=366;
  }))return "fiscal_mismatch";
  return null;
}

function quarter(b,q,j){
  const i=Math.floor(j/4),w=b.windows[i],get=label=>w.observations.find(o=>o.label===label);
  const direct=get("quarter_"+j),derived=!direct;
  const inputs=direct?[direct]:[get("fy"),get("fy_9m")];
  const rev=inputs.map(o=>b.evidence[o.revenue_id]),oi=inputs.map(o=>b.evidence[o.selected]);
  const start=derived?next(rev[1].end):rev[0].start,end=rev[0].end;
  const revenue=rev[0].val-(rev[1]?.val??0);
  const fyEnd=b.evidence[get("fy").revenue_id].end;
  const fyIndex=q.periods.indexOf(fyEnd);
  ok(Math.floor(fyIndex/4)===i,"FY end");
  const offset=(j-fyIndex+4)%4;
  ok(derived===(offset===0) && q.periods[j]===end && (!derived||rev[0].start===rev[1].start) &&
    Number.isSafeInteger(revenue) && day(end)-day(start)+1>=84 && day(end)-day(start)+1<=98,"period");
  const projection=q.statements.income_statement,cell=projection.revenue[j];
  ok(!cell || cell[0]===revenue && cell[2]===start && cell[1]==="USD","revenue projection");
  let income=null;
  if(!w.reason){
    ok(oi.every((x,k)=>x && x.start===rev[k].start && x.end===rev[k].end &&
      x.accession===rev[k].accession && x.filed===rev[k].filed && x.tag==="OperatingIncomeLoss"),"pair");
    income=oi[0].val-(oi[1]?.val??0);
    const t=w.quarters[3-j%4],p=projection.operating_income?.[j];
    ok(Number.isSafeInteger(income) && t.start===start && t.end===end && t.amount===income &&
      (!p || p[0]===income && p[1]==="USD" && p[2]===start),"income tie");
  }
  return {j,start,end,offset,derived,revenue,income,reason:w.reason,
    revenue_ids:inputs.map(x=>x.revenue_id),income_ids:inputs.map(x=>x.selected).filter(Boolean),
    projection_income_present:!!projection.operating_income?.[j]};
}

function issuer(io,b,body){
  const {cik,projection,packed,decoded,source_url,source_sha256}=b;
  const gz=io.read(root+"companyfacts/"+cik+".json.gz");
  const raw=io.read(root+"read_projection/"+cik+"-"+projection+".json");
  ok(io.sha(gz)===packed && io.sha(raw)===projection,"input digest");
  const plain=io.unpack(gz),d=JSON.parse(io.text(raw)),c=JSON.parse(plain);
  ok(io.sha(plain)===decoded && c.cik===cik && d.issuer.cik===cik && d.as_of===vintage &&
    c.source_url===source_url && c.source_sha256===source_sha256,"basis");
  for(const x of Object.values(b.evidence)){
    const r=c.fields[x.cache_metric][x.cache_ordinal-1];
    ok(x.cik===cik && x.unit==="USD" && x.filed<=vintage && x.filed>=x.end_date &&
       r.accn===x.accession && r.filed===x.filed && r.form===x.form && r.unit===x.unit &&
       r.tag===x.tag && r.taxonomy===x.taxonomy && r.start===x.start_date && r.end===x.end_date &&
       r.val===x.value,"cache ordinal");
    if(x.cache_metric==="revenue" || x.cache_metric==="operating_income")
      ok(x.val===r.val && x.start===r.start && x.end===r.end,"aliases");
  }
  const q=d.views.quarterly.statement_history;
  const strip=q.periods.map((_,j)=>quarter(b,q,j));
  ok(strip.length===8 && strip.every((x,j)=>!j||next(x.end)===strip[j-1].start),"continuity");
  for(const [i,w] of b.windows.entries()){
    const part=strip.slice(i*4,i*4+4),sum=k=>part.reduce((s,x)=>s+x[k],0);
    ok(part[0].end===w.end && part[3].start===w.start && part.filter(x=>x.derived).length===1 &&
      sum("revenue")===w.revenue && (w.reason?part.every(x=>x.income===null):sum("income")===w.income),"window tie");
  }
  const metrics=[];
  for(const [lag,calculation] of [[0,"actual"],[1,"qoq"],[4,"yoy"]]){
    for(const a of strip.slice(0,8-lag)){
      const z=strip[a.j+lag],periods=lag?[a,z]:[a],slots=periods.map(x=>x.j);
      const windows=unique(slots.map(j=>Math.floor(j/4)));
      const basis=lag?comparable(a,z,lag):a.reason;
      const validation_ids=unique(windows.flatMap(i=>b.windows[i].input_ids));
      for(const metric of ["operating_income","operating_margin"]){
        const margin=metric==="operating_margin",unit=margin?(lag?"percentage_points":"ratio"):(lag?"ratio":"USD");
        const input_ids=unique(periods.flatMap(x=>margin?[...x.income_ids,...x.revenue_ids]:x.income_ids));
        const last=input_ids.map(id=>b.evidence[id].filed).sort().at(-1);
        let reason=basis,v=null;
        if(!reason && margin && periods.some(x=>x.revenue<=0))reason="nonpositive_revenue";
        if(!reason && margin)v=lag?100*(a.income/a.revenue-z.income/z.revenue):a.income/a.revenue;
        if(!reason && !margin){
          if(lag){const g=growth(a.income,z.income);reason=g.reason;v=g.amount;}
          else v=a.income;
        }
        ok(reason || Number.isFinite(v) && last<=vintage,"value");
        metrics.push({key:[cik,"quarterly",a.end,metric,calculation,vintage,version],
          cik,metric,period_type:"quarterly",calculation,formula_version:version,as_of:vintage,
          start_date:a.start,end_date:a.end,period_end:a.end,unit,currency:"USD",slots,windows,
          input_ids,validation_ids,last_input_filed_on:reason?null:last,
          sign_change:lag && a.income!==null && z.income!==null?Math.sign(a.income)*Math.sign(z.income)<0:null,
          negative_income:a.income===null?null:a.income<0,reason,status:reason?"held":"source_review",
          review_value:reason?null:unit==="USD"?v:Number(v.toFixed(12)),value:null,exportable:false});
      }
    }
  }
  return {cik,projection,packed,decoded,source_url,source_sha256,retrieved_at:b.retrieved_at,
    evidence:b.evidence,windows:b.windows,strip,metrics,rendered:cik==="0001600033"?elf(b,body,strip):null};
}

export function prepare(io,bytes,body){
  ok(io.sha(bytes)===parent && io.sha(body)===receipt,"pins");
  const p=JSON.parse(io.text(bytes));
  ok(!p.approved && p.admitted===0 && p.issuers.length===66,"parent");
  const issuers=p.issuers.map(b=>issuer(io,b,io.text(body)));
  ok(issuers.filter(b=>b.rendered).length===1,"ELF");
  return {revision,parent,catalog,issuers,approved:false,admitted:0};
}

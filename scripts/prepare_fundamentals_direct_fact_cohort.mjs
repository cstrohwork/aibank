// #227 bounded cache-only direct-fact candidate. No acquisition or database write.
// A narrower raw-source bridge, not a substitute for #474 normalization or #84 review.
const VERSION="cs227-direct-fact-cohort-1.0.0", ASOF="2026-12-26";
const RAW={
 revenue:["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet","RevenueFromContractWithCustomerIncludingAssessedTax"],
 gross_profit:["GrossProfit"],operating_income:["OperatingIncomeLoss"],net_income:["NetIncomeLoss"],
 eps_diluted:["EarningsPerShareDiluted"],operating_cash_flow:["NetCashProvidedByUsedInOperatingActivities"],
 capital_expenditure:["PaymentsToAcquirePropertyPlantAndEquipment"],
 depreciation_amortization:["DepreciationDepletionAndAmortization"]
};
const margin={gross_margin:"gross_profit",operating_margin:"operating_income",net_margin:"net_income",fcf_margin:"free_cash_flow"};
const metrics=[...Object.keys(RAW),"free_cash_flow","operating_income_plus_da_proxy","ebitda",...Object.keys(margin)];
const valuations=["pe","ev_ebitda","ev_ebit","ev_sales","price_sales","price_book","price_fcf","fcf_yield","earnings_yield","dividend_yield","peg","market_cap","enterprise_value"];
const catalog={version:VERSION,method:"Direct exact-duration US-GAAP cache facts, newest filing day; conflicting contexts held. No filed-table fallback or cumulative-quarter inference.",
 actual:"latest comparable fiscal duration anchored to reported revenue",growth:"current/prior-1, positive base, nonnegative current; exact fiscal continuity or matching annual horizon",
 cagr:"(current/prior)^(1/n)-1, positive endpoints for n>1",margin:"positive revenue denominator; change percentage points",fcf:"OCF minus positive PPE cash payment",proxy:"operating income plus D&A; explicitly not EBITDA",
 ttm:"four contiguous same-concept discrete quarters or exact FY plus current minus comparative YTD of same 10-Q; no EPS summation",valuation:"no cached authorized matching price for this cohort; all point-in-time slots held",estimate:"no input; no consensus invented"};
function utf8(s){const a=[];for(const c of s){let n=c.codePointAt(0);if(n<128)a.push(n);else if(n<2048)a.push(192|(n>>6),128|(n&63));else if(n<65536)a.push(224|(n>>12),128|((n>>6)&63),128|(n&63));else a.push(240|(n>>18),128|((n>>12)&63),128|((n>>6)&63),128|(n&63))}return Uint8Array.from(a)}
function canonical(x){if(x===null||typeof x!=="object")return JSON.stringify(x);if(Array.isArray(x))return "["+x.map(canonical).join(",")+"]";return "{"+Object.keys(x).sort().map(k=>JSON.stringify(k)+":"+canonical(x[k])).join(",")+"}"}
function digest(data,sha1=false){
 if(typeof data==="string")data=utf8(data);
 const n=data.length,b=new Uint8Array(((n+9+63)>>6)<<6);b.set(data);b[n]=128;const view=new DataView(b.buffer);view.setUint32(b.length-8,Math.floor(n/536870912));view.setUint32(b.length-4,(n*8)>>>0);
 const rot=(x,s)=>(x>>>s)|(x<<(32-s));
 let h=sha1?[0x67452301,0xefcdab89,0x98badcfe,0x10325476,0xc3d2e1f0]:[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
 const K=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
 for(let offset=0;offset<b.length;offset+=64){const w=new Int32Array(sha1?80:64);for(let t=0;t<16;t++)w[t]=view.getInt32(offset+4*t);for(let t=16;t<w.length;t++)w[t]=sha1?rot(w[t-3]^w[t-8]^w[t-14]^w[t-16],31):((rot(w[t-15],7)^rot(w[t-15],18)^(w[t-15]>>>3))+w[t-16]+(rot(w[t-2],17)^rot(w[t-2],19)^(w[t-2]>>>10))+w[t-7])|0;
 let [a,c,e,f,g,i,j,k]=h;
 if(sha1){for(let t=0;t<80;t++){let q=t<20?((c&e)|(~c&f)):t<40?(c^e^f):t<60?((c&e)|(c&f)|(e&f)):(c^e^f);let z=(rot(a,27)+q+g+w[t]+(t<20?0x5a827999:t<40?0x6ed9eba1:t<60?0x8f1bbcdc:0xca62c1d6))|0;g=f;f=e;e=rot(c,2);c=a;a=z} [a,c,e,f,g].forEach((x,t)=>h[t]=(h[t]+x)|0)}
 else{for(let t=0;t<64;t++){let x=(k+(rot(g,6)^rot(g,11)^rot(g,25))+((g&i)^(~g&j))+K[t]+w[t])|0,y=((rot(a,2)^rot(a,13)^rot(a,22))+((a&c)^(a&e)^(c&e)))|0;k=j;j=i;i=g;g=(f+x)|0;f=e;e=c;c=a;a=(x+y)|0} [a,c,e,f,g,i,j,k].forEach((x,t)=>h[t]=(h[t]+x)|0)}
 } return h.map(x=>(x>>>0).toString(16).padStart(8,"0")).join("");
}
function gitBlob(b){const pre=utf8("blob "+b.length+"\0"),all=new Uint8Array(pre.length+b.length);all.set(pre);all.set(b,pre.length);return digest(all,true)}
const day=s=>{if(!/^\d{4}-\d{2}-\d{2}$/.test(s??""))return NaN;const t=Date.parse(s);return Number.isFinite(t)&&new Date(t).toISOString().slice(0,10)===s?t/86400000:NaN};
const diff=(a,b)=>day(a)-day(b), prev=s=>new Date((day(s)-1)*86400000).toISOString().slice(0,10);
const duration=x=>diff(x.end,x.start)+1;
const missing=(status,refs=[])=>({value:null,status,input_ids:refs,basis:null,start_date:null,end_date:null,unit:null,method:null});
const point=(value,unit,start,end,basis,refs,method)=>Number.isFinite(value)?{value,status:"available",input_ids:[...new Set(refs)],basis,start_date:start,end_date:end,unit,method}:missing("invalid_nonfinite_input",refs);
function same(a,b){return canonical(a)===canonical(b)}
function eligible(m,p,asof){let unit=m==="eps_diluted"?"USD/shares":"USD";return p.taxonomy==="us-gaap"&&RAW[m].includes(p.tag)&&p.unit===unit&&["10-K","10-K/A","10-Q","10-Q/A"].includes(p.form)&&/^\d{10}-\d{2}-\d{6}$/.test(p.accn)&&Number.isFinite(p.val)&&day(p.start)<=day(p.end)&&day(p.end)<=day(p.filed)&&day(p.filed)<=day(asof)}
function calculate(docs,pins,market,sourceRevision,asof=ASOF){
 const rows=[],evidence={},issuers={};
 const ev=(kind,payload)=>{const x={kind,payload},id=digest(canonical(x));evidence[id]=x;return id};
 const add=(cik,f,end,m,c,x)=>rows.push({cik,period_type:f,period_end:end,metric:m,calculation:c,as_of:asof,currency:"USD",formula_version:VERSION,...x});
 for(const doc of docs.slice().sort((a,b)=>a.cik.localeCompare(b.cik))){
 const {cik,fields}=doc;if(!pins[cik]||doc.source_url!=="https://data.sec.gov/api/xbrl/companyfacts/CIK"+cik+".json")throw Error("source mismatch");
 const items={};for(const m of Object.keys(RAW))items[m]=(fields[m]??[]).filter(p=>eligible(m,p,asof));
 const dates=(f)=>[...new Set(items.revenue.filter(p=>f==="annual"?duration(p)>=350&&duration(p)<=380:duration(p)>=65&&duration(p)<=110).map(p=>p.end))].sort().reverse();
 const annual=dates("annual"),quarterly=dates("quarterly");
 function raw(m,f,end){
  const xs=items[m].filter(p=>p.end===end&&(f==="annual"?duration(p)>=350&&duration(p)<=380:duration(p)>=65&&duration(p)<=110));
  if(!xs.length)return missing("no_direct_comparable_fact");
  const latest=xs.map(p=>p.filed).sort().at(-1), ys=xs.filter(p=>p.filed===latest);
  const unique=[...new Set(ys.map(p=>canonical([p.start,p.end,p.tag,p.val,p.accn,p.unit])))];
  const refs=ys.map(p=>ev("direct_normalized_cache_fact",{cik,metric:m,source_url:doc.source_url,fact:p}));
  if(unique.length!==1)return missing("ambiguous_latest_filing_context",refs);
  const p=ys[0];if(["capital_expenditure","depreciation_amortization"].includes(m)&&p.val<0)return missing("negative_expense_payment_basis",refs);
  return point(p.val,p.unit,p.start,p.end,[m,p.tag,p.unit],refs,"reported_direct");
 }
 function combine(a,b,m,op){const refs=[...a.input_ids,...b.input_ids];if(a.value===null||b.value===null)return missing("missing_component",refs);
  if(a.start_date!==b.start_date||a.end_date!==b.end_date||a.unit!==b.unit)return missing("component_period_or_currency_mismatch",refs);
  if(op==="ratio"&&b.value<=0)return missing("nonpositive_revenue_denominator",refs);
  return point(op==="ratio"?a.value/b.value:op==="minus"?a.value-b.value:a.value+b.value,op==="ratio"?"ratio":a.unit,a.start_date,a.end_date,[m,a.basis,b.basis],refs,op);
 }
 function derived(raws){const x={...raws};x.free_cash_flow=combine(x.operating_cash_flow,x.capital_expenditure,"free_cash_flow","minus");x.operating_income_plus_da_proxy=combine(x.operating_income,x.depreciation_amortization,"operating_income_plus_da_proxy","plus");x.ebitda=missing("unreconciled_ebitda_scope");for(const [m,n] of Object.entries(margin))x[m]=combine(x[n],x.revenue,m,"ratio");return x}
 const records={annual:{},quarterly:{}};for(const [f,ds] of [["annual",annual.slice(0,8)],["quarterly",quarterly.slice(0,12)]])for(const end of ds)records[f][end]=derived(Object.fromEntries(Object.keys(RAW).map(m=>[m,raw(m,f,end)])));
 const cmp=(a,b,m,n,qoq=false)=>{
  const refs=[...a.input_ids,...b.input_ids];if(a.value===null||b.value===null)return missing("missing_comparable_input",refs);
  if(!same(a.basis,b.basis)||a.unit!==b.unit)return missing("incompatible_concept_currency_or_scope",refs);
  if(Math.abs(diff(a.end_date,a.start_date)-diff(b.end_date,b.start_date))>8)return missing("noncomparable_fiscal_duration",refs);
  if(qoq?prev(a.start_date)!==b.end_date:Math.abs(diff(a.end_date,b.end_date)-365.2425*n)>14)return missing("noncomparable_fiscal_end",refs);
  if(m==="eps_diluted"){const acc=new Set(refs.map(id=>evidence[id].payload.fact.accn));if(acc.size!==1)return missing("eps_share_split_basis_unverified",refs)}
  if(m in margin)return point(100*(a.value-b.value),"percentage_points",a.start_date,a.end_date,[m,a.basis],refs,"margin_change");
  if(a.value<0&&b.value>0||a.value>0&&b.value<0)return missing("sign_change",refs);
  if(b.value===0)return missing("zero_growth_base",refs);if(b.value<0||a.value<0)return missing("negative_growth_basis",refs);
  if(n>1&&a.value===0)return missing("nonpositive_cagr_endpoint",refs);
  return point(n>1?(a.value/b.value)**(1/n)-1:a.value/b.value-1,"ratio",a.start_date,a.end_date,[m,a.basis],refs,n>1?"cagr":"growth");
 };
 for(const f of ["annual","quarterly"]){const rec=records[f],end=Object.keys(rec)[0]??null;
 for(const m of metrics){let a=rec[end]?.[m]??missing("no_observed_period");add(cik,f,end,m,"actual",a);
  for(const [label,n] of f==="annual"?[["yoy",1],["cagr_1y",1],["cagr_3y",3],["cagr_5y",5]]:[["yoy",1],["qoq",0]]){
   if(m in margin&&label.startsWith("cagr"))continue;const candidates=Object.keys(rec).filter(e=>e<end&&(n?Math.abs(diff(end,e)-365.2425*n)<=14:a.start_date&&prev(a.start_date)===e));
   add(cik,f,end,m,label,candidates.length===1?cmp(a,rec[candidates[0]][m],m,n,!n):missing(candidates.length?"ambiguous_comparable_period":"missing_comparable_period",a.input_ids));
  }
 }}
 function bridge(m,end){
  if(!end)return missing("no_observed_period");
  const fiscalEnds=annual.filter(e=>e<=end&&diff(end,e)<=310),fyEnd=fiscalEnds[0];if(!fyEnd)return missing("missing_prior_fiscal_year_for_ttm_bridge");
  const fy=records.annual[fyEnd]?.[m]??raw(m,"annual",fyEnd);
  if(fy.value===null)return missing("missing_prior_fy_component",fy.input_ids);
  if(fyEnd===end)return {...fy,method:"reported_full_fy_ending_ttm_date"};
  const curStart=new Date((day(fyEnd)+1)*86400000).toISOString().slice(0,10), candidates=items[m].filter(p=>p.start===curStart&&p.end===end&&["10-Q","10-Q/A"].includes(p.form)&&duration(p)>=65&&duration(p)<=310);
  if(!candidates.length)return missing("missing_current_ytd_context",fy.input_ids);
  const latest=candidates.map(p=>p.filed).sort().at(-1), curRows=candidates.filter(p=>p.filed===latest);
  const curRefs=curRows.map(p=>ev("direct_normalized_cache_fact",{cik,metric:m,source_url:doc.source_url,fact:p}));
  if(new Set(curRows.map(p=>canonical([p.accn,p.tag,p.val,p.start,p.end,p.unit]))).size!==1)return missing("ambiguous_current_ytd_vintage",[...fy.input_ids,...curRefs]);
  const cur=curRows[0];if(!same([m,cur.tag,cur.unit],fy.basis))return missing("incompatible_current_ytd_concept",[...fy.input_ids,...curRefs]);
  if(fy.input_ids.some(id=>evidence[id].payload.fact.filed>cur.filed))return missing("prior_fy_vintage_later_than_ytd_filing",[...fy.input_ids,...curRefs]);
  const priorRows=items[m].filter(p=>p.accn===cur.accn&&p.filed===cur.filed&&p.start===fy.start_date&&p.tag===cur.tag&&p.unit===cur.unit&&p.end<fyEnd&&Math.abs(diff(cur.end,p.end)-365.2425)<=14&&Math.abs(duration(cur)-duration(p))<=8);
  const priorRefs=priorRows.map(p=>ev("direct_normalized_cache_fact",{cik,metric:m,source_url:doc.source_url,fact:p})),refs=[...fy.input_ids,...curRefs,...priorRefs];
  if(!priorRows.length||new Set(priorRows.map(p=>canonical([p.end,p.val]))).size!==1)return missing("missing_or_ambiguous_same_filing_prior_ytd",refs);
  const prior=priorRows[0],later=items[m].filter(p=>p.start===prior.start&&p.end===prior.end&&p.tag===prior.tag&&p.filed>prior.filed&&p.val!==prior.val);
  if(later.length)return missing("later_prior_ytd_restated",[...refs,...later.map(p=>ev("direct_normalized_cache_fact",{cik,metric:m,source_url:doc.source_url,fact:p}))]);
  const start=new Date((day(prior.end)+1)*86400000).toISOString().slice(0,10),value=fy.value+cur.val-prior.val;
  if(diff(end,start)+1<350||diff(end,start)+1>380)return missing("noncomparable_ttm_duration",refs);
  if(["capital_expenditure","depreciation_amortization"].includes(m)&&Math.min(value,cur.val,prior.val)<0)return missing("negative_expense_payment_basis",refs);
  return point(value,cur.unit,start,end,fy.basis,refs,"fy_plus_current_ytd_minus_comparative_ytd");
 }
 function ttm(end){const raw={};for(const m of Object.keys(RAW)){let q=end,ps=[];if(m==="eps_diluted"){raw[m]=missing("ttm_eps_share_basis_and_weighting_unverified");continue}
  for(let i=0;i<4;i++){const p=records.quarterly[q]?.[m];if(!p||p.value===null)break;ps.push(p);q=prev(p.start_date)}
  const refs=ps.flatMap(p=>p.input_ids);
  if(ps.length!==4)raw[m]=missing("missing_contiguous_discrete_quarter",refs);
  else if(!ps.every(p=>same(p.basis,ps[0].basis)))raw[m]=missing("incompatible_quarter_concept_currency_or_scope",refs);
  else if(diff(end,ps[3].start_date)+1<350||diff(end,ps[3].start_date)+1>380)raw[m]=missing("noncomparable_ttm_duration",refs);
  else raw[m]=point(ps.reduce((s,p)=>s+p.value,0),ps[0].unit,ps[3].start_date,end,ps[0].basis,refs,"four_contiguous_quarters");
  if(raw[m].value===null){const b=bridge(m,end);raw[m]=b.value===null?missing(b.status,[...raw[m].input_ids,...b.input_ids]):b;}
 }return derived(raw)}
 const end=quarterly[0]??null, candidates=quarterly.filter(e=>Math.abs(diff(end,e)-365.2425)<=14),now=ttm(end),old=ttm(candidates.length===1?candidates[0]:null);
 for(const m of metrics){add(cik,"ttm",end,m,"actual",now[m]);add(cik,"ttm",end,m,"yoy",cmp(now[m],old[m],m,1))}
 const marketRows=market.observations.filter(p=>p.cik===cik);if(marketRows.length)throw Error("unexpected price input; separate reviewed price lane required");
 add(cik,"annual",annual[0]??null,"pe","historical_fiscal_pe",missing("no_reviewed_historical_close"));
 for(const m of valuations)add(cik,"ttm",end,m,"point_in_time_valuation",missing("no_authorized_point_in_time_price_actual_shares_and_ev_basis"));
 issuers[cik]={name:doc.entity_name,retained_source_fact_records:Object.values(fields).reduce((n,a)=>n+a.length,0),direct_eligible_records:Object.values(items).reduce((n,a)=>n+a.length,0),annual_periods:annual.length,quarterly_periods:quarterly.length,latest_annual:annual[0]??null,latest_quarterly:quarterly[0]??null,price_observations:marketRows.length};
 }
 const status_counts={};for(const r of rows){status_counts[r.status]=(status_counts[r.status]??0)+1;if((r.value===null)!==(r.status!=="available")||!r.input_ids.every(id=>evidence[id])||(r.value!==null&&!r.input_ids.length))throw Error("status/evidence mismatch")}
 const used=new Set(rows.flatMap(r=>r.input_ids));for(const id of Object.keys(evidence))if(!used.has(id))delete evidence[id];
 if(new Set(rows.map(r=>canonical([r.cik,r.period_type,r.period_end,r.metric,r.calculation,r.as_of]))).size!==rows.length)throw Error("duplicate row");
 return {schema_version:1,status:"candidate_for_independent_review_not_production",source_revision:sourceRevision,as_of:asof,catalog,source_pins:pins,issuers,coverage:{cohort_issuers:docs.length,issuer_denominator:docs.length,metric_slots:rows.length,available:status_counts.available??0,withheld:rows.length-(status_counts.available??0),status_counts,universe_denominator:null,estimate_rows:0,estimate_status:"no reviewed source vintages"},limitations:["Direct source-only cohort; no filed-table/normalizer or cumulative cash-flow fallback; #84 must reconcile original filings and use #474 normalization for production admission.","Current cache filing dates not a complete historical vintage ledger; reported growth not organic; business-scope changes not independently reconciled.","No acquisition, pricing, valuation, estimates, global denominator or canonical admissions."],rows,evidence};
}
function selfTest(){
 const eq=(a,b)=>{if(!same(a,b))throw Error("test "+canonical([a,b]))};
 eq(digest("abc"),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");eq(digest("abc",true),"a9993e364706816aba3e25717850c26c9cd0d89d");eq(diff("2024-03-01","2024-02-28"),2);eq(prev("2024-03-01"),"2024-02-29");
 const p={tag:"RevenueFromContractWithCustomerExcludingAssessedTax",taxonomy:"us-gaap",unit:"USD",val:100,start:"2025-01-01",end:"2025-12-31",filed:"2026-02-01",accn:"0000000001-26-000001",form:"10-K"};
 eq(eligible("revenue",p,ASOF),true);eq(eligible("revenue",{...p,filed:"2027-01-01"},ASOF),false);eq(eligible("revenue",{...p,unit:"EUR"},ASOF),false);eq(eligible("net_income",p,ASOF),false);
 const d={cik:"0000000001",entity_name:"Fixture",source_url:"https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json",fields:{revenue:[p,{...p,val:50,start:"2024-01-01",end:"2024-12-31"}]}};
 const result=calculate([d],{[d.cik]:{}},{observations:[]},"fixture");
 const row=(x,c)=>x.rows.find(r=>r.period_type==="annual"&&r.metric==="revenue"&&r.calculation===c);
 eq(row(result,"yoy").value,1);eq(row(result,"cagr_1y").value,1);
 d.fields.revenue.push({...p,val:101});const conflict=calculate([d],{[d.cik]:{}},{observations:[]},"fixture");eq(row(conflict,"actual").status,"ambiguous_latest_filing_context");eq(row(conflict,"yoy").value,null);
 const full={...p,val:100,filed:"2026-02-01"};const cur={...p,val:90,start:"2026-01-01",end:"2026-09-30",filed:"2026-10-24",accn:"0000000001-26-000003",form:"10-Q"};const prior={...cur,val:70,start:"2025-01-01",end:"2025-09-30"};const discrete={...cur,val:30,start:"2026-07-01"};d.fields.revenue=[full,cur,prior,discrete];const tr=calculate([d],{[d.cik]:{}},{observations:[]},"fixture");const t=tr.rows.find(r=>r.period_type==="ttm"&&r.metric==="revenue"&&r.calculation==="actual");eq(t.value,120);eq(t.method,"fy_plus_current_ytd_minus_comparative_ytd");d.fields.revenue.push({...prior,val:71,filed:"2026-11-01",accn:"0000000001-26-000004"});const hold=calculate([d],{[d.cik]:{}},{observations:[]},"fixture");eq(hold.rows.find(r=>r.period_type==="ttm"&&r.metric==="revenue"&&r.calculation==="actual").status,"later_prior_ytd_restated");return 15;
}

function decodeCache(s) {
 const alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/", a=[];
 let acc=0,bits=0; for(const ch of s){if(ch==="=")break;const n=alphabet.indexOf(ch);if(n<0)continue;acc=(acc<<6)|n;bits+=6;if(bits>=8){bits-=8;a.push((acc>>>bits)&255)}}
 const b=Uint8Array.from(a); if(b[0]!==31||b[1]!==139||b[2]!==8)throw Error("not gzip");
 let pos=10,fl=b[3];if(fl&4){let n=b[pos]|(b[pos+1]<<8);pos+=2+n}if(fl&8){while(b[pos++]){}}if(fl&16){while(b[pos++]){}}if(fl&2)pos+=2;if(fl&224)throw Error("bad gzip flags");
 let bit=pos*8, out=[];
 const read=n=>{let v=0;for(let i=0;i<n;i++){if(bit>=(b.length-8)*8)throw Error("truncated deflate");v|=((b[bit>>3]>>(bit&7))&1)<<i;bit++}return v};
 function tree(lens){let counts=Array(16).fill(0),next=Array(16).fill(0),maps=Array.from({length:16},()=>new Map());for(const l of lens)if(l)counts[l]++;let code=0;for(let l=1;l<=15;l++){code=(code+counts[l-1])<<1;next[l]=code}for(let i=0;i<lens.length;i++){let n=lens[i];if(n)maps[n].set(next[n]++,i)}return maps}
 function symbol(t){let code=0;for(let n=1;n<=15;n++){code=(code<<1)|read(1);if(t[n].has(code))return t[n].get(code)}throw Error("invalid Huffman symbol")}
 const lb=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],le=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0],db=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],de=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13];
 let final;do{final=read(1);let type=read(2);if(type===0){bit=(bit+7)&~7;let n=read(16),inv=read(16);if((n^inv)!==65535)throw Error("stored len");for(let i=0;i<n;i++)out.push(read(8));continue}
 let lit,dist;if(type===1){lit=tree(Array.from({length:288},(_,i)=>i<144?8:i<256?9:i<280?7:8));dist=tree(Array(32).fill(5))}
 else if(type===2){let nl=read(5)+257,nd=read(5)+1,nc=read(4)+4,order=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15],cl=Array(19).fill(0);for(let i=0;i<nc;i++)cl[order[i]]=read(3);let ct=tree(cl),lens=[];while(lens.length<nl+nd){let c=symbol(ct);if(c<16)lens.push(c);else{let n=c===16?read(2)+3:c===17?read(3)+3:read(7)+11,v=c===16?lens.at(-1):0;while(n--)lens.push(v)}}if(lens.length!==nl+nd)throw Error("invalid lengths");lit=tree(lens.slice(0,nl));dist=tree(lens.slice(nl))}
 else throw Error("reserved block");
 while(true){let c=symbol(lit);if(c<256)out.push(c);else if(c===256)break;else{let n=lb[c-257]+read(le[c-257]),d=symbol(dist);d=db[d]+read(de[d]);if(!n||!d||d>out.length)throw Error("invalid copy");while(n--)out.push(out[out.length-d])}if(out.length>30000000)throw Error("output bound")}
 }while(!final);
 if(Math.ceil(bit/8)!==b.length-8)throw Error("trailing gzip content");
 const u32=i=>(b[i]|b[i+1]<<8|b[i+2]<<16|b[i+3]<<24)>>>0;let crc=0xffffffff;for(const v of out){crc^=v;for(let j=0;j<8;j++)crc=(crc>>>1)^((crc&1)?0xedb88320:0)}crc=(crc^0xffffffff)>>>0;
 if(crc!==u32(b.length-8)||(out.length>>>0)!==u32(b.length-4))throw Error("gzip verification");
 let str="";for(let i=0;i<out.length;i++){const x=out[i];if(x<128)str+=String.fromCharCode(x);else if(x<224)str+=String.fromCharCode(((x&31)<<6)|(out[++i]&63));else if(x<240)str+=String.fromCharCode(((x&15)<<12)|((out[++i]&63)<<6)|(out[++i]&63));else str+=String.fromCodePoint(((x&7)<<18)|((out[++i]&63)<<12)|((out[++i]&63)<<6)|(out[++i]&63))}
 return {bytes:b,rawLength:out.length,crc,doc:JSON.parse(str)};
}

const COHORT=["0000789019","0001018724","0001326801","0001652044"];
function buildFromBytes(input,marketBytes,sourceRevision,asof){
 if(!/^[0-9a-f]{40}$/.test(sourceRevision))throw Error("exact source revision required");
 const docs=[],pins={};
 for(const cik of COHORT){const x=decodeCache(input[cik]);if(x.doc.cik!==cik)throw Error("issuer CIK mismatch");docs.push(x.doc);pins[cik]={companyfacts:{path:cik+".json.gz",bytes:x.bytes.length,sha256:digest(x.bytes),git_blob:gitBlob(x.bytes),gzip_crc32:x.crc,gzip_uncompressed_bytes:x.rawLength,upstream_source_sha256:x.doc.source_sha256,retrieved_at:x.doc.retrieved_at}};}
 const marketText=marketBytes.toString("utf8"),market=JSON.parse(marketText);
 const out=calculate(docs,pins,market,sourceRevision,asof);
 out.market_input_pin={path:"market_inputs.json",git_blob:gitBlob(marketBytes),sha256:digest(marketBytes),bytes:marketBytes.length};
 return out;
}
export {calculate,selfTest,buildFromBytes,canonical,digest};
// node scripts/prepare_fundamentals_direct_fact_cohort.mjs <cache-dir> <exact-source-revision> <as-of> <output> [--verify]
// --verify compares existing artifact; generation uses exclusive creation.
if(process.argv[1]&&import.meta.url===(await import("node:url")).pathToFileURL(process.argv[1]).href){
 const fs=await import("node:fs"),path=await import("node:path");
 const [dir,ref,asof,out,mode]=process.argv.slice(2);
 if(dir==="--self-test"){console.log(selfTest()+" checks passed");}
 else {if(!dir||!ref||!asof||!out||!Number.isFinite(day(asof)))throw Error("cache-dir, exact source revision, ISO as-of, output required");
 const input=Object.fromEntries(COHORT.map(c=>[c,fs.readFileSync(path.join(dir,"companyfacts",c+".json.gz")).toString("base64")]));
 const r=buildFromBytes(input,fs.readFileSync(path.join(dir,"market_inputs.json")),ref,asof),s=canonical(r)+"\n";
 if(mode==="--verify"){if(fs.readFileSync(out,"utf8")!==s)throw Error("replay mismatch");}else fs.writeFileSync(out,s,{flag:"wx"});
 console.log(canonical(r.coverage));}
}

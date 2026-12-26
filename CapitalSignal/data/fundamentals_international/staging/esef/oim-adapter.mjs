// Offline OIM candidate adapter; no network or production mutation.
// https://www.xbrl.org/guidance/xbrl-json-tutorial/
export function stageOim(doc, meta, maxFacts=50000){
 const fail=m=>{throw Error(m)};
 const day=s=>typeof s==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
 const lei=s=>{if(typeof s!=="string"||!/^[A-Z0-9]{18}\d{2}$/.test(s))return false;let n=0;for(const c of s){for(const d of (/\d/.test(c)?c:String(c.charCodeAt(0)-55)))n=(n*10+Number(d))%97;}return n===1};
 const https=s=>typeof s==="string"&&/^https:\/\/[^/\s]+\/[^\s]+$/.test(s);
 if(!meta||!lei(meta.lei)||!day(meta.period_end)||!meta.filing_id||!https(meta.json_url)||!https(meta.original_source_url)||!/^[A-Z]{3}$/.test(meta.currency)||!/^[A-Z]{2}$/.test(meta.source_country)||!Array.isArray(meta.annual_periods)||!meta.annual_periods.length||meta.annual_periods.length>5)fail("invalid reviewed receipt");
 if(meta.published!=null&&(!day(meta.published)||meta.published<meta.period_end))fail("invalid publication date");
 if(!/^[a-f0-9]{64}$/.test(meta.json_sha256??""))fail("exact JSON digest required");
 const windows=new Map();
 for(const p of meta.annual_periods){if(!day(p.start)||!day(p.end)||p.start>=p.end||p.end>meta.period_end||!Number.isInteger(p.fiscal_year)||windows.has(p.end))fail("invalid reviewed fiscal window");windows.set(p.end,p);}
 if(!windows.has(meta.period_end))fail("missing current fiscal window");
 const info=doc?.documentInfo, ns=info?.namespaces;
 if(info?.documentType!=="https://xbrl.org/2021/xbrl-json"||!ns||!Array.isArray(info.taxonomy)||!doc.facts||Array.isArray(doc.facts)||typeof doc.facts!=="object")fail("not supported OIM");
 const entries=Object.entries(doc.facts);
 if(!Number.isSafeInteger(maxFacts)||maxFacts<1||maxFacts>50000||entries.length>maxFacts)fail("fact budget");
 const qname=s=>{if(typeof s!=="string"||!s.includes(":"))return null;const i=s.indexOf(":");const prefix=s.slice(0,i), local=s.slice(i+1);return ns[prefix]&&local?{uri:ns[prefix],local}:null};
 const boundary=s=>typeof s==="string"&&/^\d{4}-\d{2}-\d{2}T00:00:00$/.test(s)&&day(s.slice(0,10))?s.slice(0,10):null;
 const prior=s=>new Date(Date.parse(s)-86400000).toISOString().slice(0,10);
 const catalog={Revenue:["income","revenue","duration"],ProfitLoss:["income","net_income_consolidated","duration"],ProfitLossAttributableToOwnersOfParent:["income","net_income_parent","duration"],Assets:["balance","total_assets","instant"],Liabilities:["balance","total_liabilities","instant"],Equity:["balance","total_equity","instant"],CurrentAssets:["balance","current_assets","instant"],CurrentLiabilities:["balance","current_liabilities","instant"],CashAndCashEquivalents:["balance","cash_and_equivalents","instant"],CashFlowsFromUsedInOperatingActivities:["cashflow","operating_cash_flow","duration"],CashFlowsFromUsedInInvestingActivities:["cashflow","investing_cash_flow","duration"],CashFlowsFromUsedInFinancingActivities:["cashflow","financing_cash_flow","duration"]};
 const held={}, rows=[], groups=new Map();
 const hold=(reason)=>{held[reason]=(held[reason]??0)+1;};
 for(const [id,f] of entries){
  const d=f?.dimensions??{}, concept=qname(d.concept), entity=qname(d.entity), unit=qname(d.unit);
  if(!concept||!/^https?:\/\/xbrl\.ifrs\.org\/taxonomy\/\d{4}-\d{2}-\d{2}\/ifrs-full$/.test(concept.uri)||!Object.hasOwn(catalog,concept.local)){hold("unmapped_concept");continue;}
  if(entity?.uri!=="http://standards.iso.org/iso/17442"||entity.local!==meta.lei){hold("entity_mismatch");continue;}
  if(Object.keys(d).some(k=>!["concept","entity","period","unit"].includes(k))){hold("extra_dimensions");continue;}
  if(unit?.uri!=="http://www.xbrl.org/2003/iso4217"||unit.local!==meta.currency){hold("non_native_or_unsupported_unit");continue;}
  const [statement,metric,kind]=catalog[concept.local], parts=typeof d.period==="string"?d.period.split("/"):[], first=boundary(parts[0]), last=boundary(parts.at(-1));
  if(!first||!last||parts.length!==(kind==="instant"?1:2)){hold("unsupported_period");continue;}
  const end=prior(last), p=windows.get(end);
  if(!p||(kind==="duration"&&first!==p.start)){hold("not_reviewed_annual_period");continue;}
  if(typeof f.value!=="string"||!/^[-+]?\d+$/.test(f.value)||f.value.length>18||!Number.isSafeInteger(Number(f.value))){hold("nil_or_non_safe_integer");continue;}
  if(f.decimals!==undefined&&(!Number.isInteger(f.decimals)||Math.abs(f.decimals)>100)){hold("unsupported_decimals");continue;}
  const row={cik:null,lei:meta.lei,canonical_issuer_id:null,entity_name:meta.entity_name??null,country:meta.source_country,accession:null,local_filing_id:meta.filing_id,source_filing_key:"oim:"+meta.filing_id,form:"local annual report",filed:meta.published??null,accepted_at:null,filing_period_end:meta.period_end,filing_fiscal_year:windows.get(meta.period_end).fiscal_year,filing_fiscal_period:"FY",source_url:meta.original_source_url,source_json_url:meta.json_url,source_json_sha256:meta.json_sha256,source_package_sha256:meta.package_sha256??null,source_type:"oim_tagged_fact_candidate",source_fact_id:id,accounting_standard:"IFRS taxonomy; consolidation and basis require source review",scope:"unsegmented fact; consolidation not inferred",currency:meta.currency,xbrl_taxonomy:concept.uri,xbrl_tag:concept.local,source_dimensions:d,source_period:d.period,source_decimals:f.decimals??null,statement,metric,source_label:null,source_display_value:f.value,source_scale:1,unit:meta.currency,value:Number(f.value),sign_transform:"as_tagged",start_date:kind==="instant"?null:first,end_date:end,fiscal_year:p.fiscal_year,fiscal_period:"FY",observation_role:end===meta.period_end?"current":"comparative",restatement_status:"as-filed observation; prior filing vintage not compared",requires_reviewed_line_bridge:true,release_status:"held_pending_local_identity_vintage_and_scope_bridge"};
  const key=[row.metric,row.unit,row.start_date,row.end_date].join("|"); if(!groups.has(key))groups.set(key,[]);groups.get(key).push(row);
 }
 for(const g of groups.values()){if(g.length!==1){for(const r of g)hold("duplicate_context_no_selection");continue;}rows.push(g[0]);}
 rows.sort((a,b)=>a.metric.localeCompare(b.metric)||a.end_date.localeCompare(b.end_date)||a.source_fact_id.localeCompare(b.source_fact_id));
 return {schema_version:1,stage:"oim_candidates_held",source_inventory:{local_issuer_denominator:null},checkpoint:{...meta},qa:{input_facts:entries.length,row_count:rows.length,held_by_reason:held,accounted:rows.length+Object.values(held).reduce((a,b)=>a+b,0)},integration:{target_issue:84,production_verified:false,canonical_admissions:0},rows};
}

// Digest is over exact JSON bytes, not original ESEF package. No claim of equivalence.
export async function readCachedOim(path,meta,maxBytes=33554432,maxFacts=50000){
 const {open}=await import('node:fs/promises');const {createHash}=await import('node:crypto');
 if(!Number.isSafeInteger(maxBytes)||maxBytes<1||maxBytes>33554432)throw Error('invalid byte budget');
 const f=await open(path,'r');try{const s=await f.stat();if(!s.isFile()||s.size>maxBytes)throw Error('cache budget');const b=Buffer.alloc(s.size+1);let n=0;while(n<b.length){const r=await f.read(b,n,b.length-n,n);if(!r.bytesRead)break;n+=r.bytesRead;}if(n!==s.size)throw Error('cache changed');const bytes=b.subarray(0,n);const digest=createHash('sha256').update(bytes).digest('hex');if(digest!==meta.json_sha256)throw Error('digest mismatch');return stageOim(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)),meta,maxFacts);}finally{await f.close();}
}

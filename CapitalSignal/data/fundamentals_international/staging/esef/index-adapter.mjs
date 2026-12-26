// Offline cache-first ESEF/UKSEF census stage. No network or production writes.
// Source contract: https://filings.xbrl.org/docs/api ; https://filings.xbrl.org/docs/about
function validLei(s) { if(typeof s!=="string"||!/^[A-Z0-9]{18}[0-9]{2}$/.test(s))return false;let n=0;for(const c of s){const digits=/[0-9]/.test(c)?c:String(c.charCodeAt(0)-55);for(const d of digits)n=(n*10+Number(d))%97;}return n===1; }
function dateOnly(s){return typeof s==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;}
function normalizeIndex(doc,year,maxRows=50000){
 if(!Number.isInteger(year)||year<2020||year>2100)throw Error("invalid year");
 if(!doc||!Array.isArray(doc.data)||!Array.isArray(doc.included)||doc.data.length>maxRows||doc.meta?.count!==doc.data.length||doc.links?.next)throw Error("incomplete/oversized index");
 const entities=new Map();for(const e of doc.included){if(e.type!=="entity"&&e.type!=="entities")continue;if(entities.has(e.id))throw Error("duplicate entity resource");entities.set(e.id,e.attributes);}
 const ids=new Set(),rows=[],held=[];
 for(const f of doc.data){
  if(typeof f.id!=="string"||!f.id||ids.has(f.id))throw Error("duplicate/missing filing id");ids.add(f.id);
  const a=f.attributes??{},e=entities.get(f.relationships?.entity?.data?.id);
  const reasons=[];if(!dateOnly(a.period_end)||!a.period_end.startsWith(String(year)))reasons.push("period");
  if(!/^[A-Z]{2}$/.test(a.country??""))reasons.push("country");
  if(!validLei(e?.identifier))reasons.push("missing_or_invalid_lei");
  if(typeof e?.name!=="string"||!e.name.trim())reasons.push("entity_name");
  if(typeof a.sha256!=="string"||!/^[a-f0-9]{64}$/i.test(a.sha256))reasons.push("package_digest");
  if(typeof a.json_url!=="string"||!a.json_url)reasons.push("missing_json_url");
  if(a.published!=null&&!dateOnly(a.published))reasons.push("published_date_format");
  if(reasons.length){held.push({filing_id:f.id,reasons});continue;}
  rows.push({source:"filings.xbrl.org",filing_id:f.id,lei:e.identifier,entity_name:e.name,source_country:a.country,period_end:a.period_end,published:a.published??null,added:a.date_added??null,processed:a.processed??null,package_sha256:a.sha256.toLowerCase(),json_url:a.json_url,package_url:a.package_url??null,validation_errors:a.error_count??null,canonical_issuer_id:null,release_status:"identity_and_original_filing_review_required"});
 }
 const unique=new Set(rows.map(r=>r.lei)); const groups=new Set(rows.map(r=>`${r.lei}|${r.period_end}`));
 return {year,index_rows:doc.data.length,eligible_metadata_rows:rows.length,distinct_lei:unique.size,distinct_lei_periods:groups.size,held_rows:held.length,rows,held,coverage_basis:"captured index only; not complete local market or global universe; no financial fact admission"};
}
function summarizeDiscovery(records){
 const keys=new Set(),lei=new Set(),periods=new Set();const byCountry={};
 for(const r of records){if(!validLei(r.lei)||!dateOnly(r.period_end)||!/^https:\/\/filings\.xbrl\.org\/entity\/[A-Z0-9]{20}$/.test(r.source_url)||!r.source_url.endsWith(r.lei)||!/^[a-f0-9]{8}$/.test(r.display_hash_prefix))throw Error("invalid discovery receipt");const k=[r.lei,r.period_end,r.country,r.display_hash_prefix].join("|");if(keys.has(k))throw Error("duplicate receipt");keys.add(k);lei.add(r.lei);periods.add(r.lei+"|"+r.period_end);byCountry[r.country]=(byCountry[r.country]??0)+1;}
 return {source_metadata_receipts:keys.size,distinct_lei:lei.size,distinct_lei_periods:periods.size,receipts_by_source_country:byCountry,full_index_captured:false,financial_rows:0,canonical_admissions:0};
}
export {validLei,normalizeIndex,summarizeDiscovery};

// Bound actual cache bytes before JSON parsing. Caller supplies a previously captured file.
export async function readCachedIndex(path,year,maxBytes=67108864,maxRows=50000){
 const {open}=await import('node:fs/promises');
 if(!Number.isSafeInteger(maxBytes)||maxBytes<1||maxBytes>67108864)throw Error('invalid cache budget');
 const f=await open(path,'r');
 try{const s=await f.stat();if(!s.isFile()||s.size>maxBytes)throw Error('oversized/non-file cache');const b=Buffer.alloc(s.size+1);let n=0;while(n<b.length){const x=await f.read(b,n,b.length-n,n);if(!x.bytesRead)break;n+=x.bytesRead;}if(n!==s.size)throw Error('cache changed while reading');return normalizeIndex(JSON.parse(b.subarray(0,n).toString('utf8')),year,maxRows);}finally{await f.close();}
}

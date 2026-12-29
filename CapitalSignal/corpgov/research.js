"use strict";
const $=id=>document.getElementById(id);
const element=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
const percent=x=>x==null?"Unavailable":(x*100).toFixed(2)+"%";
const count=x=>x==null?"Unavailable":Number(x).toLocaleString("en-US",{maximumFractionDigits:2});
const val=x=>x==null?"Unavailable":String(x);
const sourceLink=r=>{
  try {const u=new URL(r.source_url);if(u.protocol==="https:"&&u.hostname==="www.sec.gov"){
    const a=element("a",r.accession+(r.ordinal==null?"":" · row "+r.ordinal));a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";return a;
  }}catch(_){}
  return element("span",val(r.accession));
};
// An independently verified retained search directory contains the literal
// NVIDIA CORPORATION under all three IDs. These tokens are not aliases.
// Source-only disclosure: no canonical issuer mapping or cross-ID rollup.
const discordantNvidiaTokens=new Set(["cusip:57636Q104","cusip:88160R101"]);
const sourceIdentityStatus=id=>!id?"Unresolved security identifier":
 discordantNvidiaTokens.has(id)?"Source-only; conflicting NVIDIA label; issuer link held":
 id==="cusip:67066G104"?"Exact CUSIP; separate conflicting NVIDIA tokens excluded":
 "Exact as-filed identifier; no issuer alias inferred";
const securityLabel=id=>id?String(id).replace(/^cusip:/,""):"Unavailable";
function assertExactSecurity(d,security){
 if(security&&(d.security_id!==security||d.rows.some(r=>r.security_id!==security)))throw Error("Security scope mismatch; withheld from view and export.");
}
// All download metadata is bound to the accepted result, never current form inputs.
function assertResultScope(d,p,offset){
 const a=Object.fromEntries(p);
 assertExactSecurity(d,a.security);
 if(d.kind!==a.kind||d.report_period!==a.period||d.offset!==offset||
    (d.security_id??null)!==(a.security||null)||(d.reporting_investor_id??null)!==(a.investor||null)||
    (d.topic??null)!==(a.topic||null)||!Array.isArray(d.rows)||
    !/^[a-f0-9]{40}$/.test(d.source_commit)||!/^[a-f0-9]{40}$/.test(d.archive_commit)||
    (d.serving_index_sha256!=null&&!/^[a-f0-9]{64}$/.test(d.serving_index_sha256))||
    d.rows.some(r=>(r.report_period!==a.period&&!(a.kind==="filings"&&r.report_period===null))||
      (a.investor&&r.reporting_investor_id!==a.investor)||(a.topic&&a.kind==="topic"&&r.category!==a.topic)))
   throw Error("Result scope or source generation mismatch; withheld from view and export.");
 if(d.release_scope&&(d.processing_coverage_complete||!d.serving_index_sha256))throw Error("Bounded release coverage mismatch.");
}
function exportContext(d){
 const c=d.coverage,s=d.release_scope;
 return {_kind:d.kind,_report_period:d.report_period,_security_filter:d.security_id||"",_investor_filter:d.reporting_investor_id||"",
   _topic_filter:d.topic||"",_observed_matching_rows:d.total_observed_rows,
   _partitions_available:d.partitions_available,_partitions_required:d.partitions_required,
   _processing_coverage_complete:d.processing_coverage_complete,_archive_inventory:c.archive_inventory,_archived:c.archived,
   _unarchived:c.unarchived,_unattempted_archived:c.unattempted_archived,_held_error_accessions:c.held_error_accessions,
   _annual_gate_excluded_proposals:c.annual_gate_excluded_proposals,_source_commit:d.source_commit,_archive_commit:d.archive_commit,
   _serving_index_sha256:d.serving_index_sha256??"",_scope:d.scope,
   _release_slice_type:s?.type??"",_release_slice_accession:s?.accession??"",_release_slice_source_sha256:s?.source_sha256??"",
   _release_slice_source_url:s?.source_url??"",_release_slice_source_rows:s?.source_rows??"",
   _calendar_accessions_known:s?.calendar_accessions_known??"",_canonical_rows_released:s?.canonical_rows_released??""};
}
function csvWriter(fields){
 const lines=[fields.map(safeCSV).join(",")],encoder=new TextEncoder();let bytes=encoder.encode(lines[0]).length;
 return {append(row){const line=fields.map(k=>safeCSV(row[k])).join(",");bytes+=encoder.encode(line).length+2;
   if(bytes>24000000)throw Error("Filtered export exceeds bounded size; narrow the scope.");lines.push(line);},
   finish(){return new Blob([lines.join("\r\n")],{type:"text/csv;charset=utf-8"});}};
}
function writeCSV(fields,records){const writer=csvWriter(fields);for(const row of records)writer.append(row);return writer.finish();}
function saveCSV(blob,name){const url=URL.createObjectURL(blob),a=element("a");a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);}
let current=null,params=null,request=0;
const rangeReady=(async()=>{
 const {RELEASE_PIN}=await import("./range-release-pin.mjs");
 if(RELEASE_PIN===null)return null; // loopback preview only
 const {createRangeClient,assetTransport}=await import("./range-client.mjs");
 const read=assetTransport();
 const bytes=await read("serving-index.json",0,RELEASE_PIN.bytes,RELEASE_PIN.bytes);
 return createRangeClient(bytes,RELEASE_PIN.sha256,read);
})();
rangeReady.catch(()=>{});
async function queryResult(p){
 const client=await rangeReady;
 if(client){const a=Object.fromEntries(p);a.limit=Number(a.limit||100);a.offset=Number(a.offset||0);return client.query(a);}
 const response=await fetch("/api/npx/v1/query?"+p.toString(),{credentials:"same-origin"});
 if(!response.ok)throw Error("Query unavailable. Check the reporting period, CUSIP, CIK or category and verified data access.");
 return response.json();
}
async function searchResult(kind,q){
 const client=await rangeReady;
 if(client)return client.search(kind,q,20);
 const r=await fetch("/api/npx/v1/search?"+new URLSearchParams({kind,q,limit:"20"}),{credentials:"same-origin"});
 if(!r.ok)throw Error("Search unavailable");return r.json();
}
function safeCSV(v){
 let s=v==null?"":String(v);
 if(typeof v==="string"&&(/^[\t\r\n]/.test(s)||/^[=+@-]/.test(s.trimStart())))s="'"+s;
 return '"'+s.replaceAll('"','""')+'"';
}
async function boundedExport(client,p,expected,alive){
 const {ScopeLimit}=await import("./range-client.mjs");
 if(!alive())throw Error("Export superseded");
 const args=Object.fromEntries(p);let offset=0,exported=0,writer=null,pageSize=1000,whole=null;
 const ctx=exportContext(expected),signature=JSON.stringify(ctx),total=expected.total_observed_rows;
 if(!total||total>10000)throw Error("Filtered export must include 1–10,000 observed rows in a pinned generation.");
 // Retain the strict whole-query optimization; only ScopeLimit permits fallback.
 if(typeof client.exportRows==="function"){
   try{whole=await client.exportRows(args);}
   catch(e){if(!(e instanceof ScopeLimit))throw e;}
   if(whole&&(whole.offset!==0||whole.next_offset!==null||whole.rows.length!==whole.total_observed_rows))throw Error("Complete export result mismatch");
 }
 for(;;){
   if(!alive())throw Error("Export superseded");
   let d;
   if(whole){d=whole;whole=null;}
   else try{d=await client.query({...args,offset,limit:pageSize});}
   catch(e){if(!(e instanceof ScopeLimit)||pageSize!==1000)throw e;pageSize=500;d=await client.query({...args,offset,limit:pageSize});}
   if(!alive())throw Error("Export superseded");
   assertResultScope(d,p,offset);
   if(signature!==JSON.stringify(exportContext(d)))throw Error("Source, coverage or result scope changed during export.");
   if(!d.rows.length||d.rows.length>total-offset||d.next_offset!==(offset+d.rows.length<total?offset+d.rows.length:null))
     throw Error("Export pagination mismatch.");
   if(writer===null)writer=csvWriter([...Object.keys(ctx),...Object.keys(d.rows[0]),...(Object.hasOwn(d.rows[0],"security_id")?["_security_identity_status"]:[])]);
   for(const row of d.rows){writer.append({...ctx,...row,_security_identity_status:sourceIdentityStatus(row.security_id)});exported++;}
   if(d.next_offset==null)break;offset=d.next_offset;
 }
 if(exported!==total)throw Error("Export row count mismatch");
 return writer.finish();
}
const investorColumns=[["Reporting investor","filer_name",val],["Report type","report_type",val]];
const common=[["Issuer (as filed)","issuer_name",val],["CUSIP (as filed)","security_id",securityLabel],["Security identity status","_security_identity_status",val],...investorColumns];
const displayValue=(row,key)=>key==="_security_identity_status"?sourceIdentityStatus(row.security_id):row[key];
const metrics=[["Against proposal","against_proposal_rate",percent],["Against management","against_management_rate",percent],
 ["Management alignment","management_alignment_rate",percent],["Management coverage","management_alignment_coverage",percent],
 ["Reconciled proposals","reconciled_cast_proposals",count],["Reported proposals","reported_proposals",count],
 ["Known alignment shares","management_alignment_denominator",count]];
function columns(kind) {
 if(kind==="filings")return [["Reporting investor","filer_name",val],["Form","form",val],
   ["Filing date","filing_date",val],["Report period","report_period",val],["Report type","report_type",val],
   ["Amendment type","amendment_type",val],["Archive status","archive_status",val],["Parse status","parse_state",val],
   ["Disposition","disposition",v=>val(v).replaceAll("_"," ")],["As-filed rows","as_filed_proposals",count],
   ["Annual-gated rows","annual_proposals",count],["Known amendment","filer_has_amendment",v=>v==null?"Unavailable":v?"Yes":"No"],
   ["Unresolved filer record","filer_has_unresolved",v=>v==null?"Unavailable":v?"Yes":"No"],
   ["Same-cycle filings","same_period_filing_count",count],["Source error","source_error",val],["SEC source","source_url",val]];
 if(kind==="proposals")return [...common,["Meeting","meeting_date",val],["Proposal","description",val],
   ...metrics.slice(0,4),["Voted shares","exact_trusted_voted",val],["Participation","participation_rate",percent],
   ["Eligible not voted","eligible_not_voted",val],["Reconciliation","reconciliation_status",val],["SEC source","source_url",val]];
 if(kind==="classifications")return [...common,["Meeting","meeting_date",val],["Direction","classification",val],
   ["As filed","as_filed_direction",val],["Classified shares","classified_shares",val],["Evidence","evidence_kind",val],["SEC source","source_url",val]];
 return [...(kind==="investor"?investorColumns:common),...(kind==="topic"?[["Category","category",val]]:[]),...metrics,
   ...(kind==="activism"?[["Historical signal","signal_status",v=>val(v).replaceAll("_"," ")],["Risk status","activism_risk_status",v=>val(v).replaceAll("_"," ")]]:[])];
}
function render(d) {
 const root=$("results");root.replaceChildren();const cols=columns(d.kind);
 if(d.rows.length){
   const t=element("table"),head=element("thead"),hr=element("tr");
   cols.forEach(([label])=>{const h=element("th",label);h.scope="col";hr.append(h);});head.append(hr);t.append(head);
   const body=element("tbody");
   d.rows.forEach(r=>{const tr=element("tr");cols.forEach(([,key,format])=>{const td=element("td");if(key==="source_url")td.append(sourceLink(r));else td.textContent=format(displayValue(r,key));tr.append(td);});body.append(tr);});t.append(body);root.append(t);
 }else root.append(element("p","No matching admitted rows in available partitions. Missing data is not zero."));
 const c=d.coverage;
 $("coverage").textContent=(d.release_scope?"Initial bounded slice: "+d.release_scope.filer_name+" · one complete accession / "+count(d.release_scope.calendar_accessions_known)+" known calendar filings; no full CIK partition coverage":"Verified CIK partitions "+d.partitions_available+" / "+d.partitions_required)+
   " · archived "+count(c.archived)+" / "+count(c.archive_inventory)+" · parsed/notices "+count(c.filings)+
   " · unattempted "+count(c.unattempted_archived)+" · source holds "+count(c.held_error_accessions)+
   " · annual-gate excluded proposals "+count(c.annual_gate_excluded_proposals)+
   ". These are scoped processing counts, not issuer voting coverage.";
 $("status").textContent=count(d.total_observed_rows)+" observed matching rows · report period "+d.report_period+(d.kind==="filings"?" (unknown reporting periods shown, not inferred)":"")+(d.security_id?" · exact CUSIP "+securityLabel(d.security_id)+" · "+sourceIdentityStatus(d.security_id):"")+(d.reporting_investor_id?" · reporting "+d.reporting_investor_id:"")+(d.topic?" · category "+d.topic:"");
 $("pages").textContent=d.rows.length?"Rows "+count(d.offset+1)+"–"+count(d.offset+d.rows.length):"No rows";
 if(d.next_offset==null&&d.offset+d.rows.length<d.total_observed_rows)$("pages").textContent+=" · Pagination bound reached; narrow the scope." ;
 $("prev").disabled=d.offset===0;$("next").disabled=d.next_offset==null;$("csv").disabled=!d.rows.length;$("full-csv").disabled=!d.rows.length||d.total_observed_rows>10000;
 $("full-csv").title=d.total_observed_rows>10000?"Narrow filters to 10,000 or fewer rows, or export page.":"Export all observed filtered rows with coverage metadata";
 $("result-title").textContent=[...$("kind").options].find(o=>o.value===d.kind)?.textContent||d.kind;
 current=d;
}
function capture(){
 const kind=$("kind").value,security=$("security").value.trim().toUpperCase().replace(/^CUSIP:/,""),
 investor=$("investor").value.trim().replace(/^cik:/i,""),topic=$("topic").value.trim();
 const p=new URLSearchParams({kind,period:$("period").value,limit:"100",offset:"0"});
 if(security&&kind!=="investor"&&kind!=="filings")p.set("security","cusip:"+security);
 if(investor)p.set("investor","cik:"+investor.padStart(10,"0"));
 if(topic&&(kind==="topic"||kind==="proposals"))p.set("topic",topic);
 return p;
}
async function load(offset=0){
 if(!params)return;
 const ticket=++request,p=new URLSearchParams(params);p.set("offset",String(offset));params=p;
 current=null;$("results").replaceChildren();$("pages").textContent="";$("result-title").textContent="Results";
 $("status").textContent="Loading verified voting records…";$("coverage").textContent="Awaiting verified coverage; missing data is not zero.";
 $("prev").disabled=$("next").disabled=$("csv").disabled=$("full-csv").disabled=true;
 try{const d=await queryResult(p);if(ticket!==request)return;assertResultScope(d,p,offset);render(d);
 }catch(e){if(ticket!==request)return;current=null;$("results").replaceChildren();$("pages").textContent="";$("status").textContent=e.message;$("coverage").textContent="No verified result available; missing data is not zero.";}
}
$("kind").addEventListener("change",()=>{const kind=$("kind").value;$("security").disabled=kind==="investor"||kind==="filings";$("topic").disabled=kind!=="topic"&&kind!=="proposals";});
const lookupTimers={};
function renderSecurityMatches(rows){
 const root=$("security-matches");root.replaceChildren();
 const byId=new Map();
 for(const r of rows){if(!byId.has(r.id))byId.set(r.id,new Set());byId.get(r.id).add(r.label);}
 if(!byId.size){root.append(element("p","No matching as-filed name in this lookup."));return;}
 if(byId.size>1)root.append(element("p","Multiple distinct CUSIPs in these name-prefix results. Labels may conflict; choose one exact identifier. No cross-ID rollup."));
 else root.append(element("p","As-filed name results; select an exact CUSIP. Results are bounded and are not an issuer-master mapping."));
 for(const [key,labels] of byId){
  const b=element("button",securityLabel(key)+" · "+[...labels].join(" / "));
  b.type="button";b.dataset.securityId=key;b.title=sourceIdentityStatus(key);
  b.addEventListener("click",()=>{$("security").value=securityLabel(key);root.replaceChildren(element("p",securityLabel(key)+" · "+sourceIdentityStatus(key)));});
  const item=element("div");item.append(b,element("small",sourceIdentityStatus(key)));root.append(item);
 }
}

for(const [id,kind] of [["security","security"],["investor","investor"],["topic","topic"]]){
  let generation=0;
  $(id).addEventListener("input",()=>{
    clearTimeout(lookupTimers[id]);const q=$(id).value.trim(),ticket=++generation;
    if(kind==="security")$("security-matches").replaceChildren();
    if(q.length<2||q.length>80){$(id+"-list").replaceChildren();return;}
    lookupTimers[id]=setTimeout(async()=>{
      try {
        const d=await searchResult(kind,q);if(ticket!==generation||$(id).value.trim()!==q)return;
        const opts=d.rows.map(x=>{const o=element("option");o.value=kind==="security"?x.id.replace(/^cusip:/,""):kind==="investor"?x.id.replace(/^cik:/,""):x.id;o.label=kind==="security"?x.label+" · "+securityLabel(x.id):x.label;return o;});
        $(id+"-list").replaceChildren(...opts);if(kind==="security")renderSecurityMatches(d.rows);
      }catch(_){if(ticket===generation&&$(id).value.trim()===q){$(id+"-list").replaceChildren();if(kind==="security")$("security-matches").replaceChildren(element("p","Security name lookup unavailable; use an exact CUSIP if known."));}}
    },250);
  });
}
$("search").addEventListener("submit",event=>{event.preventDefault();params=capture();load();});
$("prev").addEventListener("click",()=>{if(current)load(Math.max(0,current.offset-current.limit));});
$("next").addEventListener("click",()=>{if(current?.next_offset!=null)load(current.next_offset);});
for(const [id,cusip] of [["nvda","67066G104"],["kdp","49271V100"]])$(id).addEventListener("click",()=>{$("kind").value="security";$("security").disabled=false;$("topic").disabled=true;$("security").value=cusip;$("security-matches").replaceChildren();$("investor").value="";params=capture();load();});
$("csv").addEventListener("click",()=>{
 if(!current||$("csv").disabled)return;
 try{
   const d=current,cols=columns(d.kind),ctx={...exportContext(d),_page_offset:d.offset,_page_rows:d.rows.length};
   // Retain the original user-facing column labels for existing customers.
   // Add exact machine-readable row fields, scope and lineage so a detached
   // page cannot appear to be market-wide or silently lose source precision.
   const fields=[...cols.map(c=>c[0]),...Object.keys(ctx),...Object.keys(d.rows[0]),...(Object.hasOwn(d.rows[0],"security_id")?["_security_identity_status"]:[])];
   const records=d.rows.map(r=>({...Object.fromEntries(cols.map(c=>[c[0],c[1]==="security_id"?securityLabel(r[c[1]]):displayValue(r,c[1])])),...ctx,...r,_security_identity_status:sourceIdentityStatus(r.security_id)}));
   saveCSV(writeCSV(fields,records),"npx-voting-page.csv");
 }catch(e){$("status").textContent=e.message;}
});

$("full-csv").addEventListener("click",async()=>{
 if(!current||!params||$("full-csv").disabled)return;
 const d=current,ticket=request,p=new URLSearchParams(params);p.delete("limit");p.delete("offset");
 $("full-csv").disabled=true;
 try {
   const client=await rangeReady;
   // Local loopback uses the same snapshot-checked page sequence as the
   // pinned range client; a new result cannot receive the prior download.
   const reader=client||{query:a=>queryResult(new URLSearchParams(a))};
   const blob=await boundedExport(reader,p,d,()=>ticket===request&&current===d);
   if(ticket===request&&current===d)saveCSV(blob,"npx-filtered.csv");
 }catch(e){if(ticket===request&&current===d)$("status").textContent=e.message;}
 finally{if(ticket===request&&current===d)$("full-csv").disabled=!d.rows.length||d.total_observed_rows>10000;}
});

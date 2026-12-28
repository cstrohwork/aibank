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
async function boundedExport(client,p){
 const {ScopeLimit}=await import("./range-client.mjs");
 const args=Object.fromEntries(p);let offset=0,total=null,lines=[],fields=null,bytes=0,pageSize=1000,whole=null;
 // Compress the complete eligible export into as few contiguous verified
 // origin reads as possible. If the strict whole-query size limit is hit,
 // retain the previous bounded paged path (scope limit only, never failure
 // of source, authentication, hash or transport).
 if(typeof client.exportRows==="function"){
   try{whole=await client.exportRows(args);}
   catch(e){if(!(e instanceof ScopeLimit))throw e;}
   if(whole&&(whole.offset!==0||whole.next_offset!==null||whole.rows.length!==whole.total_observed_rows))throw Error("Complete export result mismatch");
 }
 for(;;){
   let d;
   if(whole){d=whole;whole=null;}
   else try{d=await client.query({...args,offset,limit:pageSize});}
   catch(e){
     if(!(e instanceof ScopeLimit)||pageSize!==1000)throw e;
     pageSize=500;d=await client.query({...args,offset,limit:pageSize});
   }
   assertExactSecurity(d,args.security);
   if(total===null)total=d.total_observed_rows;
   if(total!==d.total_observed_rows||!total||total>10000)throw Error("Filtered export must include 1–10,000 observed rows in a pinned generation.");
   const ctx={_report_period:d.report_period,_partitions_available:d.partitions_available,_partitions_required:d.partitions_required,
     _processing_coverage_complete:d.processing_coverage_complete,_held_error_accessions:d.coverage.held_error_accessions,
     _annual_gate_excluded_proposals:d.coverage.annual_gate_excluded_proposals,
     _source_commit:client.index.source_commit,_archive_commit:client.index.archive_commit,_scope:d.scope,_security_filter:args.security||""};
   if(fields===null){fields=[...Object.keys(ctx),...Object.keys(d.rows[0]),...(Object.hasOwn(d.rows[0],"security_id")?["_security_identity_status"]:[])];lines.push(fields.map(safeCSV).join(","));}
   for(const row of d.rows){const values={...ctx,...row,_security_identity_status:sourceIdentityStatus(row.security_id)},line=fields.map(k=>safeCSV(values[k])).join(",");
     bytes+=new TextEncoder().encode(line).length+2;if(bytes>24000000)throw Error("Filtered export exceeds bounded size; narrow the scope.");lines.push(line);}
   if(d.next_offset==null)break;offset=d.next_offset;
 }
 if(lines.length!==total+1)throw Error("Export row count mismatch");
 return new Blob([lines.join("\r\n")],{type:"text/csv;charset=utf-8"});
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
 $("status").textContent=count(d.total_observed_rows)+" observed matching rows · report period "+d.report_period+(d.kind==="filings"?" (unknown reporting periods shown, not inferred)":"")+(d.security_id?" · exact CUSIP "+securityLabel(d.security_id)+" · "+sourceIdentityStatus(d.security_id):"");
 $("pages").textContent=d.rows.length?"Rows "+count(d.offset+1)+"–"+count(d.offset+d.rows.length):"No rows";
 if(d.next_offset==null&&d.offset+d.rows.length<d.total_observed_rows)$("pages").textContent+=" · Pagination bound reached; narrow the scope." ;
 $("prev").disabled=d.offset===0;$("next").disabled=d.next_offset==null;$("csv").disabled=!d.rows.length;$("full-csv").disabled=!d.rows.length||d.total_observed_rows>10000;
 $("full-csv").title=d.total_observed_rows>10000?"Narrow filters to 10,000 or fewer rows, or export page.":"Export all observed filtered rows with coverage metadata";
 $("result-title").textContent=$("kind").selectedOptions[0].textContent;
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
 const ticket=++request;params.set("offset",String(offset));$("status").textContent="Loading verified voting records…";
 $("prev").disabled=$("next").disabled=$("csv").disabled=$("full-csv").disabled=true;
 try{const d=await queryResult(params);if(ticket!==request)return;assertExactSecurity(d,params.get("security"));render(d);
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
 if(!current)return;const cols=columns(current.kind);
 const escape=v=>{let s=v==null?"":String(v);if(/^[\t\r\n]/.test(s)||/^[=+@-]/.test(s.trimStart()))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
 const csv=[cols.map(c=>escape(c[0])).join(","),...current.rows.map(r=>cols.map(c=>escape(c[1]==="security_id"?securityLabel(r[c[1]]):displayValue(r,c[1]))).join(","))].join("\r\n");
 const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));const a=element("a");a.href=url;a.download="npx-voting-page.csv";a.click();URL.revokeObjectURL(url);
});

$("full-csv").addEventListener("click",async()=>{
 if(!current||!params)return;
 const p=new URLSearchParams(params);p.delete("limit");p.delete("offset");
 $("full-csv").disabled=true;
 try {
   const client=await rangeReady;let blob;
   if(client)blob=await boundedExport(client,p);
   else {const r=await fetch("/api/npx/v1/export.csv?"+p.toString(),{credentials:"same-origin"});
     if(!r.ok){const d=await r.json();throw Error(d.error||"Filtered export unavailable");}blob=await r.blob();}
   const url=URL.createObjectURL(blob);const a=element("a");a.href=url;a.download="npx-filtered.csv";a.click();URL.revokeObjectURL(url);
 }catch(e){$("status").textContent=e.message;}
 finally{$("full-csv").disabled=!current||current.total_observed_rows>10000;}
});

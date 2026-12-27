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
let current=null,params=null,request=0;
const common=[["Issuer","issuer_name",val],["Reporting investor","filer_name",val],["Report type","report_type",val]];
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
 return [...(kind==="investor"?common.slice(1):common),...(kind==="topic"?[["Category","category",val]]:[]),...metrics,
   ...(kind==="activism"?[["Historical signal","signal_status",v=>val(v).replaceAll("_"," ")],["Risk status","activism_risk_status",v=>val(v).replaceAll("_"," ")]]:[])];
}
function render(d) {
 const root=$("results");root.replaceChildren();const cols=columns(d.kind);
 if(d.rows.length){
   const t=element("table"),head=element("thead"),hr=element("tr");
   cols.forEach(([label])=>{const h=element("th",label);h.scope="col";hr.append(h);});head.append(hr);t.append(head);
   const body=element("tbody");
   d.rows.forEach(r=>{const tr=element("tr");cols.forEach(([,key,format])=>{const td=element("td");if(key==="source_url")td.append(sourceLink(r));else td.textContent=format(r[key]);tr.append(td);});body.append(tr);});t.append(body);root.append(t);
 }else root.append(element("p","No matching admitted rows in available partitions. Missing data is not zero."));
 const c=d.coverage;
 $("coverage").textContent="Verified CIK partitions "+d.partitions_available+" / "+d.partitions_required+
   " · archived "+count(c.archived)+" / "+count(c.archive_inventory)+" · parsed/notices "+count(c.filings)+
   " · unattempted "+count(c.unattempted_archived)+" · source holds "+count(c.held_error_accessions)+
   " · annual-gate excluded proposals "+count(c.annual_gate_excluded_proposals)+
   ". These are scoped processing counts, not issuer voting coverage.";
 $("status").textContent=count(d.total_observed_rows)+" observed matching rows · report period "+d.report_period+(d.kind==="filings"?" (unknown reporting periods shown, not inferred)":"");
 $("pages").textContent=d.rows.length?"Rows "+count(d.offset+1)+"–"+count(d.offset+d.rows.length):"No rows";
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
 try{const response=await fetch("/api/npx/v1/query?"+params.toString(),{credentials:"same-origin"});
   if(!response.ok)throw Error("Query unavailable. Check the reporting period, CUSIP, CIK or category and verified data access.");
   const d=await response.json();if(ticket!==request)return;render(d);
 }catch(e){if(ticket!==request)return;current=null;$("results").replaceChildren();$("pages").textContent="";$("status").textContent=e.message;$("coverage").textContent="No verified result available; missing data is not zero.";}
}
$("kind").addEventListener("change",()=>{const kind=$("kind").value;$("security").disabled=kind==="investor"||kind==="filings";$("topic").disabled=kind!=="topic"&&kind!=="proposals";});
const lookupTimers={};
for(const [id,kind] of [["security","security"],["investor","investor"],["topic","topic"]]){
  let generation=0;
  $(id).addEventListener("input",()=>{
    clearTimeout(lookupTimers[id]);const q=$(id).value.trim(),ticket=++generation;
    if(q.length<2||q.length>80){$(id+"-list").replaceChildren();return;}
    lookupTimers[id]=setTimeout(async()=>{
      try {
        const r=await fetch("/api/npx/v1/search?"+new URLSearchParams({kind,q,limit:"20"}),{credentials:"same-origin"});
        if(!r.ok||ticket!==generation)return;
        const d=await r.json();if(ticket!==generation)return;
        const opts=d.rows.map(x=>{const o=element("option");o.value=kind==="security"?x.id.replace(/^cusip:/,""):kind==="investor"?x.id.replace(/^cik:/,""):x.id;o.label=x.label;return o;});
        $(id+"-list").replaceChildren(...opts);
      }catch(_){if(ticket===generation)$(id+"-list").replaceChildren();}
    },250);
  });
}
$("search").addEventListener("submit",event=>{event.preventDefault();params=capture();load();});
$("prev").addEventListener("click",()=>{if(current)load(Math.max(0,current.offset-current.limit));});
$("next").addEventListener("click",()=>{if(current?.next_offset!=null)load(current.next_offset);});
for(const [id,cusip] of [["nvda","67066G104"],["kdp","49271V100"]])$(id).addEventListener("click",()=>{$("kind").value="security";$("security").disabled=false;$("topic").disabled=true;$("security").value=cusip;$("investor").value="";params=capture();load();});
$("csv").addEventListener("click",()=>{
 if(!current)return;const cols=columns(current.kind);
 const escape=v=>{let s=v==null?"":String(v);if(/^[\t\r\n]/.test(s)||/^[=+@-]/.test(s.trimStart()))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
 const csv=[cols.map(c=>escape(c[0])).join(","),...current.rows.map(r=>cols.map(c=>escape(r[c[1]])).join(","))].join("\r\n");
 const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));const a=element("a");a.href=url;a.download="npx-voting-page.csv";a.click();URL.revokeObjectURL(url);
});

$("full-csv").addEventListener("click",async()=>{
 if(!current||!params)return;
 const p=new URLSearchParams(params);p.delete("limit");p.delete("offset");
 $("full-csv").disabled=true;
 try {
   const r=await fetch("/api/npx/v1/export.csv?"+p.toString(),{credentials:"same-origin"});
   if(!r.ok){const d=await r.json();throw Error(d.error||"Filtered export unavailable");}
   const url=URL.createObjectURL(await r.blob());const a=element("a");a.href=url;a.download="npx-filtered.csv";a.click();URL.revokeObjectURL(url);
 }catch(e){$("status").textContent=e.message;}
 finally{$("full-csv").disabled=!current||current.total_observed_rows>10000;}
});

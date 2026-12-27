/* Render only the scoped, database-generated annual governance export. */
"use strict";
const get = id => document.getElementById(id);
const pct = x => x == null ? "Unavailable" : (100*x).toFixed(1)+"%";
const qty = x => x == null ? "Unavailable" : Number(x).toLocaleString("en-US",{maximumFractionDigits:2});
const node = (tag, text) => { const n=document.createElement(tag); if(text!=null)n.textContent=text; return n; };
const mode=document.body.dataset.mode;
function sourceLink(url,label) {
  try { const u=new URL(url); if(u.protocol==="https:" && u.hostname==="www.sec.gov") {
    const a=node("a",label); a.href=u.href; a.target="_blank"; a.rel="noopener noreferrer"; return a;
  }} catch (_) { /* preserve non-link text */ }
  return node("span",label);
}
function table(id, headers, rows) {
  const root=get(id); if(!root)return; root.replaceChildren();
  if(!rows.length){root.append(node("p","No admitted records match this selection."));return;}
  const t=node("table"), head=node("thead"), hr=node("tr");
  headers.forEach(h=>{const th=node("th",h);th.scope="col";hr.append(th);});head.append(hr);t.append(head);
  const body=node("tbody");
  rows.forEach(row=>{const tr=node("tr"); row.forEach(val=>{const td=node("td");
    if(val instanceof Node)td.append(val);else td.textContent=val==null?"Unavailable":String(val);tr.append(td);
  });body.append(tr);});t.append(body);root.append(t);
}
function options(id,values,allLabel) {
  const el=get(id);if(!el)return;el.replaceChildren();
  if(allLabel){const op=node("option",allLabel);op.value="";el.append(op);}
  values.forEach(([key,label])=>{const op=node("option",label);op.value=key;el.append(op);});
}
function setup(d) {
  if(d.schema_version!==1 || !Array.isArray(d.proposals) || !Array.isArray(d.sources))throw Error("Unsupported export");
  const names=new Map(d.proposals.map(r=>[r.security_id,r.issuer_name]));
  const filers=new Map(d.investors.map(r=>[r.reporting_investor_id,r.filer_name]));
  options("security",[...names].sort((a,b)=>a[1].localeCompare(b[1])),"All pilot securities");
  options("investor",[...filers],"All selected reporting investors");
  const categories=[...new Set(d.topics.map(r=>r.category))].sort();
  options("topic",categories.map(x=>[x,x]),"All reported topics");
  const metrics=["Against proposal","Against management","Management alignment","Management coverage","Reconciled / reported proposals","Management-covered proposals","Known alignment share opportunities"];
  const rateCells=r=>[pct(r.against_proposal_rate),pct(r.against_management_rate),pct(r.management_alignment_rate),pct(r.management_alignment_coverage),
    r.reconciled_cast_proposals+" / "+r.reported_proposals,r.management_covered_proposals,qty(r.management_alignment_denominator)];
  const signal={"historical_dissent_observed":"Historical dissent observed","no_dissent_in_covered_votes":"No dissent in covered votes","management_alignment_unavailable":"Management alignment unavailable"};
  function render() {
    const s=get("security").value,i=get("investor").value,c=get("topic")?.value;
    const match=r=>(!s||r.security_id===s)&&(!i||r.reporting_investor_id===i);
    const records=(mode==="activism"?d.activism:c?d.topics.filter(r=>r.category===c):d.security).filter(match);
    const h=["Security","Reporting investor",...metrics];
    if(mode==="activism")h.push("Historical signal","Risk status");
    table("summary",h,records.map(r=>[names.get(r.security_id)||r.security_id,r.filer_name,...rateCells(r),
      ...(mode==="activism"?[signal[r.signal_status]||"Unavailable",r.activism_risk_status==="not_scored"?"Not scored":"Unavailable"]:[])]));
    table("investor-summary",["Reporting investor",...metrics],
      d.investors.filter(r=>!i||r.reporting_investor_id===i).map(r=>[r.filer_name,...rateCells(r)]));
    // Row-level topic membership is explicit in the export, never guessed from text.
    const proposalRows=d.proposals.filter(r=>match(r)&&(!c||r.categories.includes(c)));
    table("proposals",["Security","Reporting investor","Meeting date","Proposal","Against proposal","Against management","Management alignment","Exact voted shares","Reconciliation","SEC filing"],
      proposalRows.map(r=>[r.issuer_name,r.filer_name,r.meeting_date,r.description,pct(r.against_proposal_rate),
        pct(r.against_management_rate),pct(r.management_alignment_rate),r.exact_trusted_voted,r.reconciliation_status,
        sourceLink(r.source_url,r.accession+" · row "+r.ordinal)]));
    get("status").textContent="N-PX report period ended "+d.report_period+" · "+proposalRows.length+" matching reported proposal(s)";
  }
  d.sources.forEach(r=>{const li=node("li");li.append(sourceLink(r.source_url,r.filer_name+" — "+r.accession+" (filed "+r.filing_date+")"));get("sources").append(li);});
  ["security","investor","topic"].forEach(id=>get(id)?.addEventListener("change",render));render();
}
fetch(document.body.dataset.source,{credentials:"same-origin"}).then(r=>{if(!r.ok)throw Error("Evidence unavailable");return r.json();}).then(setup).catch(()=>{
  get("status").textContent="Verified voting data unavailable. No rates or risk signal are displayed.";
  ["summary","investor-summary","proposals","sources"].forEach(id=>get(id)?.replaceChildren());
});

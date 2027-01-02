(()=>{"use strict";
const $=id=>document.getElementById(id), root=$("financialView"), tabs=$("financialTabs");
const groups={"Income Statement":["revenue","operating_income","net_income","eps_diluted"],"Balance Sheet":["assets","liabilities","equity","shares_outstanding"],"Cash Flow":["operating_cash_flow","capital_expenditure"],"Financial Summary":[],"Estimates":[]};
let data,company,pilotRecord,tab="Financial Summary",serial=0,mode="Normalized",period="annual",renderSerial=0;
const node=(tag,t)=>{const e=document.createElement(tag);if(t!==undefined)e.textContent=t;return e};
const label=k=>{if(k==="net_income"||k==="net_margin"){const legacy=projection&&projection.views?.[period]?.normalized?.net_income_scope!=="parent_attributable_only";return (k==="net_income"?"Net income":"Net margin")+(legacy?" (legacy scope; check source)":" (parent attributable)")}return k.replaceAll("_"," ").replace(/^./,x=>x.toUpperCase())};
const fmt=f=>!f||!Number.isFinite(f.val)?"—":f.unit==="USD/shares"?"$"+f.val.toFixed(2):new Intl.NumberFormat("en-US",{maximumFractionDigits:2,notation:"compact"}).format(f.val)+" "+f.unit;
const annual=f=>!!(f&&f.start&&Number.isFinite(f.val)&&((Date.parse(f.end)-Date.parse(f.start))/86400000)>=330&&((Date.parse(f.end)-Date.parse(f.start))/86400000)<=385);
const validFact=(k,f)=>f&&typeof f==="object"&&(k!=="net_income"||(f.taxonomy==="us-gaap"&&f.tag==="NetIncomeLoss"));
const facts=k=>{const values=company?.history?.[k];return Array.isArray(values)?values.filter(f=>validFact(k,f)):[]};
const qfacts=k=>{const cached=pilotRecord?.quarterly_history?.history?.[k];const usable=Array.isArray(cached)?cached.filter(f=>validFact(k,f)&&Number.isFinite(f.val)):[];const merged=new Map();for(const f of [...facts(k),...usable]){if(!Number.isFinite(f.val))continue;const key=JSON.stringify([f.start??null,f.end,f.unit,f.taxonomy,f.tag,f.accn,f.filed]);merged.set(key,f)}return [...merged.values()]};
function filing(f){const a=node("a",f.form+" · "+f.filed);if(/^\d{10}-\d{2}-\d{6}$/.test(f.accn)){a.href="https://www.sec.gov/Archives/edgar/data/"+Number(company.cik)+"/"+f.accn.replaceAll("-","")+"/"+f.accn+"-index.htm";a.target="_blank";a.rel="noopener"}return a}
function statementReports(xml,kind){const doc=new DOMParser().parseFromString(xml,"application/xml");if(doc.querySelector("parsererror"))throw Error("Invalid FilingSummary XML");const patterns={"Income Statement":/statements? of (?:operations|income|earnings|loss|profit)/i,"Balance Sheet":/balance sheets?|statements? of financial position/i,"Cash Flow":/statements? of cash flows/i};return [...doc.querySelectorAll("Report")].filter(r=>r.querySelector("MenuCategory")?.textContent.trim()==="Statements").map(r=>({name:r.querySelector("ShortName")?.textContent.trim(),file:r.querySelector("HtmlFileName")?.textContent.trim()})).filter(r=>r.name&&patterns[kind]?.test(r.name)&&/^R\d+\.htm$/i.test(r.file||""))}
function note(t){root.append(node("p",t))}
function table(keys){const t=node("table"), head=node("tr"), dates=[...new Set(facts("revenue").filter(annual).map(f=>f.end))].sort().reverse().slice(0,5);head.append(node("th","Metric / unit"),...dates.map(d=>node("th",d)));t.append(head);for(const k of keys){const tr=node("tr"),cell=node("td"),details=node("details"),sum=node("summary",label(k));details.append(sum);for(const f of facts(k).slice(-8).reverse()){const p=node("p",f.end+" · "+f.taxonomy+":"+f.tag+" · ");p.append(filing(f));details.append(p)}cell.append(details);tr.append(cell);for(const d of dates){const f=facts(k).filter(f=>f.end===d&&Number.isFinite(f.val)&&(["assets","liabilities","equity","shares_outstanding"].includes(k)?!f.start:annual(f))).sort((a,b)=>String(b.filed).localeCompare(String(a.filed)))[0];const td=node("td",fmt(f));if(f){td.append(node("div",f.taxonomy+":"+f.tag),filing(f))}tr.append(td)}t.append(tr)}root.append(t)}
function quarterly(keys){const quarter=f=>f.start&&Number.isFinite(f.val)&&((Date.parse(f.end)-Date.parse(f.start))/86400000)>=75&&((Date.parse(f.end)-Date.parse(f.start))/86400000)<=105;const dates=[...new Set(qfacts("revenue").filter(quarter).map(f=>f.end))].sort().reverse().slice(0,8);note("Discrete reported quarters only; no YTD subtraction or inferred fourth quarter. Balance sheet values are point-in-time. Missing facts remain blank.");if(pilotRecord?.quarterly_history?.retrieved_at)note("Quarterly source cache retrieved "+pilotRecord.quarterly_history.retrieved_at);if(!dates.length){note("No discrete quarterly revenue facts available.");return}const t=node("table"),h=node("tr");h.append(node("th","Metric / unit"),...dates.map(d=>node("th",d)));t.append(h);for(const k of keys){const tr=node("tr");tr.append(node("th",label(k)));for(const d of dates){const f=qfacts(k).filter(f=>f.end===d&&Number.isFinite(f.val)&&(["assets","liabilities","equity","shares_outstanding"].includes(k)?!f.start:quarter(f))).sort((a,b)=>String(b.filed).localeCompare(String(a.filed)))[0];const td=node("td",fmt(f));if(f){td.append(node("div",f.taxonomy+":"+f.tag),filing(f))}tr.append(td)}t.append(tr)}root.append(t)}
function summary(){const grid=node("div");grid.className="grid";for(const k of ["revenue","net_income","eps_diluted","assets","operating_cash_flow","dividends_per_share"]){const f=facts(k).filter(f=>Number.isFinite(f.val)&&(k==="assets"?!f.start:annual(f))).sort((a,b)=>String(b.end).localeCompare(String(a.end))||String(b.filed).localeCompare(String(a.filed)))[0];const card=node("div");card.className="card";card.append(node("div",label(k)),node("h3",fmt(f)),node("small",f?.end||"Unavailable"));grid.append(card)}root.append(grid);for(const k of ["revenue","net_income"]){root.append(node("h3",label(k)+" — annual history"));const fs=distinctAnnual(facts(k)).slice(-5),max=Math.max(1,...fs.map(f=>Math.abs(f.val)));for(const f of fs){const row=node("div");row.className="chartrow";const track=node("div"),bar=node("div");track.style.background="#e5edf4";bar.style.cssText="height:12px;background:"+(f.val<0?"#b34b4b":"#2376a8")+";width:"+Math.abs(f.val)/max*100+"%";track.append(bar);row.append(node("span",f.end),track,node("span",fmt(f)));root.append(row)}}}
function distinctAnnual(fs){const byEnd=new Map();for(const f of fs){if(!annual(f)||!Number.isFinite(f.val)||f.unit!=="USD")continue;const prior=byEnd.get(f.end);if(!prior||String(f.filed)>String(prior.filed))byEnd.set(f.end,f)}return [...byEnd.values()].sort((a,b)=>a.end.localeCompare(b.end))}
function estimates(){
  note("Capital Signal model-generated annual scenarios; not management guidance or analyst consensus. Verified company guidance and consensus are currently unavailable in this dataset.");
  const rev=distinctAnnual(facts("revenue")),last=rev.at(-1),prev=rev.at(-2),ni=distinctAnnual(facts("net_income")).find(f=>f.end===last?.end);
  if(!last||!prev||!ni||last.val<=0||prev.val<=0){note("Insufficient comparable annual data.");return}
  const eps=facts("eps_diluted").filter(f=>f.end===last.end&&annual(f)&&f.unit==="USD/shares"&&Number.isFinite(f.val)).sort((a,b)=>String(b.filed).localeCompare(String(a.filed)))[0];
  const impliedShares=eps&&eps.val!==0&&Number.isFinite(ni.val/eps.val)&&ni.val/eps.val>0?ni.val/eps.val:null;
  const defaults=[Math.max(-30,Math.min(30,(last.val/prev.val-1)*100)),ni.val/last.val*100,0,5];
  note("Historical baseline: "+last.end+"; EPS uses implied diluted shares (net income / reported diluted EPS), not reported share count. Model assumptions are editable. No guidance adjustment or calibrated confidence interval.");
  const controls=node("div");controls.className="forecast-inputs";const fields=[];
  for(const [i,title,min,max] of [[0,"Annual revenue growth %",-90,100],[1,"Net margin %",-100,100],[2,"Annual share-count change %",-20,30],[3,"Scenario growth spread (pp)",0,30],[4,"Reference share price (optional USD)",0,1000000]]){
    const l=node("label",title),input=node("input");input.type="number";input.step="0.1";input.min=String(min);input.max=String(max);input.value=i===4?"":String(Number(defaults[i].toFixed(2)));l.append(input);controls.append(l);fields.push(input)
  }
  root.append(controls);const reset=node("button","Reset historical assumptions");root.append(reset);const output=node("div");root.append(output);
  function calculate(){output.replaceChildren();const n=fields.map((f,i)=>f.value.trim()===""?null:Number(f.value));if(n.slice(0,4).some((v,i)=>v===null||!Number.isFinite(v)||v<Number(fields[i].min)||v>Number(fields[i].max))||(n[4]!==null&&(!Number.isFinite(n[4])||n[4]<=0||n[4]>1000000))){output.append(node("p","Enter assumptions within the displayed ranges; reference price must be positive or blank."));return}
    const [growth,margin,shareChange,spread,price]=n;const t=node("table"),h=node("tr");for(const x of ["Fiscal year","Scenario","Revenue USD","Net income USD","Modeled diluted EPS USD/share","P/E at user reference price"])h.append(node("th",x));t.append(h);
    const chart=node("div");chart.append(node("h3","Base-case modeled EPS by fiscal year"));const points=[];
    for(let y=1;y<=5;y++)for(const [scenario,delta] of [["Bear",-spread],["Base",0],["Bull",spread]]){
      const yr=Number(last.end.slice(0,4))+y,g=Math.max(-99,growth+delta),v=last.val*(1+g/100)**y,net=v*margin/100,shares=impliedShares?impliedShares*(1+shareChange/100)**y:null,e=shares?net/shares:null;const tr=node("tr");
      for(const x of [yr,scenario,fmt({val:v,unit:"USD"}),fmt({val:net,unit:"USD"}),e===null?"—":fmt({val:e,unit:"USD/shares"}),price&&Number.isFinite(e)&&e>0&&Number.isFinite(price/e)?(price/e).toFixed(1)+"x":"—"])tr.append(node("td",x));t.append(tr);
      if(scenario==="Base"&&Number.isFinite(e))points.push({yr,e});
    }
    output.append(t);if(points.length){const max=Math.max(.01,...points.map(p=>Math.abs(p.e)));for(const p of points){const row=node("div");row.className="chartrow";const track=node("div"),bar=node("div");track.style.background="#e5edf4";bar.style.cssText="height:12px;background:"+(p.e<0?"#b34b4b":"#2376a8")+";width:"+Math.abs(p.e)/max*100+"%";track.append(bar);row.append(node("span",String(p.yr)),track,node("span",fmt({val:p.e,unit:"USD/shares"})));chart.append(row)}output.append(chart)}
    csvExport(t,company.cik+"-modeled-forecasts.csv",output,"Export forecasts CSV");
  }
  for(const input of fields)input.addEventListener("input",calculate);reset.onclick=()=>{fields.forEach((f,i)=>f.value=i===4?"":String(Number(defaults[i].toFixed(2))));calculate()};calculate();root.append(filing(last));
}
function csvExport(table,filename,target=root,buttonLabel="Export CSV"){const button=node("button",buttonLabel);button.onclick=()=>{const quote=v=>{let x=String(v);if(/^[=+@\t\r]/.test(x)||(/^-/ .test(x)&&!/^-?\d+(?:\.\d+)?$/.test(x)))x="'"+x;return '"'+x.replaceAll('"','""')+'"'};const csv=[...table.rows].map(row=>[...row.cells].map(cell=>quote(cell.textContent)).join(",")).join("\r\n");const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));const a=node("a");a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};target.append(button)}
async function filedView(token,issuer,kind,selectedPeriod){
  const loading=node("p","Loading stored SEC statement presentation…");root.append(loading);
  const keys={"Income Statement":"income_statement","Balance Sheet":"balance_sheet","Cash Flow":"cash_flow"};
  const key=keys[kind];
  try{
    const response=await fetch("../data/fundamentals/filed_statements/"+issuer+".json",{cache:"no-store"});
    if(!response.ok)throw Error("SEC statement cache is not available (HTTP "+response.status+")");
    const record=await response.json();
    if(token!==renderSerial||issuer!==company?.cik)return;
    if(record.cik!==issuer||record.schema_version!==1)throw Error("Statement cache identity or schema mismatch");
    const entry=record.periods?.[selectedPeriod],report=entry?.statements?.[key];
    if(!report||!Array.isArray(report.rows)||!report.rows.some(row=>Array.isArray(row)&&row.some(cell=>cell&&typeof cell.text==="string"&&cell.text.trim())))throw Error("No validated "+selectedPeriod+" "+kind.toLowerCase()+" available");
    const url=new URL(report.source_url);
    const base="/Archives/edgar/data/"+Number(issuer)+"/"+String(entry.accession).replaceAll("-","")+"/";
    if(url.protocol!=="https:"||url.hostname!=="www.sec.gov"||!url.pathname.startsWith(base)||!/^R\d+\.html?$/i.test(url.pathname.slice(base.length)))throw Error("Invalid SEC source reference");
    loading.remove();
    root.append(node("h3",report.title),node("p",entry.form+" · Period end "+entry.period_end+" · Filed "+entry.filed+" · Retrieved "+(report.retrieved_at||record.retrieved_at)));
    const a=node("a","SEC-rendered statement (source)");a.href=url.href;a.target="_blank";a.rel="noopener";root.append(a);
    if(record.requested_periods?.[selectedPeriod]?.accession!==entry.accession)note("Latest requested filing not fully collected; this is the last stored filing.");
    if(record.errors?.length)note("Some source reports were unavailable at the last collection attempt. Coverage is partial.");
    note("SEC-rendered XBRL statement presentation. Original labels, display units, period headers and values are retained; quarterly cash flows may be year-to-date as filed.");
    const t=node("table");t.className="filed-report";
    for(const row of report.rows){if(!Array.isArray(row))continue;const tr=node("tr");for(const cell of row){if(!cell||typeof cell!=="object")continue;const td=node(cell.header?"th":"td",String(cell.text??""));td.colSpan=Math.max(1,Math.min(30,Number(cell.colspan)||1));td.rowSpan=Math.max(1,Math.min(30,Number(cell.rowspan)||1));if(tr.cells.length===0&&cell.indent)td.style.paddingLeft=(12+Math.min(80,Math.max(0,Number(cell.indent)||0)))+"px";tr.append(td)}t.append(tr)}
    root.append(t);csvExport(t,issuer+"-"+key+"-"+selectedPeriod+".csv");
  }catch(e){if(token!==renderSerial)return;loading.textContent=e.message+"; original filing links remain available.";const seen=new Set();for(const f of groups[kind].flatMap(k=>facts(k)).filter(f=>/^\d{10}-\d{2}-\d{6}$/.test(f.accn)&&(selectedPeriod==="annual"?/^10-K(\/A)?$/:/^10-Q(\/A)?$/).test(f.form||"")).sort((a,b)=>String(b.filed).localeCompare(String(a.filed)))){if(seen.has(f.accn))continue;seen.add(f.accn);const p=node("p");p.append(filing(f));root.append(p);if(seen.size>=3)break}}
}

/* Optional release-staged projection. An absent manifest preserves the legacy
   workspace. A corrupt or mismatched bundle is never displayed as verified. */
let projection=null,projectionError="",legacyAvailable=false,searchScope="",activeManifest=null,manifestResolved=false;
const projectionBase="../data/fundamentals/read_projection/";
const shaPattern=/^[a-f0-9]{64}$/;
// A future compressed release must be explicitly selected by its reviewed manifest.
// Experimental indexes and partially specified transports never activate this path.
function projectionTransport(m){
  const keys=["transport_schema_version","transport_status","transport_publication_status"];
  if(!keys.some(k=>Object.prototype.hasOwnProperty.call(m,k)))return "raw";
  if(m.transport_schema_version===1&&m.transport_status==="verified_gzip"&&m.transport_publication_status==="approved")return "gzip";
  throw Error("Unsupported projection transport manifest");
}
function transportEntryValid(e,transport){
  const keys=["transport_file","transport_bytes","transport_sha256","transport_encoding"];
  if(transport==="raw")return keys.every(k=>!(k in e));
  return e.transport_file===e.file+".gz"&&e.transport_encoding==="gzip"&&shaPattern.test(e.transport_sha256)&&Number.isInteger(e.transport_bytes)&&e.transport_bytes>=1&&e.transport_bytes<=4194304;
}
async function loadVerifiedTransport(response,entry,manifest){
  const {decodeProjectionTransport}=await import("./projection-transport.mjs");
  return (await decodeProjectionTransport(response,entry,manifest)).value;
}
async function projectionManifest(){
  const response=await fetch(projectionBase+"manifest.json",{cache:"no-store"});
  if(response.status===404)return null;
  if(!response.ok)throw Error("Projection manifest HTTP "+response.status);
  const m=await response.json();
  if(m.schema_version!==1||!shaPattern.test(m.generation?.sha256)||!Array.isArray(m.issuers)||m.issuers.length<1||m.issuers.length>12000||m.selected_issuer_count!==m.issuers.length)throw Error("Invalid projection manifest");
  const transport=projectionTransport(m);
  const seen=new Set();
  for(const e of m.issuers){
    if(!e||!/^\d{10}$/.test(e.cik)||seen.has(e.cik)||typeof e.name!=="string"||!(e.ticker===null||typeof e.ticker==="string")||!shaPattern.test(e.sha256)||e.file!==e.cik+"-"+e.sha256+".json"||!Number.isInteger(e.bytes)||e.bytes<1||e.bytes>4194304||!transportEntryValid(e,transport))throw Error("Invalid projection issuer index");
    seen.add(e.cik);
  }
  return m;
}
// Pin the validated index for the entire workspace session. Only the explicitly
// retained raw/absent-manifest paths may use legacy data. A protected gzip
// generation (or a rejected manifest) must never expose unbound model inputs.
function legacyAllowed(){
  return manifestResolved&&(activeManifest===null||projectionTransport(activeManifest)==="raw");
}
async function workspaceIndex(legacy){
  manifestResolved=false;activeManifest=null;
  // Preserve the issuer-index error contract without allowing legacy fallback.
  let m;
  try{m=await projectionManifest()}catch(e){throw Error("Issuer index unavailable: "+(e?.message||String(e)))}
  activeManifest=m;manifestResolved=true;
  const l=legacyAllowed()?(await Promise.allSettled([legacy()]))[0]:{status:"skipped"};
  return [{status:"fulfilled",value:m},l];
}
async function issuerInputs(cik,legacy){
  if(!manifestResolved)throw Error("Projection manifest not validated");
  const p=loadProjection(cik);
  return legacyAllowed()?Promise.allSettled([p,legacy()]):[(await Promise.allSettled([p]))[0],{status:"skipped"}];
}
async function loadProjection(cik){
  const m=manifestResolved?activeManifest:(activeManifest||await projectionManifest());
  if(!m)return null;
  const entries=m.issuers.filter(x=>x.cik===cik);
  if(!entries.length)return null;
  if(entries.length!==1)throw Error("Duplicate projection issuer");
  const e=entries[0];
  if(!shaPattern.test(e.sha256)||e.file!==cik+"-"+e.sha256+".json"||!Number.isInteger(e.bytes)||e.bytes<1||e.bytes>4194304)throw Error("Invalid projection bundle reference");
  const transport=projectionTransport(m);
  if(!transportEntryValid(e,transport))throw Error("Invalid projection transport reference");
  let v;
  if(transport==="gzip"){
    // No raw retry on gzip failure: a different representation must not bypass integrity checks.
    const response=await fetch(projectionBase+e.transport_file);
    if(!response.ok||response.headers.get("content-encoding"))throw Error("Raw gzip HTTP response required");
    const mime=(response.headers.get("content-type")||"").split(";")[0].trim().toLowerCase();
    if(!["application/gzip","application/x-gzip"].includes(mime))throw Error("Raw gzip HTTP MIME required");
    v=await loadVerifiedTransport(response,e,m);
  }else{
    const res=await fetch(projectionBase+e.file);
    if(!res.ok)throw Error("Projection bundle HTTP "+res.status);
    const bytes=await res.arrayBuffer();
    if(bytes.byteLength!==e.bytes)throw Error("Projection bundle length mismatch");
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");
    if(digest!==e.sha256)throw Error("Projection bundle checksum mismatch");
    v=JSON.parse(new TextDecoder().decode(bytes));
  }
  if(v.schema_version!==1||v.issuer?.cik!==cik||v.as_of!==m.as_of||v.generation?.sha256!==m.generation.sha256||v.generation?.source_revision!==m.generation.source_revision)throw Error("Projection identity mismatch");
  for(const frequency of ["annual","quarterly"]){
    const view=v.views?.[frequency];
    if(!view||view.normalized?.cik!==cik||view.normalized.period_type!==frequency||view.normalized.as_of!==m.as_of||view.summary?.cik!==cik||!Array.isArray(view.filed)||!view.filed.every(x=>x.cik===cik&&x.period_type===frequency))throw Error("Projection view mismatch");
  }
  return v;
}
function sourceFact(f){
  return filing({accn:f.accession,form:f.form,filed:f.filed});
}
function secReportLink(report,cik){
  if(!/^\d{10}-\d{2}-\d{6}$/.test(report.accession))throw Error("Invalid SEC accession");
  const url=new URL(report.source_url),prefix="/Archives/edgar/data/"+Number(cik)+"/"+report.accession.replaceAll("-","")+"/";
  if(url.protocol!=="https:"||url.hostname!=="www.sec.gov"||!url.pathname.startsWith(prefix)||!/^R\d+\.html?$/i.test(url.pathname.slice(prefix.length)))throw Error("Invalid SEC statement source");
  const a=node("a","SEC-rendered statement (source)");a.href=url.href;a.target="_blank";a.rel="noopener";return a;
}

const valuationLabels={pe:"Price / earnings",ev_ebitda:"EV / EBITDA",ev_revenue:"EV / revenue"};
function coverage(m){
  if(!m)return;
  const n=v=>Number.isFinite(v)?v.toLocaleString("en-US"):"—", c=m.generation?.counts||{};
  $("publishedIssuers").textContent=n(m.selected_issuer_count);
  const unnamed=m.issuers.filter(e=>!e.name.trim()), unnamedEmpty=unnamed.filter(e=>!(e.coverage?.annual?.available>0)&&!(e.coverage?.quarterly?.available>0)).length;
  $("publishedFacts").textContent=n(c.stored_facts);
  for(const f of ["annual","quarterly"])$(f+"Coverage").textContent=n(m.issuers.filter(e=>e.coverage?.[f]?.available>0).length);
  $("generationBadge").textContent="Published";
  $("projectionStatus").textContent="Generation "+m.generation.sha256.slice(0,12)+" · data cutoff "+m.as_of+" · "+n(c.stored_statements)+" source-rendered statement tables · "+n(c.stored_market_inputs)+" dated market inputs. Annual and quarterly coverage indicate at least one normalized metric, not a complete statement."+(unnamed.length?" "+n(unnamed.length)+" catalog entries lack reported issuer names; "+n(unnamedEmpty)+" of these have no supported normalized annual or quarterly observations. Missing names are explicitly marked; index membership does not establish financial coverage.":"");
  const release=m.database_release; if(release){try{const u=new URL(release.url);if(u.protocol==="https:"&&u.hostname==="github.com"&&u.pathname.startsWith("/cstrohwork/aibank/releases/tag/")&&shaPattern.test(release.sha256)){const a=node("a","Download normalized SQLite database and release manifest");a.href=u.href;a.target="_blank";a.rel="noopener";$("projectionStatus").append(node("br"),a,node("span"," · "+n(release.part_count)+" compressed parts, "+n(release.bytes)+" uncompressed bytes. Website displays issuer read views; the release is the full normalized SQL generation."));}}catch{}}
  const market=m.listed_coverage;
  if(market){
    const total=Number(market.unique_listed_issuers),cached=Number(market.cached_listed_issuers);
    if(Number.isSafeInteger(total)&&total>0&&Number.isSafeInteger(cached)&&cached>=0&&cached<=total){
      const box=$("marketCoverage"),bar=node("progress");bar.max=total;bar.value=cached;bar.setAttribute("aria-label","SEC listed issuer cache coverage");
      box.hidden=false;box.replaceChildren(node("strong",n(cached)+" of "+n(total)+" SEC exchange-listed issuers cached ("+(100*cached/total).toFixed(1)+"%)"),bar,node("p",n(market.normalized_listed_issuers)+" normalized listed issuers · "+n(market.pending_issuers)+" pending · "+n(market.unavailable_listed_issuers)+" unavailable"),node("p","Source directory "+(market.directory_retrieved_at||market.updated_at||"date unavailable")+" · listed issuer count excludes OTC/unspecified exchange. A valid cache does not guarantee normalized facts."));
    }
  }
}
function formatValue(value,unit,metric){
  if(!Number.isFinite(value))return "Unavailable";
  if(unit==="ratio")return /_margin$|liabilities_to_assets$/.test(metric)?(value*100).toFixed(2)+"%":value.toFixed(2)+"x";
  return fmt({val:value,unit});
}
function compactCell(cell,sources){
  if(!Array.isArray(cell)||cell.length<5||!Number.isFinite(cell[0])||!Array.isArray(cell[4]))return null;
  const inputs=cell[4].map(i=>sources[i]).filter(a=>Array.isArray(a)&&a.length>=10).map(a=>({accession:a[0],filed:a[1],form:a[2],taxonomy:a[3],tag:a[4],start_date:a[5],end_date:a[6],value:a[7],unit:a[8],source_url:a[9],filed_label:a[10]}));
  if(inputs.length!==cell[4].length)return null;
  return {value:cell[0],unit:cell[1],start_date:cell[2],method:cell[3],inputs};
}
function historyRows(view,key){
  const norm=view.normalized, hist=view.statement_history, compact=hist&&Array.isArray(hist.periods)&&Array.isArray(hist.sources)&&(key==="derived"?hist.derived:hist.statements?.[key]);
  if(compact){
    const order=key==="derived"?Object.keys(view.summary?.derived||{}):(norm.statements?.[key]||[]).map(r=>r.metric);const names=[...new Set([...order,...Object.keys(compact)])];const rows=names.filter(metric=>Array.isArray(compact[metric])).map(metric=>({metric,cells:hist.periods.map((_,i)=>compactCell(compact[metric][i],hist.sources))}));
    if(rows.length)return {periods:hist.periods,rows,full:true};
  }
  const base=key==="derived"?Object.entries(view.summary?.derived||{}).map(([metric,observation])=>({metric,observation})):(norm.statements?.[key]||[]);
  const periods=new Set(norm.period_end?[norm.period_end]:[]), matrix=[];
  for(const row of base){
    const values=new Map(), k=row.metric;
    if(key!=="derived"){
      for(const p of view.history?.[k]||[]){
        if(!Number.isFinite(p.value)||!p.end_date)continue;const existing=values.get(p.end_date);
        if(existing&&existing.unit!==p.unit){values.set(p.end_date,{ambiguous:true});continue}
        if(existing?.ambiguous)continue;
        if(!existing||String(p.filed)>String(existing.inputs?.[0]?.filed||""))values.set(p.end_date,{value:p.value,unit:p.unit,method:"reported",start_date:p.start_date,inputs:[p]});
        periods.add(p.end_date);
      }
      for(const p of view.cash_flow_history?.[k]||[]){if(p.end_date){periods.add(p.end_date);values.set(p.end_date,p.observation||null);}}
    }
    if(norm.period_end&&row.observation)values.set(norm.period_end,row.observation);
    matrix.push({metric:k,values});
  }
  const dates=[...periods].sort().reverse().slice(0,8);
  return {periods:dates,rows:matrix.map(r=>({metric:r.metric,cells:dates.map(d=>{const o=r.values.get(d);return o?.ambiguous?null:o||null;})})),full:false};
}
function exportHistory(rows,periods,key){
  const button=node("button","Export history CSV");
  button.onclick=()=>{
    const fields=[["CIK","Statement","Metric","Period end","Value","Unit","Method","Source accessions"]];
    for(const row of rows)for(let i=0;i<periods.length;i++){const o=row.cells[i];fields.push([company.cik,key,row.metric,periods[i],o?.value??"",o?.unit??"",o?.method??"unavailable",o?.inputs?.map(f=>f.accession).join(";")??""]);}
    const quote=v=>{let x=String(v);if(/^[\s]*[=+@\t\r]/.test(x)||(/^[\s]*-/.test(x)&&!/^-[0-9]+(?:[.][0-9]+)?(?:e[+-]?[0-9]+)?$/i.test(x)))x="'"+x;return '"'+x.replaceAll('"','""')+'"'};
    const csv=fields.map(r=>r.map(quote).join(",")).join("\r\n"),u=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
    const a=node("a");a.href=u;a.download=company.cik+"-"+key+"-"+period+"-history.csv";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);
  };root.append(button);
}
function historicalTable(view,key){
  const h=historyRows(view,key);if(!h.periods.length||!h.rows.length){note("Historical observations unavailable for the selected statement.");return}
  const wrap=node("div");wrap.className="table-wrap";wrap.tabIndex=0;wrap.setAttribute("aria-label","Scrollable statement history");
  const t=node("table");t.className="history-table";const thead=node("thead"),head=node("tr"),metric=node("th","Metric");metric.scope="col";head.append(metric);
  for(const date of h.periods){const c=node("th",date);c.scope="col";head.append(c)}thead.append(head);t.append(thead);const body=node("tbody");
  for(const r of h.rows){const tr=node("tr"),n=node("th",label(r.metric));n.scope="row";tr.append(n);for(let i=0;i<h.periods.length;i++){
    const o=r.cells[i],td=node("td");if(!o||!Number.isFinite(o.value)){td.append(node("span","—"));td.className="data-unavailable";td.setAttribute("aria-label","Unavailable");td.title="Unavailable; not zero";}
    else{td.append(node("strong",formatValue(o.value,o.unit,r.metric)));const details=node("details"),summary=node("summary","Source / method");details.append(summary,node("div",new Intl.NumberFormat("en-US",{maximumFractionDigits:8}).format(o.value)+" "+o.unit),node("div",(o.start_date?o.start_date+" – ":"")+h.periods[i]),node("div",o.method||"Method not specified"));for(const f of o.inputs||[]){const p=node("div",(f.taxonomy||"")+":"+(f.tag||"")+" · ");p.append(sourceFact(f));details.append(p)}td.append(details)}tr.append(td);
  }body.append(tr)}t.append(body);wrap.append(t);root.append(wrap);
  note(h.full?"Period-aligned normalized history. Quarterly cash flows may be derived from compatible filed YTD values. Blank (—) means unavailable, not zero.":"The active generation includes selected historical series only; other rows show the latest normalized period where available. Blank (—) means unavailable, not zero.");
  exportHistory(h.rows,h.periods,key);
}
function valuation(view){
  root.append(node("h3","Market valuation multiples"));
  const t=node("table");t.className="valuation-table";
  const head=node("tr");for(const k of ["Metric","Value","Basis"])head.append(node("th",k));t.append(head);
  for(const [k,name] of Object.entries(valuationLabels)){const v=view.multiples?.multiples?.[k],tr=node("tr");tr.append(node("th",name),node("td",Number.isFinite(v)?v.toFixed(2)+"x":"Unavailable"),node("td",Number.isFinite(v)?"Dated source inputs":"Validated dated price / share inputs required"));t.append(tr)}root.append(t);
  const h=projection.historical_fiscal_multiples;
  if(Number.isFinite(h?.multiples?.pe)){root.append(node("h3","Retrospective fiscal P/E"),node("p",h.multiples.pe.toFixed(2)+"x · price date "+h.price_date+" · disclosed "+h.inputs.market.disclosed_date+" · historical disclosure, not a current valuation."));for(const [name,url] of [["Price disclosure",h.inputs?.market?.price_source_url],["EPS disclosure",h.inputs?.market?.eps_source_url]]){try{const u=new URL(url);if(u.protocol==="https:"&&u.hostname==="www.sec.gov"){const a=node("a",name);a.href=u.href;a.target="_blank";a.rel="noopener";root.append(a,node("p",""))}}catch{}}}
  note("Current price, market capitalization, enterprise value and forward consensus are not implied by the historical SEC financial facts.");
}

function projectedView(){
  const view=projection.views[period], norm=view.normalized;
  note("Database projection · as of "+projection.as_of+" · generation "+projection.generation.sha256.slice(0,12)+" · source revision "+projection.generation.source_revision.slice(0,12)+". Cached SEC coverage; not a live API.");
  const controls=node("div");controls.className="statement-controls";
  for(const p of ["annual","quarterly"]){const b=node("button",label(p));b.setAttribute("aria-pressed",String(period===p));b.onclick=()=>{period=p;render()};controls.append(b)}
  if(!["Financial Summary","Key Metrics & Valuation"].includes(tab))for(const m of ["Normalized","As filed"]){const b=node("button",m);b.setAttribute("aria-pressed",String(mode===m));b.onclick=()=>{mode=m;render()};controls.append(b)}
  root.append(controls);
  if(tab==="Key Metrics & Valuation"){root.append(node("h3","Period-aligned financial ratios"));historicalTable(view,"derived");valuation(view);return;}
  if(tab==="Financial Summary"){
    const grid=node("div");grid.className="grid ratio-grid";
    const aligned=view.summary.observations;
    if(aligned){
      for(const metric of ["revenue","operating_income","net_income","eps_diluted","assets","equity","cash_and_equivalents","operating_cash_flow"]){const o=aligned[metric];
        const card=node("div");card.className="card";card.append(node("div",label(metric)),node("h3",o?formatValue(o.value,o.unit,metric):"—"),node("small",o?o.end_date+" · "+o.method:"Unavailable"));for(const f of o?.inputs||[])card.append(sourceFact(f));grid.append(card)
      }
      for(const metric of ["net_margin","operating_margin","free_cash_flow","current_ratio"]){const o=view.summary.derived?.[metric];
        const card=node("div");card.className="card";const value=o?formatValue(o.value,o.unit,metric):"—";
        card.append(node("div",label(metric)),node("h3",value),node("small",o?o.period_end+" · "+o.formula+" · v"+o.formula_version:"Unavailable"));for(const f of o?.inputs||[])card.append(sourceFact(f));grid.append(card)
      }
      root.append(grid);note("Period-aligned summary · "+(view.summary.period_end||"Unavailable")+" · "+view.summary.period_selection_basis+". Missing or ambiguous observations are not substituted.");
    }else{
      for(const [metric,f] of Object.entries(view.summary.facts||{})){
        const card=node("div");card.className="card";card.append(node("div",label(metric)),node("h3",fmt(f&&{val:f.value,unit:f.unit})),node("small",f?.end_date||"Unavailable"));if(f)card.append(sourceFact(f));grid.append(card)
      }
      root.append(grid);note("Summary observations may have different period ends; see each date and source.");
    }
    const hasCompact=Array.isArray(view.statement_history?.periods);
    if(hasCompact){
      root.append(node("h3","Historical performance"));
      const chartMetrics=[["income_statement","revenue"],["income_statement","net_income"],["cash_flow","operating_cash_flow"],["cash_flow","capital_expenditure"]];
      for(const [key,metric] of chartMetrics){
        const h=historyRows(view,key),r=h.rows.find(x=>x.metric===metric);if(!r)continue;
        const points=h.periods.map((date,i)=>({date,o:r.cells[i]})).filter(x=>Number.isFinite(x.o?.value)).reverse();if(!points.length)continue;
        // Never scale differently denominated observations as one series.
        const unit=points.at(-1).o.unit, comparable=points.filter(p=>p.o.unit===unit),max=Math.max(1,...comparable.map(p=>Math.abs(p.o.value)));
        root.append(node("h4",label(metric)+" · "+unit));
        for(const {date,o} of comparable){const row=node("div");row.className="chartrow";const track=node("div"),bar=node("div");track.style.background="#e5edf4";bar.style.cssText="height:12px;background:"+(o.value<0?"#b34b4b":"#2376a8")+";width:"+Math.abs(o.value)/max*100+"%";track.append(bar);const value=node("span",formatValue(o.value,o.unit,metric));row.append(node("span",date),track,value);root.append(row)}
      }
      note("Bars compare same-unit available periods only; see statement tabs for the complete period-aligned source history.");
    }else{
    for(const [metric,series] of Object.entries(view.cash_flow_history||{})){
      const points=series.filter(p=>p.observation&&Number.isFinite(p.observation.value)&&p.observation.unit==="USD").slice().sort((a,b)=>a.end_date.localeCompare(b.end_date));
      root.append(node("h3",label(metric)+" — normalized "+period+" history (USD)"));
      note(points.length+" / "+series.length+" observed periods available; missing periods not plotted. Quarterly values may be derived from compatible filed YTD amounts.");
      const max=Math.max(1,...points.map(p=>Math.abs(p.observation.value)));
      for(const p of points){const o=p.observation,row=node("div");row.className="chartrow";const track=node("div"),bar=node("div");bar.style.cssText="height:12px;background:"+(o.value<0?"#b34b4b":"#2376a8")+";width:"+Math.abs(o.value)/max*100+"%";track.append(bar);const value=node("span",fmt({val:o.value,unit:o.unit}));value.append(node("small",o.method));for(const f of o.inputs||[])value.append(sourceFact(f));row.append(node("span",p.end_date),track,value);root.append(row)}
    }
    for(const [metric,series] of Object.entries(view.history||{})){
      if(Object.hasOwn(view.cash_flow_history||{},metric))continue;
      const points=series.filter(f=>Number.isFinite(f.value)&&f.unit===series[0]?.unit).slice().sort((a,b)=>a.end_date.localeCompare(b.end_date));
      if(!points.length)continue;
      root.append(node("h3",label(metric)+" — reported "+period+" history ("+points[0].unit+")"));
      const max=Math.max(1,...points.map(f=>Math.abs(f.value)));
      for(const f of points){const row=node("div");row.className="chartrow";const track=node("div"),bar=node("div");bar.style.cssText="height:12px;background:"+(f.value<0?"#b34b4b":"#2376a8")+";width:"+Math.abs(f.value)/max*100+"%";track.append(bar);const value=node("span",fmt({val:f.value,unit:f.unit}));value.append(sourceFact(f));row.append(node("span",f.end_date),track,value);root.append(row)}
    }
    }
    valuation(view);
    return;
  }
  const key={"Income Statement":"income_statement","Balance Sheet":"balance_sheet","Cash Flow":"cash_flow"}[tab];
  if(mode==="As filed"){
    const report=view.filed.find(x=>x.statement===key);
    if(!report){note("Original filed table unavailable for this period.");return}
    let a;try{a=secReportLink(report,company.cik)}catch(e){note(e.message);return}
    root.append(node("h3",report.title),node("p",report.form+" · Period end "+report.period_end+" · Filed "+report.filed),a);
    note("Original presentation and display units; quarterly cash flow may be cumulative year-to-date.");
    const t=node("table");t.className="filed-report";
    for(const row of report.rows){if(!Array.isArray(row))continue;const tr=node("tr");for(const cell of row){if(!cell||typeof cell!=="object")continue;const td=node(cell.header?"th":"td",String(cell.text??""));td.colSpan=Math.max(1,Math.min(30,Number(cell.colspan)||1));td.rowSpan=Math.max(1,Math.min(30,Number(cell.rowspan)||1));tr.append(td)}t.append(tr)}
    root.append(t);csvExport(t,company.cik+"-"+key+"-"+period+"-filed.csv");return;
  }
  note("Period end "+(norm.period_end||"Unavailable")+" · "+norm.coverage.available+"/"+norm.coverage.catalog_metrics+" catalog metrics across all statements · "+norm.period_selection_basis+" · normalized cash flow is discrete when supported.");
  historicalTable(view,key);
}

function render(){const token=++renderSerial;root.replaceChildren();for(const b of tabs.children)b.setAttribute("aria-pressed",String(b.textContent===tab));if(!company)return;if(projection&&tab!=="Estimates"){projectedView();return}if(!legacyAvailable){note("This view requires unavailable issuer data; no estimate or valuation is inferred.");return}if(projectionError)note("Database projection unavailable: "+projectionError+". Showing legacy cached view.");if(tab==="Financial Summary"){summary();return}if(tab==="Estimates"){estimates();return}if(tab==="Key Metrics & Valuation"){note("Normalized ratio and valuation inputs unavailable in legacy data.");return}const controls=node("div");controls.className="statement-controls";controls.setAttribute("aria-label","Statement format and period");for(const m of ["Normalized","As filed"]){const b=node("button",m);b.setAttribute("aria-pressed",String(mode===m));b.onclick=()=>{mode=m;render()};controls.append(b)}for(const p of ["annual","quarterly"]){const b=node("button",label(p));b.setAttribute("aria-pressed",String(period===p));b.onclick=()=>{period=p;render()};controls.append(b)}root.append(controls);if(mode==="As filed"){filedView(token,company.cik,tab,period);return}if(period==="quarterly")quarterly(groups[tab]);else{note("Annual selected normalized facts only; not a complete financial statement.");table(groups[tab])}const t=root.querySelector("table");if(t)csvExport(t,company.cik+"-"+tab.replaceAll(" ","-")+"-"+period+"-normalized.csv")}
async function select(s){
  const token=++serial;++renderSerial;company=null;pilotRecord=null;projection=null;projectionError="";legacyAvailable=false;
  $("issuerTitle").textContent=s.name+" · "+(s.ticker||"CIK "+s.cik);$("issuerMeta").textContent="Loading stored issuer facts…";root.replaceChildren();
  try{
    if(!/^\d{10}$/.test(s.cik))throw Error("Issuer not mapped");
    // The standalone read projection must not depend on a legacy modeling file.
    // Fetch independently; retain the legacy file only for fallback/estimates.
    const legacy=async()=>{const r=await fetch("../data/fundamentals/model_companies/"+s.cik+".json");if(!r.ok)throw Error("Legacy issuer data unavailable");const c=await r.json();if(c.cik!==s.cik)throw Error("Legacy issuer identity mismatch");return c};
    const [p,l]=await issuerInputs(s.cik,legacy);
    if(token!==serial)return;
    if(p.status==="fulfilled")projection=p.value;else projectionError=p.reason?.message||"Projection load failed";
    if(l.status==="fulfilled"){company=l.value;legacyAvailable=true}
    if(!company&&!projection)throw Error("Issuer data unavailable"+(projectionError?": "+projectionError:""));
    if(!company)company={cik:s.cik};
    $("issuerMeta").textContent="CIK "+s.cik+(projection?" · Database cutoff "+projection.as_of: " · Retrieved "+company.retrieved_at)+" · Historical facts may be stale; not live pricing."+searchScope;
    render();
    if(legacyAvailable&&!projection&&["0000320193","0000064040","0001418135","0001045810"].includes(s.cik)){
      try{const q=await fetch("../data/fundamentals/filed_statements/"+s.cik+".json");if(q.ok){const d=await q.json();if(token===serial&&d.cik===s.cik&&d.schema_version===1){pilotRecord=d;if(period==="quarterly"&&mode==="Normalized"&&groups[tab]?.length)render()}}}catch(e){/* Missing cache remains explicitly unavailable. */}
    }
  }catch(e){if(token===serial)$("issuerMeta").textContent=e.message}
}
let searchOffset=0;
function search(reset=true){const q=$("issuerSearch").value.trim().toUpperCase(),box=$("issuerResults");box.replaceChildren();if(reset)searchOffset=0;
 const score=e=>{const t=String(e.ticker||"").toUpperCase(),n=String(e.name||"").toUpperCase(),c=String(e.cik||"");return t===q||c===q||(/^\d+$/.test(q)&&c.endsWith(q)&&Number(c)===Number(q))?0:t.startsWith(q)?1:n.startsWith(q)?2:3};
 const rows=data.securities.filter(e=>q?[e.ticker,e.name,e.cik].some(v=>String(v||"").toUpperCase().includes(q)):["AAPL","MSFT","NVDA","SPGI","KDP"].includes(e.ticker)).sort((a,b)=>score(a)-score(b)||Number(Boolean(b.published))-Number(Boolean(a.published))||String(a.ticker||a.name).localeCompare(String(b.ticker||b.name)));
 const page=rows.slice(searchOffset,searchOffset+24);for(const e of page){const b=node("button",e.ticker||"CIK "+e.cik);b.append(node("small",e.name+(e.published?"":" · legacy cache")));b.onclick=()=>select(e);box.append(b)}
 $("searchStatus").textContent=q?(rows.length.toLocaleString()+" matches"+(rows.length?" · "+(searchOffset+1)+"–"+(searchOffset+page.length):"")):data.securities.length.toLocaleString()+" searchable issuers · select a company or search the full index";
 if(searchOffset>0){const prev=node("button","Previous results");prev.onclick=()=>{searchOffset=Math.max(0,searchOffset-24);search(false)};box.append(prev)}
 if(searchOffset+24<rows.length){const next=node("button","More results");next.onclick=()=>{searchOffset+=24;search(false)};box.append(next)}
 if(!rows.length)box.append(node("span","No matching issuers"))
}
// Missing issuer names are not evidence of identity; retain the pinned CIK and label the absence.
function projectedIssuer(e){return {cik:e.cik,ticker:e.ticker,name:e.name.trim()||"Issuer name unavailable (CIK "+e.cik+")",published:true}}
async function initialize(){
  const legacy=async()=>{const r=await fetch("../data/fundamentals/model_data.json");if(!r.ok)throw Error("Legacy index unavailable");const d=await r.json();if(!Array.isArray(d.securities))throw Error("Invalid legacy index");return d.securities};
  const [p,l]=await workspaceIndex(legacy);
  const projected=p.status==="fulfilled"&&p.value?p.value.issuers:[];
  const rows=l.status==="fulfilled"?l.value:[];
  if(l.status!=="fulfilled"&&!projected.length)throw Error("Issuer index unavailable"+(p.status==="rejected"?": "+p.reason.message:""));
  activeManifest=p.status==="fulfilled"?p.value:null;if(activeManifest)coverage(activeManifest);else{$("generationBadge").textContent="Unavailable";$("projectionStatus").textContent="Published normalized generation unavailable; legacy coverage is not equivalent."}
  const known=new Set(projected.map(e=>e.cik)), unique=new Map();for(const e of rows)if(e.cik&&!known.has(e.cik)&&!unique.has(e.cik))unique.set(e.cik,e);
  data={securities:[...projected.map(projectedIssuer),...unique.values()]};searchScope=" · "+projected.length.toLocaleString()+" published issuer views";
  if(l.status!=="fulfilled")searchScope=p.value?.production_scope?" · Search among "+projected.length+" published cached issuers; legacy universe unavailable.":" · Search limited to "+projected.length+" staged issuers; legacy universe unavailable.";
  $("issuerSearch").disabled=false;$("issuerSearch").addEventListener("input",()=>search());search();
  const a=data.securities.find(s=>s.ticker==="AAPL")||data.securities[0];if(a)await select(a);
}
for(const t of ["Financial Summary","Income Statement","Balance Sheet","Cash Flow","Key Metrics & Valuation","Estimates"]){const b=node("button",t);b.onclick=()=>{tab=t;render()};tabs.append(b)}
initialize().catch(e=>{$("issuerMeta").textContent=e.message;$("searchStatus").textContent="Issuer index unavailable";$("projectionStatus").textContent=e.message;$("generationBadge").textContent="Unavailable"});
})();

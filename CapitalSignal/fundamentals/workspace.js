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
let projection=null,projectionError="",legacyAvailable=false,searchScope="";
const projectionBase="../data/fundamentals/read_projection/";
const shaPattern=/^[a-f0-9]{64}$/;
async function projectionManifest(){
  const response=await fetch(projectionBase+"manifest.json",{cache:"no-store"});
  if(response.status===404)return null;
  if(!response.ok)throw Error("Projection manifest HTTP "+response.status);
  const m=await response.json();
  if(m.schema_version!==1||!shaPattern.test(m.generation?.sha256)||!Array.isArray(m.issuers)||m.issuers.length<1||m.issuers.length>12000||m.selected_issuer_count!==m.issuers.length)throw Error("Invalid projection manifest");
  const seen=new Set();
  for(const e of m.issuers){
    if(!e||!/^\d{10}$/.test(e.cik)||seen.has(e.cik)||typeof e.name!=="string"||!(e.ticker===null||typeof e.ticker==="string")||!shaPattern.test(e.sha256)||e.file!==e.cik+"-"+e.sha256+".json"||!Number.isInteger(e.bytes)||e.bytes<1||e.bytes>4194304)throw Error("Invalid projection issuer index");
    seen.add(e.cik);
  }
  return m;
}
async function loadProjection(cik){
  const m=await projectionManifest();
  if(!m)return null;
  const entries=m.issuers.filter(x=>x.cik===cik);
  if(!entries.length)return null;
  if(entries.length!==1)throw Error("Duplicate projection issuer");
  const e=entries[0];
  if(!shaPattern.test(e.sha256)||e.file!==cik+"-"+e.sha256+".json"||!Number.isInteger(e.bytes)||e.bytes<1||e.bytes>4194304)throw Error("Invalid projection bundle reference");
  const res=await fetch(projectionBase+e.file);
  if(!res.ok)throw Error("Projection bundle HTTP "+res.status);
  const bytes=await res.arrayBuffer();
  if(bytes.byteLength!==e.bytes)throw Error("Projection bundle length mismatch");
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),v=>v.toString(16).padStart(2,"0")).join("");
  if(digest!==e.sha256)throw Error("Projection bundle checksum mismatch");
  const v=JSON.parse(new TextDecoder().decode(bytes));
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
function projectedView(){
  const view=projection.views[period], norm=view.normalized;
  note("Database projection · as of "+projection.as_of+" · generation "+projection.generation.sha256.slice(0,12)+" · source revision "+projection.generation.source_revision.slice(0,12)+". Cached SEC coverage; not a live API.");
  const controls=node("div");controls.className="statement-controls";
  for(const p of ["annual","quarterly"]){const b=node("button",label(p));b.setAttribute("aria-pressed",String(period===p));b.onclick=()=>{period=p;render()};controls.append(b)}
  if(tab!=="Financial Summary")for(const m of ["Normalized","As filed"]){const b=node("button",m);b.setAttribute("aria-pressed",String(mode===m));b.onclick=()=>{mode=m;render()};controls.append(b)}
  root.append(controls);
  if(tab==="Financial Summary"){
    const grid=node("div");grid.className="grid";
    const aligned=view.summary.observations;
    if(aligned){
      for(const [metric,o] of Object.entries(aligned)){
        const card=node("div");card.className="card";card.append(node("div",label(metric)),node("h3",fmt(o&&{val:o.value,unit:o.unit})),node("small",o?o.end_date+" · "+o.method:"Unavailable"));for(const f of o?.inputs||[])card.append(sourceFact(f));grid.append(card)
      }
      for(const [metric,o] of Object.entries(view.summary.derived||{})){
        const card=node("div");card.className="card";const value=o?(o.unit==="ratio"?(metric.endsWith("_margin")?(o.value*100).toFixed(2)+"%":o.value.toFixed(2)+"x"):fmt({val:o.value,unit:o.unit})):"—";
        card.append(node("div",label(metric)),node("h3",value),node("small",o?o.period_end+" · "+o.formula+" · v"+o.formula_version:"Unavailable"));for(const f of o?.inputs||[])card.append(sourceFact(f));grid.append(card)
      }
      root.append(grid);note("Period-aligned summary · "+(view.summary.period_end||"Unavailable")+" · "+view.summary.period_selection_basis+". Missing or ambiguous observations are not substituted.");
    }else{
      for(const [metric,f] of Object.entries(view.summary.facts||{})){
        const card=node("div");card.className="card";card.append(node("div",label(metric)),node("h3",fmt(f&&{val:f.value,unit:f.unit})),node("small",f?.end_date||"Unavailable"));if(f)card.append(sourceFact(f));grid.append(card)
      }
      root.append(grid);note("Summary observations may have different period ends; see each date and source.");
    }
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
    note("Current multiples: unavailable without validated dated market inputs.");
    const h=projection.historical_fiscal_multiples;
    if(Number.isFinite(h?.multiples?.pe)){note("Historical retrospective fiscal P/E: "+h.multiples.pe.toFixed(2)+"x · price date "+h.price_date+" · disclosed "+h.inputs.market.disclosed_date+" · not a current or point-in-time valuation.");for(const [labelText,url] of [["Price disclosure",h.inputs.market.price_source_url],["Original EPS disclosure",h.inputs.market.eps_source_url]]){const u=new URL(url);if(u.protocol==="https:"&&u.hostname==="www.sec.gov"){const a=node("a",labelText);a.href=u.href;a.target="_blank";a.rel="noopener";root.append(a,node("p",""))}}}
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
  const t=node("table"),head=node("tr");for(const h of ["Metric","Value","Unit","Method / provenance"])head.append(node("th",h));t.append(head);
  for(const row of norm.statements[key]||[]){const o=row.observation,tr=node("tr"),src=node("td",o?.method||"Unavailable");for(const f of o?.inputs||[]){const p=node("div",f.taxonomy+":"+f.tag+" · "+f.start_date+" – "+f.end_date+" · ");p.append(sourceFact(f));src.append(p)}tr.append(node("th",label(row.metric)),node("td",o?new Intl.NumberFormat("en-US",{maximumFractionDigits:6}).format(o.value):"—"),node("td",o?.unit||"—"),src);t.append(tr)}
  root.append(t);csvExport(t,company.cik+"-"+key+"-"+period+"-normalized.csv");
}

function render(){const token=++renderSerial;root.replaceChildren();for(const b of tabs.children)b.setAttribute("aria-pressed",String(b.textContent===tab));if(!company)return;if(projection&&tab!=="Estimates"){projectedView();return}if(!legacyAvailable){note("Legacy estimate inputs unavailable; no estimate is inferred from the database projection.");return}if(projectionError)note("Database projection unavailable: "+projectionError+". Showing legacy cached view.");if(tab==="Financial Summary"){summary();return}if(tab==="Estimates"){estimates();return}const controls=node("div");controls.className="statement-controls";controls.setAttribute("aria-label","Statement format and period");for(const m of ["Normalized","As filed"]){const b=node("button",m);b.setAttribute("aria-pressed",String(mode===m));b.onclick=()=>{mode=m;render()};controls.append(b)}for(const p of ["annual","quarterly"]){const b=node("button",label(p));b.setAttribute("aria-pressed",String(period===p));b.onclick=()=>{period=p;render()};controls.append(b)}root.append(controls);if(mode==="As filed"){filedView(token,company.cik,tab,period);return}if(period==="quarterly")quarterly(groups[tab]);else{note("Annual selected normalized facts only; not a complete financial statement.");table(groups[tab])}const t=root.querySelector("table");if(t)csvExport(t,company.cik+"-"+tab.replaceAll(" ","-")+"-"+period+"-normalized.csv")}
async function select(s){
  const token=++serial;++renderSerial;company=null;pilotRecord=null;projection=null;projectionError="";legacyAvailable=false;
  $("issuerTitle").textContent=s.name+" · "+s.ticker;$("issuerMeta").textContent="Loading stored issuer facts…";root.replaceChildren();
  try{
    if(!/^\d{10}$/.test(s.cik))throw Error("Issuer not mapped");
    // The standalone read projection must not depend on a legacy modeling file.
    // Fetch independently; retain the legacy file only for fallback/estimates.
    const legacy=async()=>{const r=await fetch("../data/fundamentals/model_companies/"+s.cik+".json");if(!r.ok)throw Error("Legacy issuer data unavailable");const c=await r.json();if(c.cik!==s.cik)throw Error("Legacy issuer identity mismatch");return c};
    const [p,l]=await Promise.allSettled([loadProjection(s.cik),legacy()]);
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
// Exact security identifiers must survive the bounded result limit, even in broad universes.
function searchIssuers(securities,query){
  const q=query.trim().toUpperCase();
  if(!q)return securities.filter(s=>["AAPL","SPGI","KDP","NVDA"].includes(s.ticker)).slice(0,12);
  const exact=[],prefix=[],other=[];
  for(const s of securities){const ticker=String(s.ticker??"").toUpperCase(),cik=String(s.cik??""),name=String(s.name??"").toUpperCase();
    if(ticker===q||cik===q)exact.push(s);
    else if(ticker.startsWith(q))prefix.push(s);
    else if((ticker+" "+name+" "+cik).includes(q))other.push(s);
  }
  return [...exact,...prefix,...other].slice(0,12);
}
function search(){const box=$("issuerResults");box.replaceChildren();const rows=searchIssuers(data.securities,$("issuerSearch").value);for(const s of rows){const b=node("button",s.ticker+" · "+s.name);b.onclick=()=>select(s);box.append(b)}if(!rows.length)box.append(node("span","No matching securities"))}
// A valid CIK and immutable bundle can exist without a reported issuer name.
// Display the absence explicitly; never reject unrelated issuers for it.
function projectedIssuer(e){return {cik:e.cik,ticker:e.ticker||e.cik,name:e.name.trim()||"Issuer name unavailable (CIK "+e.cik+")"}}
async function initialize(){
  const legacy=async()=>{const r=await fetch("../data/fundamentals/model_data.json");if(!r.ok)throw Error("Legacy index unavailable");const d=await r.json();if(!Array.isArray(d.securities))throw Error("Invalid legacy index");return d.securities};
  const [p,l]=await Promise.allSettled([projectionManifest(),legacy()]);
  const projected=p.status==="fulfilled"&&p.value?p.value.issuers:[];
  const rows=l.status==="fulfilled"?l.value:[];
  if(l.status!=="fulfilled"&&!projected.length)throw Error("Issuer index unavailable"+(p.status==="rejected"?": "+p.reason.message:""));
  const known=new Set(rows.map(e=>e.cik));
  data={securities:[...projected.filter(e=>!known.has(e.cik)).map(projectedIssuer),...rows]};
  if(l.status!=="fulfilled")searchScope=p.value?.production_scope?" · Search among "+projected.length+" published cached issuers; legacy universe unavailable.":" · Search limited to "+projected.length+" staged issuers; legacy universe unavailable.";
  $("issuerSearch").addEventListener("input",search);search();
  const a=data.securities.find(s=>s.ticker==="AAPL")||data.securities[0];if(a)await select(a);
}
for(const t of ["Financial Summary","Income Statement","Balance Sheet","Cash Flow","Estimates"]){const b=node("button",t);b.onclick=()=>{tab=t;render()};tabs.append(b)}
initialize().catch(e=>{$("issuerMeta").textContent=e.message});
})();

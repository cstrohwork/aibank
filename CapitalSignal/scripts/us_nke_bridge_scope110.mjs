// Private NKE comparison, Scope110. Run from CapitalSignal with Node 20+.
// node scripts/us_nke_bridge_scope110.mjs PRIOR_GZ LATEST_GZ MARKET_JSON OUT
// The first two files are companyfacts/0000320187.json.gz at bd10b4d7 and fce58d19.
// Read-only preparation. No market fetch, database writes or release permissions.
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {readFileSync, writeFileSync} from "node:fs";
import {pathToFileURL} from "node:url";

function check(value, reason) {
  if (!value) throw new Error(reason);
}
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const line = data => JSON.stringify(data)+"\n";
function pinned(raw, pin, compressed=false) {
  check(sha(raw) === pin, "source digest");
  return JSON.parse(compressed ? gunzipSync(raw) : raw);
}

const issuer = "0000320187";
const asOf = "2026-12-30"; // filing vintage, not the later cache retrieval
const accession = "0000320187-26-000235";
const version = "cs227-nke-bridge-110.1";
const pins = {
  prior:"10bd164fa6affd07b771dab9917f6652125d05916442f10b7f76bad586d0f155",
  latest:"9d55c946ce24aad53e4218adc6f9106f234d5f5209055833b91a9eea88e17876",
  market:"d6158e0d23c55d8b1a419439085f667cd3c0436cc18ec2f04a17220e57f50854"
};
const columns = "cik,metric,taxonomy,tag,unit,start_date,end_date,filed,accession,form,fiscal_year,fiscal_period,frame,value,source_url";
const digest = rows => sha(line(rows.map(r=>JSON.stringify(r)).sort()));
const unique = xs => [...new Set(xs)];
const cfo = "operating_cash_flow", capex = "capital_expenditure", eps = "eps_diluted";
const tags = {
  revenue:"RevenueFromContractWithCustomerExcludingAssessedTax",
  gross_profit:"GrossProfit", operating_income:"OperatingIncomeLoss", net_income:"NetIncomeLoss",
  eps_diluted:"EarningsPerShareDiluted", operating_cash_flow:"NetCashProvidedByUsedInOperatingActivities",
  capital_expenditure:"PaymentsToAcquirePropertyPlantAndEquipment",
  depreciation_amortization:"DepreciationDepletionAndAmortization"
};
const formulas = {
  actual:"Direct 10-K/10-Q with exact fiscal dates. Select latest agreeing accession by filing day.",
  cash_q2:"First half less Q1, never the six-month value itself.",
  ttm:"Prior full year minus prior first half plus current first half, same tag and unit.",
  free_cash_flow:"Operating cash flow less positive PP&E purchases.",
  operating_income_plus_da_proxy:"Reported operating income plus D&A. Not reported EBITDA.",
  margin:"Level divided by same-period positive revenue. Changes in percentage points.",
  growth:"current / prior - 1, or (current / prior) ** (1 / years) - 1 for CAGR. Round CAGR over multiple years to 12 decimal places."
};

// Project the exact 15 columns in scripts/security_fundamentals_db.py at fce58d19.
// Preserve the field ordinal for provenance, not as a cross-snapshot identifier.
function project(data) {
  check(data.cik===issuer && data.source_url==="https://data.sec.gov/api/xbrl/companyfacts/CIK"+issuer+".json","identity");
  const facts = new Map(), keys = new Set();
  for (const [metric,observations] of Object.entries(data.fields)) observations.forEach((x,i)=>{
    check([x.taxonomy,x.tag,x.unit,x.end,x.filed,x.accn,x.form].every(Boolean) &&
      Number.isFinite(x.val) && x.end<=x.filed && x.filed<=asOf,"invalid fact");
    const r = [issuer,metric,x.taxonomy,x.tag,x.unit,x.start||"",x.end,x.filed,x.accn,x.form,
      x.fy??null,x.fp??null,x.frame||"",x.val,data.source_url];
    const pk = line([...r.slice(0,10),r[12],r[13]]);
    const id = line([...r.slice(0,12),...r.slice(13)]);
    check(!keys.has(pk) && !facts.has(id),"duplicate SQL or ambiguous frame");
    keys.add(pk);
    facts.set(id,{ref:metric+"/"+(i+1),row:r});
  });
  return facts;
}

function reconcile(prior,latest) {
  const a=project(prior), b=project(latest);
  const additions=[], frameChanges=[];
  for (const [id,old] of a) {
    const next = b.get(id);
    check(next,"lost observation");
    if (next.row[12]!==old.row[12]) {
      check(old.row[12] && !next.row[12],"unexpected frame reassignment");
      frameChanges.push({old,next});
    }
  }
  for (const [id,x] of b) if (!a.has(id)) {
    const r=x.row;
    check(r[7]===asOf && r[8]===accession && r[9]==="10-Q" && r[10]===2027 && r[11]==="Q2","unexpected vintage");
    additions.push(x);
  }
  check(a.size===4834 && b.size===4920 && additions.length===86 && frameChanges.length===27,"delta");
  const seal = map=>({count:map.size,sha256:digest([...map.values()].map(x=>x.row))});
  const archive = frameChanges.map(x=>x.old.row);
  return {columns:columns.split(","),old:seal(a),current:seal(b),additions,frameChanges,
    displaced_sha256:digest(archive),unchanged:a.size-archive.length};
}

function point(parts,value,reason=null) {
  const hold = reason || parts.find(x=>x.reason)?.reason || null;
  check(hold || Number.isFinite(value),"metric arithmetic");
  return {value:hold ? null : value,reason:hold,refs:unique(parts.flatMap(x=>x.refs))};
}

function growth(x,y,years,margin) {
  const a=x.value,b=y.value;
  const why=x.reason || y.reason || (margin ? null : a*b<0 ? "sign_change" :
    b===0 ? "zero_base" : b<0 || a<0 ? "negative_basis" : years>1 && a===0 ? "zero_cagr_endpoint" : null);
  return point([x,y],why ? null : margin ? 100*(a-b) : years>1 ? Number(((a/b)**(1/years)-1).toFixed(12)) : a/b-1,why);
}

function interval(kind,year) {
  // year is the calendar year of the period end. NIKE's fiscal year ends in May.
  const bounds = {fy:[(year-1)+"-06-01",year+"-05-31"],q1:[year+"-06-01",year+"-08-31"],
    q2:[year+"-09-01",year+"-11-30"],h1:[year+"-06-01",year+"-11-30"],
    ttm:[(year-1)+"-12-01",year+"-11-30"]};
  return bounds[kind];
}

function calculate(data) {
  const choices={}, metrics=[], memo=new Map(), evidence={};
  const ratios={gross_margin:"gross_profit",operating_margin:"operating_income",
                net_margin:"net_income",fcf_margin:"free_cash_flow"};
  function raw(metric,kind,year) {
    const [start,end]=interval(kind,year);
    const key=[metric,start,end].join("/");
    if (choices[key]) return choices[key].point;
    const candidates=[], rejected=[];
    data.fields[metric].forEach((r,i)=>{
      if (r.start!==start || r.end!==end) return;
      const id=metric+"/"+(i+1);
      evidence[id]=r;
      const correctForm=kind==="fy" ? /^10-K(\/A)?$/ : /^10-Q(\/A)?$/;
      if (r.filed>asOf || !correctForm.test(r.form) || r.unit!==(metric===eps?"USD/shares":"USD") ||
          r.taxonomy!=="us-gaap" || r.tag!==tags[metric]) rejected.push(id);
      else candidates.push(id);
    });
    const day=candidates.map(id=>evidence[id].filed).sort().at(-1);
    const last=candidates.filter(id=>evidence[id].filed===day);
    const reason=!last.length ? "missing_period" : last.length!==1 ? "same_day_conflict" :
      unique(candidates.map(id=>evidence[id].val)).length!==1 ? "vintage_conflict" : null;
    const selected=reason ? null : last[0];
    const result={value:selected ? evidence[selected].val : null,refs:[key],reason};
    choices[key]={candidates,rejected,selected,point:result};
    return result;
  }
  function level(metric,kind,year) {
    const id=[metric,kind,year].join("/");
    if (memo.has(id)) return memo.get(id);
    const at=name=>level(name,kind,year);
    let x;
    if (ratios[metric]) {
      const a=at(ratios[metric]), b=at("revenue");
      x=point([a,b],b.value>0?a.value/b.value:null,b.reason || (b.value<=0?"nonpositive_revenue":null));
    } else if (metric==="free_cash_flow") {
      const a=at(cfo),b=at(capex);
      x=point([a,b],a.value-b.value,b.value<0?"capex_sign":null);
    } else if (metric==="operating_income_plus_da_proxy") {
      const a=at("operating_income"),b=at("depreciation_amortization");
      x=point([a,b],a.value+b.value);
    } else if (kind==="ttm") {
      const fy=raw(metric,"fy",year),prior=raw(metric,"h1",year-1),current=raw(metric,"h1",year);
      const required=[fy,prior,current];
      let reason=metric===eps?"nonadditive_per_share":null;
      if (!reason && metric!==cfo && metric!==capex) {
        for (const y of [year-1,year]) {
          const first=raw(metric,"q1",y),second=raw(metric,"q2",y),half=raw(metric,"h1",y);
          required.push(first,second);
          if (![first,second,half].some(v=>v.reason) && first.value+second.value!==half.value)
            reason="half_year_tie_failure";
        }
      }
      x=point(required,fy.value-prior.value+current.value,reason);
    } else if (kind==="q2" && [cfo,capex].includes(metric)) {
      const half=raw(metric,"h1",year),first=raw(metric,"q1",year);
      x=point([half,first],half.value-first.value);
    } else x=raw(metric,kind,year);
    memo.set(id,x);
    return x;
  }
  function emit(metric,kind,calculation,current,prior,years=1) {
    const margin=!!ratios[metric];
    const value=prior ? growth(current,prior,years,margin) : current;
    const [start_date,period_end]=interval(kind,2026);
    const period_type={fy:"annual",q2:"quarterly",ttm:"ttm"}[kind];
    const unit=prior ? (margin?"percentage_points":"ratio") : margin?"ratio":metric===eps?"USD/shares":"USD";
    const key=[issuer,period_type,period_end,metric,calculation,asOf,version];
    metrics.push({key,cik:issuer,period_type,period_end,metric,calculation,as_of:asOf,formula_version:version,
      start_date,end_date:period_end,unit,currency:"USD",decision_refs:value.refs,
      input_ids:value.refs.map(r=>choices[r].selected).filter(Boolean),status:value.reason?"held":"source_review",
      review_value:value.value,reason:value.reason,value:null,exportable:false});
  }
  for (const name of [...Object.keys(tags),"free_cash_flow","operating_income_plus_da_proxy",...Object.keys(ratios)]) {
    for (const kind of ["fy","q2","ttm"]) {
      const x=level(name,kind,2026);
      emit(name,kind,"actual",x);
      emit(name,kind,"yoy",x,level(name,kind,2025));
      if (kind==="q2") emit(name,kind,"qoq",x,level(name,"q1",2026));
      if (kind==="fy" && !ratios[name]) for (const n of [1,3,5])
        emit(name,kind,"cagr_"+n+"y",x,level(name,kind,2026-n),n);
    }
  }
  check(metrics.length===128 && unique(metrics.map(x=>line(x.key))).length===128,"metric denominator");
  return {metrics,choices,evidence};
}

export function prepare(oldBytes,newBytes,marketBytes) {
  const prior=pinned(oldBytes,pins.prior,true),latest=pinned(newBytes,pins.latest,true);
  const market=pinned(marketBytes,pins.market);
  check(prior.retrieved_at<asOf && latest.retrieved_at>asOf &&
    !market.observations.some(x=>x.cik===issuer),"cutoff or market drift");
  const delta=reconcile(prior,latest);
  const shares=latest.fields.shares_outstanding.filter(x=>x.taxonomy==="dei" &&
    x.tag==="EntityCommonStockSharesOutstanding" && x.unit==="shares" && x.filed<=asOf);
  shares.sort((a,b)=>a.end.localeCompare(b.end));
  check(shares.at(-1).end==="2015-07-17","share coverage");
  const blocked=["price_to_sales","price_to_earnings","price_to_book","price_to_fcf","ev_to_sales","ev_to_ebitda",
    "ev_to_ebit","earnings_yield","fcf_yield","dividend_yield","peg"].map(metric=>({
    metric,value:null,exportable:false,reasons:["missing_authorized_price","stale_actual_shares","split_basis_unverified",
      ...(metric.startsWith("ev_") ? ["incomplete_ev_components"] : [])]}));
  const forward=["issued_guidance","authorized_consensus","proprietary_scenario"].map(layer=>({
    layer,vintage:null,value:null,exportable:false,
    reason:layer==="proprietary_scenario"?"model_not_calibrated":"no_source_vintage_in_batch"}));
  return {version,issuer,as_of:asOf,accession,pins,formulas,tags,ordinal_basis:"one-based in each metric array",
    sources:[prior,latest].map(d=>[d.source_url,d.source_sha256,d.retrieved_at]),
    delta,...calculate(latest),market:{latest_dei:shares.at(-1),blocked},forward,
    admission:"pending_independent_sql_and_statement_binding",approved:false,admitted:0};
}

// Query the same issuer in immutable old/new/restored snapshots. A frame-only
// change displaces a SQL key even though the original amount did not change.
export function compare(inputs,reads) {
  const p=prepare(...inputs);
  check(reads.length===3,"three phases");
  for (const [i,read] of reads.entries()) {
    const expected=i===1?p.delta.current:p.delta.old;
    const source=read("SELECT sha256 FROM source_file WHERE cik=? AND kind='companyfacts'",[issuer]);
    check(line(source)===line([[i===1?pins.latest:pins.prior]]),"source_file");
    const rows=read("SELECT "+columns+" FROM fact WHERE cik=?",[issuer]);
    check(rows.length===expected.count && digest(rows)===expected.sha256,"fact readback");
  }
  return {rows:[p.delta.old.count,p.delta.current.count,p.delta.old.count],approved:false};
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [oldPath,path,market,out,...rest]=process.argv.slice(2);
  check(out && !rest.length,"PRIOR_GZ LATEST_GZ MARKET_JSON OUT");
  const data=line(prepare(readFileSync(oldPath),readFileSync(path),readFileSync(market)));
  writeFileSync(out,data,{mode:0o600,flag:"wx"});
  console.log(sha(data));
}

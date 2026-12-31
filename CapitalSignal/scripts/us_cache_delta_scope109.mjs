// Private Scope109 normalization evidence for #84. No serving, admission, or SQL writes.
// Node 20+ us_cache_delta_scope109.mjs 0001938338.json.gz OUT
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

const pin = "5e9d3c66a54c30c86c2f6119777961e5261f258fed393260311e27f6c5928d29";
const cik = "0001938338";
const asOf = "2026-12-30";
const version = "cs227-cache-review-109.1";
const tags = {
  revenue:"Revenues", net_income:"NetIncomeLoss", operating_income:"OperatingIncomeLoss",
  operating_cash_flow:"NetCashProvidedByUsedInOperatingActivities",
  capital_expenditure:"PaymentsToAcquirePropertyPlantAndEquipment"
};
const cash = "operating_cash_flow", capex = "capital_expenditure", fcf = "free_cash_flow";
const periods = {
  fy20:["2020-01-01","2020-12-31"], fy22:["2022-01-01","2022-12-31"],
  fy24:["2024-01-01","2024-12-31"], fy:["2025-01-01","2025-12-31"],
  oldHalf:["2025-01-01","2025-06-30"], oldNine:["2025-01-01","2025-09-30"],
  oldQ3:["2025-07-01","2025-09-30"], q1:["2026-01-01","2026-03-31"],
  half:["2026-01-01","2026-06-30"], q2:["2026-04-01","2026-06-30"],
  nine:["2026-01-01","2026-09-30"], q3:["2026-07-01","2026-09-30"],
  ttm:["2025-10-01","2026-09-30"]
};
const catalog = {
  actual:"Latest same-tag USD fact per exact interval by filing day. No fallback across tags.",
  quarterly_cash:"Q3 = 9M - H1. Q2 = H1 - Q1. Reject conflicting comparative YTD vintages.",
  free_cash_flow:"Operating cash flow less positive PP&E purchases",
  margin:"Same-period amount divided by strictly positive unambiguous revenue",
  growth:"current / prior - 1 for YoY, QoQ and 1y. CAGR uses (current / prior)^(1/years) - 1.",
  ttm:"Q4 residual (FY - prior 9M) + Q1 + Q2 + Q3. Require H1 and 9M ties independently.",
  basis:"NetIncomeLoss only. ProfitLoss is preserved as a separate observation. Never aggregate revenue tags."
};
const distinct = a => [...new Set(a)];
function result(inputs, value, reason=null) {
  const ids = distinct(inputs.flatMap(x=>x.ids));
  const issue = reason || inputs.find(x=>x.reason)?.reason || null;
  check(issue || Number.isFinite(value),"numeric");
  const refs = distinct(inputs.flatMap(x=>x.refs));
  return {ids,refs,value:issue ? null : value,reason:issue};
}
function minus(a,b) {
  return result([a,b],a.value-b.value);
}
function rate(a,b,years) {
  const x = a.value, y = b.value;
  const reason = a.reason || b.reason || (x*y<0 ? "sign_change" : y===0 ? "zero_growth_base" :
      x<0 || y<0 ? "negative_growth_basis" : years>1 && x===0 ? "zero_cagr_endpoint" : null);
  return result([a,b],reason ? null : years>1 ? (x/y)**(1/years)-1 : x/y-1,reason);
}

export function build(raw) {
  const d = pinned(raw,pin,true);
  check(d.cik===cik && d.retrieved_at.slice(0,10)===asOf && d.concept_catalog_version===3,"cache");
  const evidence = {}, decisions = {}, residuals = {}, metrics = [];
  function register(field, fact, index) {
    const id = field+"/"+(index+1);
    check(fact.filed<=asOf && fact.end<=fact.filed && /^\d{10}-\d{2}-\d{6}$/.test(fact.accn) &&
          Number.isSafeInteger(fact.val),"source identity");
    evidence[id] = fact;
    return id;
  }

  function select(field, window) {
    const [start,end] = periods[window];
    const name = field+"/"+window;
    const ids = [];
    d.fields[field].forEach((f,i) => {
      if (f.start!==start || f.end!==end) return;
      check(f.unit==="USD" && f.taxonomy==="us-gaap" &&
            (window.startsWith("fy") ? /^10-K(\/A)?$/.test(f.form) : /^10-Q(\/A)?$/.test(f.form)),
            "basis");
      ids.push(register(field,f,i));
    });
    const same = ids.filter(id=>evidence[id].tag===tags[field]);
    const day = same.map(id=>evidence[id].filed).sort().at(-1);
    const last = same.filter(id=>evidence[id].filed===day);
    const current = ids.filter(id=>evidence[id].filed===day);
    const values = group => distinct(group.map(id=>evidence[id].val));
    const reason = !last.length ? "missing_comparable_period" :
      last.length!==1 ? "ambiguous_latest_vintage" :
      field==="revenue" && values(current).length!==1 ? "revenue_concept_conflict" :
      window==="oldNine" && values(same).length>1 ? "prior_nine_month_vintage_conflict" : null;
    const selected = reason ? null : last[0];
    decisions[name] = {ids,selected,reason,changed:values(same).length>1};
    return {ids:selected ? [selected] : [],refs:[name],reason,value:selected ? evidence[selected].val : null};
  }

  function emit(field,window,calculation,point,unit="USD") {
    const [start_date,period_end] = periods[window];
    const period_type = {fy:"annual",q3:"quarterly",ttm:"ttm"}[window];
    const key = [cik,period_type,period_end,field,calculation,asOf,version];
    metrics.push({key,cik,period_type,period_end,metric:field,calculation,as_of:asOf,formula_version:version,
      start_date,end_date:period_end,currency:"USD",unit,input_ids:point.ids,decision_refs:point.refs,
      status:point.reason ? "held" : "source_review",reason:point.reason,
      review_value:point.value,value:null,exportable:false});
  }

  const series = {};
  for (const field of Object.keys(tags)) {
    const isCash = field===cash || field===capex;
    const v = series[field] = {};
    for (const w of ["fy20","fy22","fy24","fy","oldNine","q1","half","nine"])
      v[w] = select(field,w);
    if (isCash) {
      v.oldQ3 = minus(v.oldNine,select(field,"oldHalf"));
      v.q2 = minus(v.half,v.q1);
      v.q3 = minus(v.nine,v.half);
    } else {
      for (const w of ["oldQ3","q2","q3"]) v[w] = select(field,w);
    }
    const chain = [v.fy,v.oldNine,v.q1,v.q2,v.half,v.q3,v.nine];
    const hold = chain.find(x=>x.reason)?.reason;
    const h = hold ? null : v.q1.value+v.q2.value-v.half.value;
    const n = hold ? null : v.half.value+v.q3.value-v.nine.value;
    residuals[field] = {q1_plus_q2_less_half:h,half_plus_q3_less_nine:n,
                        test:isCash ? "derived_identity" : "reported_quarters"};
    const reason = hold || (h!==0 || n!==0 ? "quarter_sum_difference" : null);
    v.ttm = result(chain,reason ? null :
      v.fy.value-v.oldNine.value+v.q1.value+v.q2.value+v.q3.value,reason);
  }

  series[fcf] = {};
  for (const w of ["fy","fy24","fy22","fy20","q3","q2","oldQ3","ttm"]) {
    const spend = series[capex][w];
    check(spend.reason || spend.value>=0,"capex sign");
    series[fcf][w] = minus(series[cash][w],spend);
  }
  for (const [field,v] of Object.entries(series)) {
    for (const w of ["fy","q3","ttm"]) emit(field,w,"actual",v[w]);
    for (const [w,prior,calc,years] of [
      ["fy","fy24","yoy",1],["fy","fy24","cagr_1y",1],["fy","fy22","cagr_3y",3],
      ["fy","fy20","cagr_5y",5],["q3","oldQ3","yoy",1],["q3","q2","qoq",1]
    ]) emit(field,w,calc,rate(v[w],v[prior],years),"ratio");
  }
  for (const [field,name] of [["net_income","net_margin"],["operating_income","operating_margin"],[fcf,"fcf_margin"]]) {
    for (const w of ["fy","q3","ttm"]) {
      const a = series[field][w], b = series.revenue[w];
      const reason = b.reason || a.reason || (b.value<=0 ? "nonpositive_revenue" : null);
      emit(name,w,"actual",result([a,b],reason ? null : a.value/b.value,reason),"ratio");
    }
  }
  check(metrics.length===63 && new Set(metrics.map(x=>line(x.key))).size===63,"denominator");

  // Retain both amended and original actual-share observations, never infer split factors.
  const shares = [];
  d.fields.shares_outstanding.forEach((f,i) => {
    if (f.end<"2026-05-15" || f.taxonomy!=="dei" || f.tag!=="EntityCommonStockSharesOutstanding") return;
    check(f.unit==="shares" && f.val>0,"actual shares");
    shares.push(register("shares_outstanding",f,i));
  });
  const market = ["market_cap","price_to_sales","price_to_earnings","price_to_fcf","enterprise_value",
                  "ev_to_sales","ev_to_operating_income"].map(metric=>({
    cik,as_of:asOf,metric,value:null,exportable:false,share_observations:shares,
    reasons:["no_matched_authorized_price","unverified_split_basis",
      ...(/^(ev_|enterprise)/.test(metric) ? ["unverified_ev_components"] : [])]
  }));
  const forward = ["issued_guidance","authorized_consensus","proprietary_scenario"].map(layer=>({
    cik,as_of:asOf,layer,vintage:null,value:null,exportable:false,
    reason:layer==="proprietary_scenario" ? "unapproved_model_inputs" : "no_authorized_vintage_in_batch"
  }));
  return {version,cik,as_of:asOf,issuer:d.entity_name,cache_sha256:pin,source_sha256:d.source_sha256,
    ordinal_basis:"1-based within fields[field]. Only selected IDs are inputs. Decision refs also cover holds and rejected vintages.",
    source_url:d.source_url,retrieved_at:d.retrieved_at,tags,periods,catalog,evidence,decisions,residuals,
    metrics,market,forward,statement_binding:"pending_filed_table_and_sql",admitted:0,approved:false};
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [path,out,...rest] = process.argv.slice(2);
  check(out && !rest.length,"COMPANY_GZ OUT");
  const data = line(build(readFileSync(path)));
  writeFileSync(out,data,{mode:0o600,flag:"wx"});
  console.log(sha(data));
}

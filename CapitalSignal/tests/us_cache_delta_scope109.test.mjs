// Node 20+ tests/us_cache_delta_scope109.test.mjs data/fundamentals/companyfacts/0001938338.json.gz
import {build} from "../scripts/us_cache_delta_scope109.mjs";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";

let passed = 0;
function expect(ok,label) {
  if (!ok) throw new Error(label);
  passed++;
}
const bytes = readFileSync(process.argv[2]);
const p = build(bytes);
const digest = createHash("sha256").update(JSON.stringify(p)+"\n").digest("hex");
expect(digest==="d25199d78e98bfa06ce64d51e8a027be8f5523c53124ed4d0e15bdaf09a88d25","receipt");
const bad = Uint8Array.from(bytes);
bad[8] ^= 1;
let blocked = false;
try { build(bad); } catch(e) { blocked = e.message==="source digest"; }
expect(blocked,"wrong cache bytes");
const rows = p.metrics;
function find(type,metric,calculation="actual") {
  const matches = rows.filter(r=>r.period_type===type && r.metric===metric && r.calculation===calculation);
  if (matches.length!==1) throw new Error("key");
  return matches[0];
}
const q = (name,c)=>find("quarterly",name,c);
const fy = (name,c)=>find("annual",name,c);
const trail = name=>find("ttm",name);
const facts = r=>r.input_ids.map(id=>p.evidence[id]);
expect(Object.keys(p.evidence).length===167 && new Set(Object.values(p.evidence).map(f=>f.accn)).size===18,"facts");
expect(Object.keys(p.decisions).length===51 && Object.values(p.decisions).filter(x=>x.selected).length===35,"decisions");
expect(rows.length===63 && rows.filter(r=>r.status==="source_review").length===16,"population");
expect(rows.every(r=>r.value===null && !r.exportable && ((r.review_value===null)===!!r.reason)),"no grants");
expect(rows.every(r=>r.decision_refs.map(k=>p.decisions[k].selected).filter(Boolean).join()===r.input_ids.join()),"no stale input");
expect(rows.every(r=>r.input_ids.every(id=>p.evidence[id].unit==="USD" && p.evidence[id].filed<=r.as_of)),"units and dates");
expect(fy("net_income").review_value===-11550485 && facts(fy("net_income"))[0].form==="10-K/A","annual revision");
expect(p.decisions["net_income/fy"].ids.some(i=>p.evidence[i].val===-3147247),"superseded retained");
expect(facts(q("net_income","qoq")).map(x=>x.val).join()==="697242,534404","amended prior quarter");
expect(facts(q("net_income","qoq"))[1].accn==="0001477932-26-006379","Q2 amendment");
expect(q("net_income","yoy").reason==="sign_change","loss to profit");
expect(fy("operating_income","yoy").reason==="negative_growth_basis","loss base");
expect(fy("capital_expenditure","cagr_1y").review_value===307237/123052-1,"one year");
for (const calc of ["cagr_3y","cagr_5y"])
  expect(fy("capital_expenditure",calc).reason==="missing_comparable_period",calc);
expect(p.residuals.net_income.half_plus_q3_less_nine===-1 && p.residuals.operating_income.q1_plus_q2_less_half===-1,"intermediate residuals");
for (const field of ["operating_income","net_income"])
  expect(trail(field).reason==="quarter_sum_difference",field);
expect(trail("capital_expenditure").review_value===458282,"trailing purchases");
expect(facts(q("free_cash_flow")).map(x=>x.val).join()==="2082257,-1915640,196286,149622","cash bridge");
expect(q("free_cash_flow").review_value===3951233 && q("free_cash_flow","qoq").reason==="sign_change","FCF");
expect(trail("free_cash_flow").reason==="prior_nine_month_vintage_conflict","CFO vintage");
expect(rows.filter(r=>r.reason==="revenue_concept_conflict").length===18,"revenue and margins");
const actual = p.market[0].share_observations.map(i=>p.evidence[i]);
expect(actual.every(f=>f.tag==="EntityCommonStockSharesOutstanding") &&
       actual.filter(f=>f.end==="2026-08-13").map(f=>f.val).join()==="152136091,50712030","split unresolved");
expect(p.market.length===7 && p.market.every(r=>r.value===null && r.reasons.includes("unverified_split_basis")),"market");
expect(new Set(p.forward.map(r=>r.layer)).size===3 && p.forward.every(r=>r.value===null && !r.vintage && r.reason),"vintage");
console.log({passed,digest});

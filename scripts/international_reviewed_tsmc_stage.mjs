// Isolated reviewed foreign filing line normalization; no network or production write.
// Input schema: [statement,metric,source_label,source_page,2024_value,2025_value,unit?,sign_transform?].
// This bounded adapter is for the 2025 TSMC report only, not a generic XBRL parser.
// Printed page numbers independently reviewed in #84; footer follows the table.
const printedPages = Object.freeze({
  "current_assets": "F-5",
  "assets": "F-5",
  "property_plant_equipment": "F-5",
  "current_liabilities": "F-6",
  "liabilities": "F-6",
  "equity_attributable_to_parent": "F-6",
  "equity_including_noncontrolling": "F-6",
  "revenue": "F-7",
  "cost_of_revenue": "F-7",
  "gross_profit": "F-7",
  "research_and_development": "F-7",
  "operating_income": "F-7",
  "pretax_income": "F-7",
  "income_tax_expense": "F-7",
  "net_income_consolidated": "F-7",
  "net_income_attributable_to_parent": "F-8",
  "eps_basic": "F-8",
  "eps_diluted": "F-8",
  "operating_cash_flow": "F-11",
  "investing_cash_flow": "F-12",
  "capital_expenditure": "F-12",
  "financing_cash_flow": "F-13",
  "cash_fx_effect": "F-13",
  "cash_change": "F-13",
  "cash_begin": "F-13",
  "cash_end": "F-13"
});
function normalize(meta,input){
 const rows=[];const seen=new Set();
 for(const [statement,metric,source_label,source_page,v24,v25,unit="TWD",sign="as_filed"] of input){
  if(!Object.prototype.hasOwnProperty.call(printedPages,metric)||source_page!==printedPages[metric])throw Error("unverified printed source page for "+metric);
  if(!["TWD","TWD/shares"].includes(unit)||!["income","balance","cashflow"].includes(statement))throw Error("invalid row unit/statement");
  for(const [year,display] of [[2024,v24],[2025,v25]]){
   if(!/^-?\d+\.\d+$/.test(display))throw Error("invalid filed numeric string");
   const scale=unit==="TWD"?1000000:1;
   let value=scale===1?Number(display):Math.round(Number(display)*scale);
   if(!Number.isFinite(value)|| (scale===1000000&&!Number.isSafeInteger(value)))throw Error("invalid scaled value");
   if(sign==="payment_positive"){if(value>0)throw Error("unexpected payment sign");value=-value}
   const start_date=statement==="balance"?"":`${year}-01-01`;
   const end_date=`${year}-12-31`;
   const key=[meta.cik,metric,unit,start_date,end_date,meta.accession].join("|");if(seen.has(key))throw Error("duplicate row");seen.add(key);
   rows.push({...meta,statement,metric,source_label,source_page,source_display_value:display,source_scale:scale,unit,value,sign_transform:sign,start_date,end_date,fiscal_year:year,fiscal_period:"FY",observation_role:year===meta.filing_fiscal_year?"current":"comparative",requires_reviewed_line_bridge:true});
  }
 }
 return rows
}
function reconcile(rows){
 let checks=[];
 for(const year of [2024,2025]){
  const get=m=>{const r=rows.find(r=>r.fiscal_year===year&&r.metric===m);if(!r)throw Error("missing "+m);return r.value};
  const near=(name,a,b,tol=100000)=>{if(Math.abs(a-b)>tol)throw Error(name+" "+year+" difference "+(a-b));checks.push({year,check:name,difference:a-b,tolerance:tol})};
  near("assets=liabilities+total equity",get("assets"),get("liabilities")+get("equity_including_noncontrolling"));
  near("revenue-cost=gross profit",get("revenue")-get("cost_of_revenue"),get("gross_profit"));
  near("pretax-tax=consolidated net income",get("pretax_income")-get("income_tax_expense"),get("net_income_consolidated"));
  near("three cash flow categories+FX=change",get("operating_cash_flow")+get("investing_cash_flow")+get("financing_cash_flow")+get("cash_fx_effect"),get("cash_change"));
  near("opening cash+change=closing cash",get("cash_begin")+get("cash_change"),get("cash_end"));
 }
 return checks
}
export { normalize, reconcile };

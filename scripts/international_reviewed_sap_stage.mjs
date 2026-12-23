function buildSapStage() {
  const groups = {
    income: [
      ["revenue","Total revenue","36800","34176"],
      ["gross_profit","Gross profit","26814","24932"],
      ["operating_income","Operating profit","9617","4665"],
      ["pretax_income","Profit before tax from continuing operations","10270","4764"],
      ["net_income_consolidated","Profit after tax (continuing and discontinued operations)","7326","3150"],
      ["net_income_attributable_to_parent","Attributable to owners of parent (continuing and discontinued operations)","7161","3124"],
      ["eps_basic","Earnings per share, basic (in €), continuing and discontinued operations","6.14","2.68"],
      ["eps_diluted","Earnings per share, diluted (in €), continuing and discontinued operations","6.10","2.65"]
    ],
    balance: [
      ["current_assets","Total current assets","20256","21401"],
      ["assets","Total assets","70362","74237"],
      ["property_plant_equipment","Property, plant, and equipment","4497","4493"],
      ["current_liabilities","Total current liabilities","17416","19082"],
      ["liabilities","Total liabilities","25288","28431"],
      ["equity_attributable_to_parent","Equity attributable to owners of parent","44586","45438"],
      ["equity_including_noncontrolling","Total equity","45073","45806"]
    ],
    cashflow: [
      ["operating_cash_flow","Net cash flows from operating activities (continuing and discontinued operations)","9156","5207"],
      ["investing_cash_flow","Net cash flows from investing activities (continuing and discontinued operations)","-965","-93"],
      ["financing_cash_flow","Net cash flows from financing activities (continuing and discontinued operations)","-8745","-3961"],
      ["cash_fx_effect","Effect of foreign currency rates on cash and cash equivalents","-836","333"],
      ["cash_change","Net increase/decrease in cash and cash equivalents","-1390","1485"],
      ["cash_begin","Cash and cash equivalents at the beginning of the period","9609","8124"],
      ["cash_end","Cash and cash equivalents at the end of the period","8220","9609"]
    ]
  };
  const source="https://www.sec.gov/Archives/edgar/data/1000184/000110465926020058/";
  const pages={income:"F-5",balance:"F-7",cashflow:"F-9"};
  const rows=[];
  for (const [statement, lines] of Object.entries(groups)) for(const [metric,label,current,prior] of lines) for(const [year,display] of [[2025,current],[2024,prior]]) {
    const eps=metric.startsWith("eps_"), scale=eps?1:1000000;
    if(!/^-?\d+(?:\.\d+)?$/.test(display)) throw Error("bad display");
    rows.push({cik:"0001000184",entity_name:"SAP SE",country:"DE",accession:"0001104659-26-020058",form:"20-F",filed:"2026-02-26",accepted_at:"2026-02-26 07:01:22",accepted_at_timezone:"EDGAR displayed time; timezone not specified on source index",filing_period_end:"2025-12-31",filing_fiscal_year:2025,filing_fiscal_period:"FY",source_url:source+"sap-20251231x20f.htm",filing_index_url:source+"0001104659-26-020058-index.htm",accounting_standard:"IFRS as issued by IASB; also EU-endorsed IFRS",currency:"EUR",scope:"consolidated",source_type:"reviewed_filed_table_row",xbrl_taxonomy:null,xbrl_tag:null,restatement_status:statement==="cashflow"&&year===2024?"comparative presentation amended for interest paid/received classification per F-9 footnote 3 and Note IN.1; not an error restatement claim":"as presented in this accession; prior vintage not compared",statement,metric,source_label:label,source_page:pages[statement],source_display_value:display,source_scale:scale,unit:eps?"EUR/shares":"EUR",value:Number(display)*scale,sign_transform:"as_filed",start_date:statement==="balance"?"":year+"-01-01",end_date:year+"-12-31",fiscal_year:year,fiscal_period:"FY",observation_role:year===2025?"current":"comparative",requires_reviewed_line_bridge:true});
  }
  const keys=new Set(rows.map(r=>r.metric+":"+r.end_date));
  if(keys.size!==rows.length||rows.length!==44) throw Error("row uniqueness");
  const checks=[];
  const add=(year,check,difference,tolerance=1000000)=>{if(Math.abs(difference)>tolerance)throw Error(check+" failed");checks.push({year,check,difference,tolerance})};
  for(const year of [2025,2024]){
    const a=Object.fromEntries(rows.filter(r=>r.fiscal_year===year).map(r=>[r.metric,r.value]));
    const grossCost=year===2025?-9986000000:-9243000000;
    const tax=year===2025?-2944000000:-1614000000;
    add(year,"revenue plus signed cost equals gross profit",a.revenue+grossCost-a.gross_profit);
    add(year,"pretax plus signed tax equals total net income (discontinued zero)",a.pretax_income+tax-a.net_income_consolidated);
    add(year,"assets equals liabilities plus equity",a.assets-a.liabilities-a.equity_including_noncontrolling);
    add(year,"three cash categories plus FX equals change",a.operating_cash_flow+a.investing_cash_flow+a.financing_cash_flow+a.cash_fx_effect-a.cash_change);
    add(year,"opening cash plus change equals closing cash",a.cash_begin+a.cash_change-a.cash_end);
  }
  return {schema_version:1,stage:"reviewed_filed_line_candidate_not_production",source_inventory:{reviewed_issuer_denominator:1,reviewed_issuers:1,global_denominator:null,global_denominator_target:"2027-01-05",scope:"One German foreign SEC issuer with confirmed filtered-cache gap; not German/global coverage."},checkpoint:{cik:"0001000184",accession:"0001104659-26-020058",cache_blob_sha:"bb1d2ad172556a50f3c7106b915a3dbf8cdb04c4",cache_retrieved_at:"2026-12-22T17:22:31.025344+00:00",cache_financial_statement_observations:0,cache_dei_share_observations:9,source_status:"original 20-F printed statements F-5/F-7/F-9 and SEC filing index reviewed; no raw XBRL tags verified"},qa:{row_count:rows.length,periods:["2024-12-31","2025-12-31"],statement_types:["income","balance","cashflow"],native_currency:"EUR",checks,rounding_policy:"Source reports figures rounded to EUR millions; 1 million tolerance for these specific reconciliations; never force residuals to zero.",withheld_source_lines:[{metric:"cost_of_revenue",page:"F-5",display_2025:-9986,display_2024:-9243,reason:"signed expense; bridge lacks explicit expense-positive transform"},{metric:"research_and_development",page:"F-5",display_2025:-6633,display_2024:-6514,reason:"signed expense; bridge lacks explicit expense-positive transform"},{metric:"income_tax_expense",page:"F-5",display_2025:-2944,display_2024:-1614,reason:"signed expense; bridge lacks explicit expense-positive transform"},{metric:"capital_expenditure",page:"F-9",display_2025:-739,display_2024:-797,reason:"includes intangible and PPE purchases; scope must be reviewed before canonical capex/FCF"}]},integration:{target_issue:84,contract:"Reviewed-filed-line bridge #124; native EUR; independent digest approval required; EPS ordinary shares not ADR conversion; pretax continuing operations with zero discontinued income in staged periods; cash-flow 2024 presentation amended in 2025 accession; no earlier vintage or production promotion inferred.",target_date:"2027-01-26",production_verified:false},rows};
}
export { buildSapStage };

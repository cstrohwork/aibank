// Offline #227 preparation only. Input, selection, inventory and preview stay private.
// Never use Scope97 preview as a fallback. #84 must authenticate all pins externally.
import {createHash} from "node:crypto";
import {bindStatements} from "./us_statement_contract_scope96.mjs";

const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const encode = x => Buffer.from(JSON.stringify(x)+"\n");
const schema = "cs227-statement-slice-98.1";
const section = new Map();
for (const [name,metrics] of Object.entries({
  balance_sheet: [
    "accounts_payable","accounts_receivable","assets","cash_and_equivalents","current_assets",
    "current_liabilities","current_long_term_debt","equity","goodwill","inventory","liabilities",
    "long_term_debt","property_plant_equipment","retained_earnings","shares_outstanding"
  ],
  income_statement: [
    "cost_of_revenue","dividends_per_share","eps_basic","eps_diluted","gross_profit",
    "income_tax_expense","interest_expense","net_income","operating_income","pretax_income",
    "research_and_development","revenue","selling_general_administrative","weighted_average_diluted_shares"
  ],
  cash_flow: [
    "capital_expenditure","depreciation_amortization","dividends_paid","financing_cash_flow",
    "investing_cash_flow","operating_cash_flow","share_repurchases"
  ]
})) for (const metric of metrics) section.set(metric,name);

const summary = new Set(["assets","current_assets","eps_diluted","equity","liabilities",
  "long_term_debt","operating_income","revenue","operating_cash_flow","cash_and_equivalents",
  "current_liabilities","net_income","current_long_term_debt","gross_profit","capital_expenditure"]);

function check(ok, reason) {
  if (!ok) throw new Error(reason);
}

function validPath({path,key},panel) {
  const [cik,frequency,end,metric] = key;
  const [root,group,field,slot,index] = path;
  const typed = n => Number.isSafeInteger(n) && n>=0;
  if (cik!==panel.cik || frequency!==panel.frequency || !section.has(metric)) return false;
  if (root==="summary") return end===panel.end && path.length===3 &&
    ["observations","facts"].includes(group) && field===metric && summary.has(metric);
  if (path.length!==5 || group!=="statements" || field!==section.get(metric)) return false;
  if (root==="normalized") return end===panel.end && typed(slot) && index==="observation";
  return root==="statement_history" && slot===metric && typed(index) && panel.periods[index]===end;
}

function reconcile(cell,facts) {
  const {key,path,value,unit,start,method,sources,corroboration} = cell;
  const [cik,frequency,end,metric] = key;
  const cash = section.get(metric)==="cash_flow";
  const difference = method==="cumulative_difference";
  const expectedUnit = ["eps_basic","eps_diluted","dividends_per_share"].includes(metric) ?
    "USD/shares" : ["shares_outstanding","weighted_average_diluted_shares"].includes(metric) ?
    "shares" : "USD";
  check(Number.isFinite(value) && unit===expectedUnit && !corroboration &&
    (method==="reported" || (cash && frequency==="quarterly" &&
    (difference || method==="reported_discrete"))) && sources.length===(difference?2:1),"shape");
  const inputs = sources.map(({id})=>facts[id]);
  for (const f of inputs) {
    check(f.cik===cik && f.metric===metric && f.unit===unit && Number.isFinite(f.value) &&
      f.taxonomy==="us-gaap" && /^\d{10}-\d{2}-\d{6}$/.test(f.accession) &&
      f.source_url==="https://data.sec.gov/api/xbrl/companyfacts/CIK"+cik+".json","fact");
  }
  const [a,b] = inputs;
  check(a.end_date===end,"period end");
  if (difference) {
    check(Number.isSafeInteger(a.value) && Number.isSafeInteger(b.value) &&
      Number.isSafeInteger(value) && a.value-b.value===value && a.tag===b.tag &&
      a.start_date && a.start_date===b.start_date && b.start_date<=b.end_date &&
      Date.parse(b.end_date)+86400000===Date.parse(start),"cash bridge");
  } else {
    check(a.value===value && a.start_date===start,"reported amount");
  }
  const days = (Date.parse(end)-Date.parse(start))/86400000+1;
  check(section.get(metric)==="balance_sheet" ? start==="" :
    frequency==="annual" ? [364,365,366,371].includes(days) : [90,91,92].includes(days),"duration");
  const refs = inputs.map(({accession,filed,form,taxonomy,tag,start_date,end_date,unit,source_url})=>
    ({accession,filed,form,taxonomy,tag,start_date,end_date,unit,source_url}));
  return {key,path,value,unit,start,method,sources:refs,corroboration:null};
}

export async function prepareStatements(entries,trust) {
  // Snapshot once, including duplicates. Bind this exact copy before reading facts.
  const files = [];
  let size = 0;
  for (const [name,body] of entries) {
    check(files.length<15 && body instanceof Uint8Array &&
      (size+=body.byteLength)<=4290789,"input size");
    files.push([name,Buffer.from(body)]);
  }
  const contract = await bindStatements(files,trust);
  const facts = JSON.parse(new Map(files).get("sources.json"));
  const ledger = [], groups = [], ids = new Set();
  let vetoes = 0;
  for (const cik of ["0000064040","0000320193","0001045810","0001418135"]) {
    for (const frequency of ["annual","quarterly"]) {
      const panel = contract.panel(cik,frequency);
      const header = {cik,frequency,end:panel.end,history_end:panel.history_end};
      const candidates = [];
      groups.push({header,candidates});
      for (const cell of panel.cells) {
        const {key,path,status,reason} = cell;
        check(cell.exportable===false,"export");
        if (status!=="statement_only") {
          check(cell.value===null && reason,"denied");
          ledger.push({key,path,status,reason,id:null});
          continue;
        }
        if (!validPath(cell,panel)) {
          check(["summary","statement_history"].includes(path[0]) && path[1]==="derived",
            "unknown statement path");
          ledger.push({key,path,status:"deny_derived",reason:"separate_metric_review_required",id:null});
          vetoes++;
          continue;
        }
        const row = reconcile(cell,facts);
        // Retain exact reviewed projection IDs. Selection, ledger and body are new.
        const id = sha(encode({schema:"cs227-statement-slice-97.1",receipt:contract.receipt,header,row}));
        check(!ids.has(id),"duplicate projection");
        ids.add(id);
        ledger.push({key,path,status,reason:null,id});
        candidates.push({id,row});
      }
    }
  }
  check(ledger.length===4004 && ids.size===2372 && vetoes===512,"scope");
  const inventory = encode(ledger);
  const inventoryHash = sha(inventory);

  function preview(bytes,pins) {
    check(bytes instanceof Uint8Array && bytes.byteLength<=250000,"selection");
    const raw = Buffer.from(bytes);
    check(sha(raw)===pins?.selection && pins.inventory===inventoryHash,"selection pin");
    const {audience,release,cells} = JSON.parse(raw.toString("utf8"));
    check(typeof audience==="string" && /^[a-zA-Z0-9_-]{1,64}$/.test(audience) &&
      audience===pins.audience && typeof release==="string" &&
      /^[0-9a-f]{64}$/.test(release) && release===pins.release,"context");
    check(Array.isArray(cells) && cells.length>0 && cells.length<=ids.size &&
      cells.every((id,i)=>ids.has(id) && (!i || cells[i-1]<id)),"statement policy");
    check(raw.equals(encode({schema:"cs227-selection-98.1",audience,release,
      inventory:inventoryHash,cells})),"canonical selection");
    const eligible = new Set(cells);
    const panels = [];
    for (const {header,candidates} of groups) {
      const rows = candidates.filter(c=>eligible.has(c.id)).map(c=>c.row);
      if (rows.length) panels.push({...header,cells:rows});
    }
    return encode({schema,audience,release,panels});
  }

  function verify(selection,artifact,pins) {
    const expected = preview(selection,pins);
    check(artifact instanceof Uint8Array && artifact.byteLength===expected.length &&
      sha(expected)===pins.artifact && expected.equals(Buffer.from(artifact)),"artifact");
    return sha(expected);
  }
  return Object.freeze({inventory:()=>Buffer.from(inventory),
    empty:()=>encode({schema,panels:[]}),preview,verify});
}

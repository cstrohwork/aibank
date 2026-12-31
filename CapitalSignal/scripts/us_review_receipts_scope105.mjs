// Offline reproducible bytes for review only. No authority, export or host binding.
import {createHash} from "node:crypto";
import {lstatSync,readFileSync,readdirSync,mkdirSync,writeFileSync} from "node:fs";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {prepareStatements} from "./us_statement_policy_scope98.mjs";
import {prepareMetrics} from "./us_metric_selection_scope101.mjs";

const sha = x => createHash("sha256").update(x).digest("hex");
const encode = x => Buffer.from(JSON.stringify(x)+"\n");
function load(dir,limit,cap) {
  const names = readdirSync(dir).sort();
  check(names.length<=limit,"file limit");
  let remaining = cap;
  return new Map(names.map(name=>{
    const path = join(dir,name);
    const stat = lstatSync(path);
    check(stat.isFile() && stat.size<=remaining,"file bounds");
    const data = readFileSync(path);
    check(data.length===stat.size,"file changed");
    remaining-=data.length;
    return [name,data];
  }));
}
const prior = "c0b9150904d6bd64e85e4bf1c798dbce6693081c1e5935d8bcc35c4823f88ba9";
const proof = "d7e7af6b5dc2f7f2735c6b4c96778e3eb182a3aba6e89ca948d5b95e13cf5a6e";
const audience = "offline_issuer_review_only";
const schema = "cs227-offline-review-105.1";
const receiptPin = "6abc0b1be76ffd6948df7d3ca34c0c0a616ce307a282725e18f5ebb91360bb88";

function check(ok,msg) {
  if (!ok) throw new Error(msg);
}

// One canonical subset per issuer. No external selection, role or expected digest.
async function build(pack,policy,facts) {
  const meta = readFileSync(new URL("../validation/2026-12-31-us-metric-selection-scope101.json",import.meta.url));
  check(sha(meta)===prior && sha(facts)===proof,"review inputs");
  const {trust,inventory,totals} = JSON.parse(meta);
  const {issuers,sql,current,revision} = JSON.parse(facts);
  check(sql===trust.input.generation.sha256 && revision===trust.input.generation.source_revision,"SQL");
  const statements = await prepareStatements(pack,trust.input);
  const metrics = await prepareMetrics(pack,policy,trust);
  const history = sha(statements.inventory());
  const ledger = metrics.inventory();
  check(sha(ledger)===inventory,"inventory");
  const rows = JSON.parse(ledger);
  const outputs = new Map([["facts.json",facts],["decisions.json",policy.get("decisions.json")],
    ["market_holds.json",pack.get("market_holds.json")],["forward_holds.json",pack.get("forward_holds.json")]]);
  const subsets = [];
  for (const [cik,source] of Object.entries(issuers)) {
    const selected = rows.filter(x=>x.key[0]===cik && x.id);
    const held = rows.filter(x=>x.key[0]===cik && !x.id);
    check(selected.length===totals[cik].review && held.length===totals[cik].held &&
      held.every(x=>x.reason && !x.statements.length),"denominators");
    const ids = selected.map(x=>x.id).sort();
    const cells = [...new Set(selected.flatMap(x=>x.statements))].sort();
    check(JSON.stringify(cells)===JSON.stringify(Object.keys(source.cells).sort()),"fact set");
    const release = sha(encode({schema,cik,audience,prior,proof,sql,current,inventory,history}));
    const chosen = encode({schema:"cs227-selection-98.1",audience,release,inventory:history,cells});
    const body = statements.preview(chosen,{selection:sha(chosen),inventory:history,audience,release});
    const context = {cik,audience,release,inventory,statementSelection:sha(chosen),statementBody:sha(body)};
    const selection = encode({schema:"cs227-metric-selection-101.1",...context,metrics:ids});
    const pins = {...context,metricSelection:sha(selection)};
    const metric = metrics.preview(chosen,body,selection,pins);
    const metricBody = sha(metric);
    metrics.verify(chosen,body,selection,metric,{...pins,metricBody});
    subsets.push({...pins,metricBody,review:ids.length,held:held.length,cells:cells.length,
      facts:Object.keys(source.facts).length});
    outputs.set(cik+".statement-selection.json",chosen);
    outputs.set(cik+".statement-body.json",body);
    outputs.set(cik+".metric-selection.json",selection);
    outputs.set(cik+".metric-body.json",metric);
  }
  const files = Object.fromEntries([...outputs].map(([name,data])=>[name,sha(data)]));
  const receipt = encode({schema,prior,proof,sql,current,history,inventory,subsets,files,
    approved:false,grants:[],admitted:0,exports:0});
  check(sha(receipt)===receiptPin,"projection drift");
  outputs.set("receipt.json",receipt);
  return outputs;
}

// Always reject additional files and self-consistent replacements of a receipt.
export function verifyOffline(dir) {
  const files = load(dir,21,1000000);
  const raw = files.get("receipt.json");
  check(raw && sha(raw)===receiptPin,"receipt");
  const expected = JSON.parse(raw).files;
  check(files.size===Object.keys(expected).length+1,"file count");
  for (const [name,digest] of Object.entries(expected)) {
    check(files.has(name) && sha(files.get(name))===digest,"payload "+name);
  }
  return receiptPin;
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [pack,policy,proofPath,out] = process.argv.slice(2);
  const files = await build(load(pack,15,4290789),load(policy,4,1000000),readFileSync(proofPath));
  mkdirSync(out,{mode:0o700});
  for (const [name,bytes] of files)
    writeFileSync(join(out,name),bytes,{mode:0o600,flag:"wx"});
  console.log(verifyOffline(out));
}

// Private offline build only. Never bundle this module, the ledger, the selection,
// or any Scope95 inputs. The caller must authenticate all trust pins independently.
import {createHash} from "node:crypto";
import {bindStatements} from "./us_statement_contract_scope96.mjs";

const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const encode = x => Buffer.from(JSON.stringify(x)+"\n");
const schema = "cs227-statement-slice-97.1";
const digest = x => typeof x==="string" && /^[0-9a-f]{64}$/.test(x);

function check(ok, why) {
  if (!ok) throw new Error(why);
}

function reference({accession,filed,form,taxonomy,tag,start_date,end_date,unit,source_url},cik) {
  check(source_url==="https://data.sec.gov/api/xbrl/companyfacts/CIK"+cik+".json" &&
    /^\d{10}-\d{2}-\d{6}$/.test(accession),"source link");
  return {accession,filed,form,taxonomy,tag,start_date,end_date,unit,source_url};
}

function project(cell) {
  const {key,path,value,unit,start,method,sources,corroboration} = cell;
  check(cell.status==="statement_only" && Number.isFinite(value) &&
    sources.length>0 && cell.exportable===false,"non-statement");
  const cite = ref => reference(ref,key[0]);
  return {key,path,value,unit,start,method,sources:sources.map(cite),
    corroboration:corroboration ? cite(corroboration) : null};
}

export async function prepareReview(entries, trust) {
  const contract = await bindStatements(entries,trust);
  const ledger = [], groups = [], ids = new Set();
  for (const cik of ["0000064040","0000320193","0001045810","0001418135"]) {
    for (const frequency of ["annual","quarterly"]) {
      const {end,history_end,cells} = contract.panel(cik,frequency);
      const header = {cik,frequency,end,history_end};
      const candidates = [];
      groups.push({header,candidates});
      for (const cell of cells) {
        const {key,path,status,reason} = cell;
        let id = null;
        if (status==="statement_only") {
          const row = project(cell);
          id = sha(encode({schema,receipt:contract.receipt,header,row}));
          check(!ids.has(id),"duplicate projection");
          ids.add(id);
          candidates.push({id,row});
        } else {
          check(cell.value===null && reason,"denied");
        }
        ledger.push({key,path,status,reason:reason ?? null,id});
      }
    }
  }
  check(ledger.length===4004 && ids.size===2884,"scope");
  const inventory = encode(ledger);
  const inventoryHash = sha(inventory);

  // Private proposal. A separately authenticated selection must bind the audience,
  // release SHA-256 and exact ledger. Reject noncanonical or ambiguous JSON.
  function preview(bytes,pins) {
    check(bytes instanceof Uint8Array && bytes.byteLength<=250000,"selection bytes");
    const raw = Buffer.from(bytes);
    check(sha(raw)===pins?.selection,"selection pin");
    const {audience,release,cells} = JSON.parse(raw.toString("utf8"));
    check(typeof audience==="string" && /^[a-zA-Z0-9_-]{1,64}$/.test(audience) &&
      audience===pins.audience && digest(release) && release===pins.release,"context");
    check(Array.isArray(cells) && cells.length>0 && cells.length<=ids.size &&
      cells.every((id,i)=>ids.has(id) && (!i || cells[i-1]<id)),"selected ids");
    check(raw.equals(encode({schema:"cs227-selection-97.1",audience,release,
      inventory:inventoryHash,cells})),"selection encoding");
    const selected = new Set(cells);
    const panels = [];
    for (const {header,candidates} of groups) {
      const rows = candidates.filter(x=>selected.has(x.id)).map(x=>x.row);
      if (rows.length) panels.push({...header,cells:rows});
    }
    return encode({schema,audience,release,panels});
  }

  // Final byte comparison only. Does not issue a grant or authorize export.
  function verify(selection,artifact,pins) {
    const expected = preview(selection,pins);
    check(artifact instanceof Uint8Array && artifact.byteLength===expected.length &&
      sha(expected)===pins.artifact && expected.equals(Buffer.from(artifact)),"artifact");
    return sha(expected);
  }

  return Object.freeze({
    inventory:()=>Buffer.from(inventory),
    empty:()=>encode({schema,panels:[]}),
    preview,verify
  });
}

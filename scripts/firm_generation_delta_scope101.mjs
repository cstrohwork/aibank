// Scope101. Firm-only offline projection for the two source cohorts at the #593 boundary.
// node scripts/firm_generation_delta_scope101.mjs OLD_MANIFEST NEW_MANIFEST DIR OUT [CLOCKS]
// DIR = CapitalSignal/data/history/normalized/13f from 1a1da188. Outputs are private.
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

const previous = "f3a3c6f558f858aa786d5543b295be522537dcb35e745648675b50ff6f914a49"; // 648daaee
const latest = "69abeb4fad837fbf214fbd28db84eb92ceb90022281ce764884b7a5d8e70c51c"; // 1a1da188
const clockPin = "7564b969c620823575045dad2b608180aa8a17cab174e01e3c3ea9a5dfe9710f";
const files = [
  ["0001398344-26-022257","0001670322","2026-06-30",14,"14dbe9ac87fc8ecab8dd03af01fd01a057447a926c2d9b60b35022bcde1b0b20"],
  ["0001398344-26-022269","0001670322","2026-09-30",14,"1a398dd51f52c8b5181727626af0f2e9764602668a4c1502a6eff80b7a80dbcc"],
  ["0002170497-26-000001","0002170497","2025-12-31",75,"c087dd53e341caef851521948ea0a130f67ebd87424c209faec79b8b1911c190"],
  ["0002170497-26-000002","0002170497","2026-03-31",73,"2b27978164ed6d777f3376b536ba8d7a178558f6ae5dbc209e92cce643061a86"],
  ["0002170497-26-000003","0002170497","2026-06-30",79,"87f8cd0401909e48be288f0bd1b5f00c5b024d2130fd993ae0ff2404d1e19597"],
  ["0002170497-26-000004","0002170497","2026-09-30",84,"5dcf6f949a887d4397698d5760606bc34c137a245cc86bd2915952188a0e26ca"]
];
const period = "2026-09-30";
const cols = "security_id issuer_name reporter_id reporter_name shares value_usd accession source_row filing_date source_url report_period";
const equal = (a,b) => line(a) === line(b);
const key = row => row[6]+"/"+row[7];

function generation(path, pin) {
  const m = pinned(readFileSync(path), pin);
  const asset = m.assets["ownership-firm.parquet"];
  check(m.columns.join(" ") === "lane "+cols && m.report_period === period &&
        m.published.firm.position_rows === asset.rows && asset.rows === m.outcomes_firm.published, "manifest");
  return {manifest:pin, source:m.source_revision, tuple:["firm",m.tag,period,asset.sha256],
          counts:m.published.firm};
}

function cusipOK(id) {
  if (!/^[0-9A-Z*@#]{8}[0-9]$/.test(id) || id === "000000000") return false;
  const digits = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#";
  return [...id].reduce((sum,c,i) => {
    const n = digits.indexOf(c)*(1+i%2);
    return sum + Math.floor(n/10) + n%10;
  },0)%10 === 0;
}

function decimal(value) {
  check(/^[1-9][0-9]{0,25}$/.test(String(value)), "quantity or USD");
  return String(value)+".000000000000";
}

function rowsFor(d, [a,cik,date,n]) {
  check(d.accession === a && d.cik === cik && d.manager_cik === cik && d.manager_name &&
        d.source === "https://www.sec.gov/Archives/edgar/data/"+Number(cik)+"/"+a+".txt" &&
        d.form === "13F-HR" && !d.amendment_type && d.value_unit === "USD" &&
        d.filing_date === "2026-12-28" && d.report_date === date && d.holdings.length === n, "filing");
  if (date !== period) return [];
  return d.holdings.map((h,i) => {
    check(cusipOK(h.cusip) && h.share_type === "SH" && !h.put_call && h.issuer && h.class &&
          Number.isSafeInteger(h.value_usd) && typeof h.shares === "string", "position");
    return ["cusip:"+h.cusip,h.issuer,"cik:"+cik,d.manager_name,decimal(h.shares),
            decimal(h.value_usd),a,i+1,d.filing_date,d.source,date];
  });
}

// Scope97 private input. Do not promote a filing day to an SEC acceptance timestamp.
function readClocks(path, rows) {
  const clocks = new Map();
  if (!path) return clocks;
  const raw = readFileSync(path);
  check(sha(raw) === clockPin, "clock digest");
  for (const s of raw.toString().trimEnd().split("\n")) {
    const c = JSON.parse(s);
    const k = c.accession+"/"+c.source_row;
    check(!clocks.has(k) && c.domain === "firm" && c.portfolio_date === period &&
          c.sec_accepted_at && c.raw_sha256, "clock identity");
    clocks.set(k,c);
  }
  check(clocks.size === rows.length, "clock denominator");
  for (const row of rows) {
    const c = clocks.get(key(row));
    check(c && c.reporter_id === row[2] && c.security_id === row[0] && c.filing_date === row[8] &&
          c.position_first_public_filed_on === row[8] && c.position_latest_public_update_on === row[8],
          "clock mismatch");
  }
  return clocks;
}

function project(rows, fields) {
  return [...rows].sort((a,b) => {
    for (const i of fields) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
  });
}
const axes = {source_key:[6,7], by_reporter:[2,0,6,7], by_security:[0,2,6,7]};

// Read-only query templates for the #593 positions schema. No DB is opened.
// Require all cohort rows via either identity so a swapped accession cannot disappear.
function templates(rows) {
  const ids = i => [...new Set(rows.map(r => r[i]))];
  const bindings = [...ids(2),...ids(6)];
  check(bindings.length === 4, "cohort keys");
  const queries = {};
  for (const [axis,order] of Object.entries(axes)) {
    queries[axis] = "SELECT "+cols.replaceAll(" ",",")+" FROM positions INDEXED BY "+axis+
      " WHERE reporter_id IN (?,?) OR accession IN (?,?) ORDER BY "+order.map(i=>cols.split(" ")[i]).join(",");
  }
  return {bindings,queries, generation:"SELECT domain,tag,period,source_sha256 FROM generation",
          counts:"SELECT count(*),count(DISTINCT security_id),count(DISTINCT reporter_id),count(DISTINCT accession) FROM positions"};
}

export function build(before, after, dir, clockFile) {
  const old = generation(before,previous), current = generation(after,latest);
  const ledger = [], rows = [], titles = new Map();
  for (const pin of files) {
    const [accession,cik,date,n,digest] = pin;
    const doc = pinned(readFileSync(dir+"/"+accession+".json.gz"),digest,true);
    const part = rowsFor(doc,pin);
    ledger.push({accession,cik,portfolio_date:date,sha256:digest,source_rows:n,selected:part.length,
                 excluded:n-part.length,reason:part.length ? null : "outside_portfolio_period"});
    for (const r of part) {
      titles.set(key(r),doc.holdings[r[7]-1].class);
      rows.push(r);
    }
  }
  check(titles.size === 98 && rows.length === 98 &&
        ledger.reduce((n,r)=>n+r.excluded,0) === 241, "population");
  for (const [name,change] of Object.entries({position_rows:rows.length,filing_count:2,reporter_count:2,security_count:0}))
    check(current.counts[name]-old.counts[name] === change, "generation delta");
  const clocks = readClocks(clockFile,rows);
  const lineage = rows.map(r => {
    const c = clocks.get(key(r));
    return {key:key(r),row_sha256:sha(line(r)),reported_class:titles.get(key(r)),revision:"original",
      portfolio_date:r[10],filing_date:r[8],sec_accepted_at:c?.sec_accepted_at ?? null,
      first_public_filed_on:c?.position_first_public_filed_on ?? null,
      latest_public_update_on:c?.position_latest_public_update_on ?? null,
      raw_sha256:c?.raw_sha256 ?? null,effective_date:null,trade_date:null};
  });
  const index = Object.fromEntries(Object.entries(axes).map(([axis,fields]) =>
    [axis,project(rows,fields).map(key)]));
  return {version:101,domain:"firm",approved:false,admitted:0,physical_observed:false,old,current,
          ledger,clockPin,clock_rows:clocks.size,columns:cols.split(" "),rows,lineage,index,
          readback:templates(rows),rollback_expected:old.tuple};
}

// Compare privately collected query arrays including exact source-line order, types and multiplicity.
// This gate is scoped. Full snapshot, revision and denial checks remain with #75.
export function compare(before, after, dir, phases) {
  const packet = build(before,after,dir);
  check(Array.isArray(phases) && phases.length === 3, "phase count");
  for (const [i,m] of [packet.old,packet.current,packet.old].entries()) {
    const s = phases[i], c = m.counts;
    check(equal(s.generation,[m.tuple]) &&
          equal(s.counts,[[c.position_rows,c.security_count,c.reporter_count,c.filing_count]]), "generation");
    for (const [axis,order] of Object.entries(axes))
      check(equal(s[axis],i === 1 ? project(packet.rows,order) : []), axis);
  }
  return {compared:packet.rows.length,approved:false};
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [before,after,dir,out,clockFile,...rest] = process.argv.slice(2);
  check(out && !rest.length,"OLD NEW DIR OUT [CLOCKS]");
  const data = line(build(before,after,dir,clockFile));
  writeFileSync(out,data,{mode:0o600,flag:"wx"});
  console.log(sha(data));
}

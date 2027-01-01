// Private offline firm controls for #75. Never fetch, mutate, approve or serve.
// Positive controls are scoped to this proposed review only. A missing control
// requires a fresh review, never reinstatement of an excluded filing.
import {audit} from "./firm_preexclusion_scope118.mjs";
const main="4230b703c6dd5e18a73adee7acf3ed3c94a9ca52";
const manifest="69abeb4fad837fbf214fbd28db84eb92ceb90022281ce764884b7a5d8e70c51c";
const scope118="1d7e2ce90b3103bac6811d4447a4b843247d8fa853b92d24734204cc14c0d11f";
const transition="8a5e0f38280c76cb46bce7d3ba78a577a4026c305f1e18dceeec6d67b1657f27";
// Accession, Git blob, compressed and decoded SHA-256, CIK, count.
// Official acceptance clocks below are cited observations, never derived from filing day.
const pins=[
  [
    "0001419186-26-000008",
    "bcdfe19e8dc036c8e8eabef8a107983266a087ce",
    "ac43fc9f354967bcbbc77891f989ccde4a79a628f06a0e6938d5cf2db428631d",
    "ee0e915c5c8dfd6ffcf641ad0601fb4474b83b10bf2f65b901e0a4ffd874db2c",
    "0001419186",
    4033
  ],
  [
    "0001625244-26-000010",
    "d57fc6f83f6205b90a8f6ae3bde9b2220cdc9969",
    "fae51a3e389247557600c7c8eb62305ed3bbc0ea7b6b9ee042efe659c3160809",
    "03a543bf1654a3f1fcc83f7cdf0ce4f59e153380534b3b06704b2629eca58884",
    "0001625244",
    96
  ],
  [
    "0001398344-26-022269",
    "59dfaa6589247382a052a87e703f1f4e14a35561",
    "1a398dd51f52c8b5181727626af0f2e9764602668a4c1502a6eff80b7a80dbcc",
    "a4bca94256ef0484e4b397f307c00edce90f9ee5fde13ec88ff5919e5a5e5420",
    "0001670322",
    14
  ],
  [
    "0002170497-26-000004",
    "8dcf114772c8a6708014e9a6f4643cbfa3b28f15",
    "5dcf6f949a887d4397698d5760606bc34c137a245cc86bd2915952188a0e26ca",
    "20b835081dee0459652861019dea793bee00f823af42186c7b16dde4b456a245",
    "0002170497",
    84
  ]
];
const clocks=[null,null,"2026-12-28T13:41:42-05:00","2026-12-28T09:43:33-05:00"];
const dates=["2026-11-02","2026-11-04","2026-12-28","2026-12-28"];
const period="2026-09-30";
const columns="security_id issuer_name reporter_id reporter_name shares value_usd accession source_row filing_date source_url report_period".split(" ");
const axes={source:[6,7],by_security:[0,2,6,7],by_reporter:[2,0,6,7],export:[0,2,6,7]};
const check=(x,msg)=>{if(!x)throw Error(msg);};
const line=x=>JSON.stringify(x)+"\n";
const digest=(io,rows)=>io.sha(rows.map(line).join(""));
const hash=x=>typeof x==="string" && /^[0-9a-f]{64}$/.test(x);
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


function read(io,i){
  const [a,,packed,plain,cik,n]=pins[i];
  const b=io.read("CapitalSignal/data/history/normalized/13f/"+a+".json.gz");
  check(io.sha(b)===packed,"packed pin");
  const json=io.unpack(b);
  check(io.sha(json)===plain,"plain pin");
  const d=JSON.parse(json);
  check(d.accession===a && d.cik===cik && d.manager_cik===cik && d.manager_name &&
    d.form==="13F-HR" && !d.amendment_type && d.value_unit==="USD" && d.report_date===period &&
    d.source==="https://www.sec.gov/Archives/edgar/data/"+Number(cik)+"/"+a+".txt" &&
    d.filing_date===dates[i] && d.holdings.length===n,"source identity");
  const rows=d.holdings.map((h,j)=>{
    const id=h.cusip.toUpperCase();
    check(cusipOK(id) && h.share_type==="SH" && !h.put_call && h.class && h.issuer &&
      Number.isSafeInteger(h.value_usd) && h.value_usd>=0 && typeof h.shares==="string","literal");
    return ["cusip:"+id,h.issuer,"cik:"+cik,d.manager_name,decimal(h.shares),
      h.value_usd+".000000000000",a,j+1,d.filing_date,d.source,period];
  });
  return {accession:a,revision:"original",reporter:"cik:"+cik,portfolio_date:period,filed_on:d.filing_date,
    cited_acceptance:clocks[i],cited_first_filed:clocks[i]?dates[i]:null,latest_position_update:null,
    trade_date:null,position_effective_date:null,witness:i<2?8276356411:8266977002,
    role:["sole_vote_review","manager_sequence_review","positive","positive"][i],
    source_sha256:digest(io,rows),classes:d.holdings.map(h=>h.class),rows};
}
export function project(rows, fields) {
  return [...rows].sort((a,b) => {
    for (const i of fields) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
  });
}

function fingerprints(io,rows){
  return Object.fromEntries(Object.entries(axes).map(([key,order])=>[key,
    {rows:rows.length,sha256:digest(io,project(rows,order))}]));
}
export function prepare(io){
  const raw=io.read("CapitalSignal/data/ownership_market/manifest.json");
  check(io.sha(raw)===manifest,"market pin");
  const m=JSON.parse(io.text(raw)),asset=m.assets["ownership-firm.parquet"];
  check(m.report_period===period && m.tag==="ownership-market-20260930-715e49b01273e0f3" &&
    asset.rows===3436018 && m.published.firm.filing_count===8775 &&
    m.columns.join(" ")==="lane "+columns.join(" "),"market");
  const ledger=pins.map((_,i)=>read(io,i)),all=ledger.flatMap(r=>r.rows);
  const controls=ledger.slice(2).flatMap(r=>r.rows),negative=ledger.slice(0,2).flatMap(r=>r.rows);
  const blocked=ledger.slice(0,2).map(r=>r.accession);
  check(digest(io,negative)==="5548d21b1af89ccbe9a2304067982b73b4957141b4516bdfffe1941d52479dfb","118 inverse");
  check(controls.length===98 && new Set(controls.map(t=>t[0])).size===97,"controls");
  const bindings=[...ledger.map(r=>r.accession),...ledger.map(r=>r.reporter)];
  const predicate="accession IN (?,?,?,?) OR reporter_id IN (?,?,?,?)";
  const queries={};
  for(const [route,index] of Object.entries({source:"source_key",by_security:"by_security",by_reporter:"by_reporter"}))
    queries[route]="SELECT "+columns.join(",")+" FROM positions INDEXED BY "+index+" WHERE "+predicate+
      " ORDER BY "+axes[route].map(i=>columns[i]).join(",");
  return {version:119,main,pins,manifest,market:m.tag,market_sha256:asset.sha256,market_rows:asset.rows,
    scope118,transition,ledger,blocked,bindings,queries,columns,axes,
    before:fingerprints(io,all),filtered:fingerprints(io,controls),inverse_sha256:digest(io,negative),
    assumed_complete:false,physical_checked:false,host_checked:false,admitted:0,approved:false};
}

// Expected canonical tuple streams for this four-accession scope only. Include
// every ordinal returned by the predicates, even if the identifier was unknown.
// Exact streams prevent a common truncated prefix from passing all four routes.
const expected={
  "before": {
    "source": {
      "rows": 4227,
      "sha256": "83ea6bbd548ccf8049e128e4a677709e8b99030a0b460412b5ceca492abf3316"
    },
    "by_security": {
      "rows": 4227,
      "sha256": "21df3ac20c79461b2f47f99dfc70c81077f68efb9900b797c1d6baa6b199313a"
    },
    "by_reporter": {
      "rows": 4227,
      "sha256": "f2fa534d1fbb6301267d6c0572ac51d3b35900d2bfc3169fcec0608fd446a0da"
    },
    "export": {
      "rows": 4227,
      "sha256": "21df3ac20c79461b2f47f99dfc70c81077f68efb9900b797c1d6baa6b199313a"
    }
  },
  "filtered": {
    "source": {
      "rows": 98,
      "sha256": "e424e3bb41549c06a2a81e09c81ee1ec0b21c67daba4913ffafe8ca6b7b0cc2f"
    },
    "by_security": {
      "rows": 98,
      "sha256": "de3854b4f04de2da2d2d6ec2f8efcbd50b34bddb3feed6a146d283268f23acdd"
    },
    "by_reporter": {
      "rows": 98,
      "sha256": "7abd6bb5056227446a40e9faaae7692abca971b4ad342fdae9a96c7aaf39b26c"
    },
    "export": {
      "rows": 98,
      "sha256": "de3854b4f04de2da2d2d6ec2f8efcbd50b34bddb3feed6a146d283268f23acdd"
    }
  }
};
const fields=["database_sha256","generation","position_rows"];
const schema=(x,keys)=>x && line(Object.keys(x).sort())===line(keys.slice().sort());
const identity=r=>line(fields.map(k=>r[k]));
const bindings=[...pins.map(p=>p[0]),...pins.map(p=>"cik:"+p[4])];
// trusted comes from an independent measurement. It must not be inferred
// from response totals. Capture pins cover the adapter's complete scoped readbacks.
// No network, authentication or deployment is performed by this comparator.
export function verify(io,phase,observation,trusted){
  check(["before","filtered","inverse"].includes(phase),"phase");
  const exp=phase==="filtered"?expected.filtered:expected.before;
  const {ready,routes,destination}=observation;
  check(trusted && hash(trusted.destination) && destination===trusted.destination &&
    observation.phase===phase && phase===trusted.phase && trusted.market_manifest===manifest,"provenance");
  check(ready.status==="ready" && ready.lane==="firm" && ready.report_date===period &&
    typeof ready.generation==="string" && ready.generation.trim().length>0 && hash(ready.database_sha256) &&
    Number.isSafeInteger(ready.position_rows) && ready.position_rows>=exp.source.rows &&
    identity(ready)===identity(trusted),"readiness");
  check(schema(routes,Object.keys(axes)) && schema(trusted.captures,Object.keys(axes)),"route set");
  const seen=new Set(),views={};
  for(const key of Object.keys(axes)){
    const response=routes[key];
    check(response.phase===phase && response.route===key && response.destination===destination &&
      identity(response)===identity(ready) && response.lane==="firm" && response.report_date===period &&
      response.next===null && response.complete===true && response.status===200 &&
      line(response.scope)===line(bindings),"route context");
    const pin=trusted.captures[key];
    check(hash(pin) && !seen.has(pin) && io.sha(response.capture)===pin,"capture pin");
    seen.add(pin);
    // Captures are private canonical JSON envelopes from the readback adapter.
    // Tuple payload and metadata must be part of the same authenticated bytes.
    const {capture,...payload}=response;
    check(line(payload)===capture,"capture payload");
    const rows=response.rows;
    check(Array.isArray(rows) && rows.length===exp[key].rows,"route count");
    views[key]=rows;
  }
  if(phase==="filtered")audit(pins.slice(0,2).map(x=>x[0]),views);
  for(const key of Object.keys(axes))
    check(digest(io,views[key])===exp[key].sha256,"route membership or order");
  return {phase,destination,identity:identity(ready),matched:exp.source.rows,
    approved:false,admitted:0,host_checked:false};
}
// The candidate can be a bounded slice, so no extrapolation of global count
// changes from these local denials. Inverse must restore the original identity.
export function verifySequence(io,observations,trustBytes,independentPin){
  check(hash(independentPin) && io.sha(trustBytes)===independentPin,"trust manifest");
  const trust=JSON.parse(io.text(trustBytes));
  check(observations.length===3 && trust.length===3,"sequence");
  const [before,filtered,inverse]=["before","filtered","inverse"].map((p,i)=>
    verify(io,p,observations[i],trust[i]));
  check(before.destination===filtered.destination && filtered.destination===inverse.destination &&
    before.identity===inverse.identity && trust[0].database_sha256!==trust[1].database_sha256 &&
    trust[0].generation!==trust[1].generation,"inverse binding");
  return {before,filtered,inverse,approved:false,admitted:0,host_checked:false};
}

// Private Scope103 opt-in. Only a pinned original clock packet can bind
// source dates. The source-only run carries cited observations separately.
export function bindClocks(io,p,bytes){
  check(io.sha(bytes)===transition && io.sha(line(p))==="d234238c8b79af84b40751ca0727bd1e9586f0441e8edf6727e502b81c949c59","clock inputs");
  const q=JSON.parse(io.text(bytes)),byKey=new Map();
  for(const {row} of q.review){
    check(row.length===16 && row[11]==="original" && row[12]===row[8] &&
      row[13]===null && hash(row[15]),"clock fields");
    byKey.set(row[6]+"/"+row[7],row);
  }
  check(q.review.length===98 && byKey.size===98,"clock coverage");
  return p.ledger.slice(2).flatMap(f=>f.rows.map(t=>{
    const row=byKey.get(t[6]+"/"+t[7]);
    check(row && line(row.slice(0,11))===line(t) && Date.parse(row[14])===Date.parse(f.cited_acceptance),
      "clock match");
    return {row,trade_date:null,position_effective_date:null,approved:false};
  }));
}

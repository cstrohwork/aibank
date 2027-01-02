// Scope130, offline firm-only. Source counts never authorize a candidate.
import {audit} from "./firm_preexclusion_scope118.mjs";
import {asOf} from "./firm_time_scope122.mjs";
import {bind} from "./firm_overlay_scope127.mjs";
const main="05db2e8ec37ba314402f16eb53c9abb6a0a151f1",head="68e4397543acbbf1eabdf3bb62d1c217ab2d4aeb";
const pins=[
  ["0001046192-26-000015","0001046192","2026-11-13","13F-HR","",1785,"3330940ade1bb5cd3b01e622563e7721e76169b5","bb18c38aaabad5667442530fbadfe8508a298cdfad68a2a345eced4b308eda8b","6274eeb799a2631f23ec0c776325c28884116a4acaf62b90b16b51759b5b045d"],
  ["0001046192-26-000018","0001046192","2026-11-27","13F-HR/A","NEW HOLDINGS",806,"e0192d857b63dce82d5fb8ae2dc1b71f2396ad45","5e5e7c5af6c32dcbc780040abced83f629b30511acf15bebe566ac5e67bf3050","a112e60ffc6faeb0172ab4163ec5041981765d82340cdbf08e092f59a1e34584"],
  ["0001728681-26-000008","0001728681","2026-10-26","13F-HR","",69,"283b3f5830152ce94677b4319f57eadbec6b8511","fcf814a213053aea931455c477e0bac8ed2094d0809bc437753f903f441fa716","8002bb7998efc4986685efea5c2ec60f9a34cd788cf3ddf09228137865816315"],
  ["0001728681-26-000009","0001728681","2026-12-01","13F-HR/A","RESTATEMENT",93,"a611a314f4d92b54691da557de99499a87dd0691","473205ed83df14f7d152e621bea5d00d87f4e9629dec37cbf5c772809e177edf","492d24aecf19687d8ba5eea1a832d3e5670ff9f7f0f3fe92bb1217d0bebb5b1e"],
  ["0001398344-26-022269","0001670322","2026-12-28","13F-HR","",14,"59dfaa6589247382a052a87e703f1f4e14a35561","1a398dd51f52c8b5181727626af0f2e9764602668a4c1502a6eff80b7a80dbcc","a4bca94256ef0484e4b397f307c00edce90f9ee5fde13ec88ff5919e5a5e5420"],
  ["0002170497-26-000004","0002170497","2026-12-28","13F-HR","",84,"8dcf114772c8a6708014e9a6f4643cbfa3b28f15","5dcf6f949a887d4397698d5760606bc34c137a245cc86bd2915952188a0e26ca","20b835081dee0459652861019dea793bee00f823af42186c7b16dde4b456a245"],
  ["0001848237-26-000014","0001848237","2026-12-31","13F-HR","",32,"3ad179df056c79af437c73529666c3cf6f8c4a29","eee8369312323b529e8fb96aed52d7f0d4cd294fc400beaf4d0931e6e6e3e7e6","ed11a4a9eaea158b66ee782d378767cea33216ed66bda51006c0675a60ad858c"]
];
const times=["13:01:18-05:00","10:10:56-05:00","09:02:09-04:00","13:01:41-05:00",
  "13:41:42-05:00","09:43:33-05:00","08:59:52-05:00"];
const witnesses={"8286080120":"bd26eba843cabe9a1e42bc1eb91cd6c595432a57f8b4498a42098b0ab92beaa7","8293034020":"a7465a42c626fc7a124ebe461a9b693cd3684319a45809294592d2dbaa4d6576","8288490004":"3ca5e99f72d5fcdba4432d22317f73cdc2006bc30e9b600fc64fabe16cfd195b"};
const ok=(x,m)=>{if(!x)throw Error(m);};
const line=x=>JSON.stringify(x)+"\n",period="2026-09-30";
const manifest="3edf8ece6e3f5c36029235da4cb6cce421b77328aec42d8dcb5feba0a406466c";
const order=(a,b)=>a<b?-1:a>b?1:0;
const sorters={source:[6,7],by_security:[0,2,6,7],by_reporter:[2,0,6,7],export:[0,2,6,7]};
export function sorted(rows,axis){
  return rows.slice().sort((a,b)=>{
    for(const k of sorters[axis])if(a[k]!==b[k])return order(a[k],b[k]);
    return 0;
  });
}
function read(io,pin,i){
  const [accession,cik,day,form,amendment,n,blob,packed,plain]=pin;
  const raw=io.read("CapitalSignal/data/history/normalized/13f/"+accession+".json.gz");
  ok(io.sha(raw)===packed,"archive");
  const json=io.unpack(raw);
  ok(io.sha(json)===plain,"payload");
  const d=JSON.parse(json);
  ok(d.cik===cik && d.manager_cik===cik && d.accession===accession && d.report_date===period &&
    d.form===form && d.amendment_type===amendment && d.holdings.length===n && d.filing_date===day &&
    d.value_unit==="USD" && !d.accepted_at &&
    d.source==="https://www.sec.gov/Archives/edgar/data/"+Number(cik)+"/"+accession+".txt","identity");
  const reporter="cik:"+cik,rows=d.holdings.map((h,j)=>{
    ok(h.share_type==="SH" && !h.put_call && /^[0-9]+$/.test(h.shares) && BigInt(h.shares)>0n &&
      Number.isSafeInteger(h.value_usd) && h.value_usd>=0,"unit");
    return ["cusip:"+h.cusip.trim().toUpperCase(),h.issuer,reporter,d.manager_name,
      BigInt(h.shares)+".000000000000",h.value_usd+".000000000000",accession,j+1,day,d.source,period];
  });
  const witness=i<4?8286080120:i===6?8288490004:8293034020;
  const body=io.text(io.read("w"+witness));
  ok(io.sha(body)===witnesses[witness] && body.includes(times[i].slice(0,8)),"witness");
  const revision=amendment==="NEW HOLDINGS"?"add":amendment==="RESTATEMENT"?"replace":"original";
  return {accession,reporter,portfolio:period,day,cited:day+"T"+times[i],witness,revision,source:d.source,
    first_public:null,latest_position_update:null,effective_date:null,trade_date:null,blob,packed,plain,
    screened:n,ordered_sha256:io.sha(sorted(rows,"by_security").map(line).join("")),
    classes:d.holdings.map(h=>h.class),rows};
}

// Compute expected membership only for the pinned two-revision chains.
// Excluding a replacement never reactivates its superseded predecessor.
export function chain(pair,mode){
  ok(["source","baseline_hold","baseline_absent","amendment_hold","both"].includes(mode),"mode");
  const active=asOf(pair,"2026-12-31");
  const [base,amend]=pair;
  const prior=amend.revision==="replace";
  const absent=mode==="baseline_absent",held=mode==="baseline_hold" || mode==="both";
  const dependency=!prior && (absent || held);
  const ledger=pair.map((x,j)=>{
    const reasons=[];
    if(!active.includes(x))reasons.push("superseded");
    if(j===0 && absent)reasons.push("unresolved_omission");
    if(j===0?held:mode==="amendment_hold" || mode==="both")reasons.push("revision_unresolved");
    if(j===1 && dependency)reasons.push("incomplete_additive_baseline");
    return {accession:x.accession,present:j!==0 || !absent,reasons,n:x.screened};
  });
  const before=ledger.reduce((n,r)=>n+(r.present?r.n:0),0);
  const excluded=ledger.reduce((n,r)=>n+(r.present && r.reasons.length?r.n:0),0);
  return {mode,ledger,before,excluded,remaining:before-excluded,dependency_only:
    dependency && mode!=="both"?amend.screened:0};
}

export function prepare(io){
  const raw=io.read("CapitalSignal/data/ownership_market/manifest.json");
  ok(io.sha(raw)===manifest,"manifest");
  const m=JSON.parse(io.text(raw));
  const reports=pins.map((x,i)=>read(io,x,i));
  const chains=[0,2].map(j=>["source","baseline_hold","baseline_absent","amendment_hold","both"]
    .map(mode=>chain(reports.slice(j,j+2),mode)));
  const controls=reports.slice(4,6).flatMap(x=>x.rows);
  const exceptions=[...reports.slice(0,4),reports[6]];
  const denied=exceptions.flatMap(x=>x.rows),blocked=exceptions.map(x=>x.accession);
  const shared=controls.map(t=>[t[6],t[7],t[0],denied.filter(r=>r[0]===t[0]).map(r=>[r[6],r[7]])])
    .filter(x=>x[3].length);
  const views=Object.fromEntries(Object.keys(sorters).map(k=>[k,sorted(controls,k)]));
  audit(blocked,views);
  const hashes=Object.fromEntries(Object.entries(views).map(([k,v])=>[k,io.sha(v.map(line).join(""))]));
  return {version:130,main,head,manifest,domain:"firm",tag:m.tag,period,
    source_sha256:m.assets["ownership-firm.parquet"].sha256,counts:m.published.firm,
    witnesses,reports,chains,shared,blocked,hashes,approved:false,admitted:0,physical_checked:false};
}
export function verify(io,p,views){
  audit(p.blocked,views);
  for(const axis of Object.keys(sorters))
    ok(views[axis].length===98 && io.sha(views[axis].map(line).join(""))===p.hashes[axis],"control membership");
}

// The old Scope129 proposal lacks both new bindings. Require private receipts
// and a separately pinned exact candidate. Output remains subject to #75 QA.
export function checkCandidate(p,receipt,actual,pin){
  ok(/^[a-f0-9]{64}$/.test(pin) && actual.sha256===pin && receipt.sha256===pin &&
    receipt.domain==="firm" && receipt.tag===p.tag && receipt.status==="candidate_only" &&
    receipt.source_sha256===p.source_sha256 && Number.isSafeInteger(actual.bytes) &&
    actual.bytes>0 && receipt.bytes===actual.bytes &&
    Object.entries(p.counts).every(([k,v])=>receipt.counts?.[k]===v) &&
    ["AAPL","KDP","NVDA","SPGI"].every(k=>Number.isSafeInteger(receipt.reciprocal?.[k]) &&
      receipt.reciprocal[k]>0),"candidate");
}
export function bindLedger(io,p,readPrivate,physical,pin,overlay,previous,receipt,actual,candidatePin){
  ok(io.sha(line(p))==="2acee52f0a2d42263f6007fd8decaaaed9fe31aba071edf83e37996daafff5a3","source receipt");
  checkCandidate(p,JSON.parse(io.text(receipt)),actual,candidatePin);
  ok(io.sha(previous)==="bcd865bf5a2c40247c5feaaab45526fb8378bdc2decec08e813361fdd61e75bd" &&
    io.sha(overlay)==="2bc0423947c5165d3baa17353efe35a735760c590c5b091ce36ead2670f144f2","parents");
  const old=JSON.parse(io.text(previous)).proposal,src=JSON.parse(io.text(overlay));
  const joined=bind(io,src,readPrivate,physical,pin);
  const sky=p.reports[6],entry=old.filings[0];
  ok(old.domain===p.domain && old.period===period && old.tag===p.tag &&
    old.source_sha256===p.source_sha256 && old.filings.length===1 &&
    entry.accession===sky.accession && entry.published_rows===sky.screened &&
    entry.archive_sha256===sky.packed && entry.reason==="unit_unresolved","proposal");
  const omitted=[];
  for(const x of p.reports){
    const item=joined.ledger[x.accession],r=item?.prior;
    if(!item && [0,2].some(i=>p.reports[i]===x)){
      ok(joined.omissions.some(([a])=>a===x.accession) && joined.blocked.includes(x.accession),"omission");
      omitted.push(x.accession);
      continue;
    }
    ok(r && r.reporter===x.reporter && r.source===x.source && r.filed===x.day &&
      r.market_rows===x.screened && r.security_order_sha256===x.ordered_sha256 &&
      item.whole_accession_hold===p.blocked.includes(x.accession),"physical lineage");
  }
  const evidence=line({omitted,scope130:io.sha(line(p)),scope129:io.sha(previous),scope127:io.sha(overlay),
    candidate_receipt:io.sha(receipt),candidate_sha256:candidatePin,physical:pin,
    pre_exclusion:io.sha(line(joined)),approved:false,admitted:0});
  const ledger=line({...old,candidate_sha256:candidatePin,review_evidence_sha256:io.sha(evidence)});
  return {evidence,ledger,ledger_sha256:io.sha(ledger),approved:false,admitted:0};
}

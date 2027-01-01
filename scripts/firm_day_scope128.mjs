// Offline, firm-only control. Older portfolios are separate originals,
// never amendments, transactions or earlier disclosures of September rows.
import {csv} from "./firm_pages_scope120.mjs";
export {csv};
const main="f723ff646d5a2330c8ca42b5cc018e6b3eb5c146",source="71ba223e828df2a3d28e26062c561056cfed5ee6";
const target="2026-09-30",day="2026-12-28";
const manifest="3edf8ece6e3f5c36029235da4cb6cce421b77328aec42d8dcb5feba0a406466c";
const disclosure="7564b969c620823575045dad2b608180aa8a17cab174e01e3c3ea9a5dfe9710f";
const predecessor="2bc0423947c5165d3baa17353efe35a735760c590c5b091ce36ead2670f144f2";
// Accession, CIK, portfolio, source count, packed SHA256, Git blob, plain SHA256.
const pins=[
  ["0001398344-26-022257","0001670322","2026-06-30",14,"14dbe9ac87fc8ecab8dd03af01fd01a057447a926c2d9b60b35022bcde1b0b20","e064cdff1acbe27962d7895982e622a3b28285f7","42732b0febc92eef1898afe68bc55f5a412d48b31144c2ccc53306cb18f2ccdf"],
  ["0001398344-26-022269","0001670322","2026-09-30",14,"1a398dd51f52c8b5181727626af0f2e9764602668a4c1502a6eff80b7a80dbcc","59dfaa6589247382a052a87e703f1f4e14a35561","a4bca94256ef0484e4b397f307c00edce90f9ee5fde13ec88ff5919e5a5e5420"],
  ["0002170497-26-000001","0002170497","2025-12-31",75,"c087dd53e341caef851521948ea0a130f67ebd87424c209faec79b8b1911c190","746165d99c5c3401e613e857de7fa998baf3eb53","370269d981fdd0f8b3cc034c383f726adfea06e55690bba20db7d2aa02028363"],
  ["0002170497-26-000002","0002170497","2026-03-31",73,"2b27978164ed6d777f3376b536ba8d7a178558f6ae5dbc209e92cce643061a86","0a81091ebb7a640940f350d21f63ccc3d8713bb7","7d37f37d960415022cfc774c272285775a2469ff239d844f159cf67f602e021c"],
  ["0002170497-26-000003","0002170497","2026-06-30",79,"87f8cd0401909e48be288f0bd1b5f00c5b024d2130fd993ae0ff2404d1e19597","c07a66cb822eda63054582162ac2ff641277716a","99ea5a0168ca9f6ee0b8a9b07e4bcd615854774a89cc2e14045c8c608173df2a"],
  ["0002170497-26-000004","0002170497","2026-09-30",84,"5dcf6f949a887d4397698d5760606bc34c137a245cc86bd2915952188a0e26ca","8dcf114772c8a6708014e9a6f4643cbfa3b28f15","20b835081dee0459652861019dea793bee00f823af42186c7b16dde4b456a245"]
];
const cited={"0001398344-26-022269":"2026-12-28T13:41:42-05:00",
  "0002170497-26-000004":"2026-12-28T09:43:33-05:00"};
const requireThat=(x,m)=>{if(!x)throw Error(m);};
const line=x=>JSON.stringify(x)+"\n";
const hash=(io,x)=>io.sha(x.map(line).join(""));
const key=t=>t[6]+"/"+t[7];
function valid(s) {
  if (!/^[0-9A-Z*@#]{8}[0-9]$/.test(s) || s==="000000000") return false;
  let sum=0;
  for (let i=0;i<8;i++) {
    const n="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#".indexOf(s[i])*(1+i%2);
    sum+=Math.floor(n/10)+n%10;
  }
  return (sum+Number(s[8]))%10===0;
}
function project(d,h,n) {
  const s=(h.cusip||"").trim().toUpperCase();
  requireThat(/^\d+$/.test(h.shares) && Number.isSafeInteger(h.value_usd),"amount");
  const reason=!valid(s)?"unresolved_security_identifier":
    h.share_type!=="SH" || h.put_call?"ineligible_instrument":
    BigInt(h.shares)===0n || h.value_usd<0?"ineligible_quantity_or_value":null;
  const key="cusip:"+s;
  const tuple=[key,h.issuer,"cik:"+d.manager_cik,d.manager_name,
    BigInt(h.shares).toString()+".000000000000",h.value_usd+".000000000000",
    d.accession,n,d.filing_date,d.source,d.report_date];
  return {reason,key,tuple,title:h.class,issuer:h.issuer};
}

function filing(io,pin){
  const [a,cik,portfolio,n,packed,,plain]=pin;
  const bytes=io.read("CapitalSignal/data/history/normalized/13f/"+a+".json.gz");
  requireThat(io.sha(bytes)===packed,"archive");
  const raw=io.unpack(bytes);
  requireThat(io.sha(raw)===plain,"normalized");
  const d=JSON.parse(raw);
  requireThat(d.accession===a && d.manager_cik===cik && d.cik===cik && d.manager_name &&
    d.source==="https://www.sec.gov/Archives/edgar/data/"+Number(cik)+"/"+a+".txt" &&
    d.form==="13F-HR" && !d.amendment_type && d.report_date===portfolio &&
    d.filing_date===day && d.value_unit==="USD" && !d.accepted_at && d.holdings.length===n,"source");
  const rows=d.holdings.map((h,i)=>{
    const x=project(d,h,i+1);
    requireThat(!x.reason && x.title && x.issuer && h.value_usd>0 && h.cusip===x.key.slice(6),"screen");
    return {title:x.title,tuple:x.tuple,tuple_sha256:io.sha(line(x.tuple))};
  });
  requireThat(new Set(rows.map(r=>r.tuple[0])).size===n,"multiple classes");
  return {accession:a,reporter:"cik:"+cik,portfolio,source:d.source,filed:day,revision:"original",
    disposition:portfolio===target?"control_only":"outside_portfolio",
    acceptance_cited:cited[a]??null,acceptance:null,first_public:null,latest_position_update:null,
    trade_date:null,position_effective_date:null,rows,sha256:hash(io,rows.map(x=>x.tuple))};
}
const axes={source:[6,7],security:[0,2,6,7],reporter:[2,0,6,7],export:[0,2,6,7]};
export function ordered(rows,axis){
  return rows.slice().sort((a,b)=>{
    for(const i of axes[axis])if(a[i]!==b[i])return a[i]<b[i]?-1:1;
    return 0;
  });
}
export function prepare(io){
  const bytes=io.read("CapitalSignal/data/ownership_market/manifest.json");
  requireThat(io.sha(bytes)===manifest,"manifest");
  const m=JSON.parse(io.text(bytes));
  requireThat(m.source_revision===source && m.report_period===target,"generation");
  const ledger=pins.map(pin=>filing(io,pin));
  const selected=ledger.filter(x=>x.portfolio===target);
  const excluded=ledger.filter(x=>x.portfolio!==target);
  const controls=selected.flatMap(x=>x.rows.map(r=>[...r.tuple,null,null,null,null]));
  requireThat(hash(io,controls)==="aacdeea66b9838ba6412b9fbb8785be43c54902b5386b2cb2ba69a1ab873782f","Scope127");
  const comparisons=[];
  for(const prior of excluded){
    const current=selected.find(x=>x.reporter===prior.reporter);
    for(const {tuple:t,title} of prior.rows){
      const match=current.rows.find(x=>x.tuple[0]===t[0]);
      const u=match?.tuple;
      comparisons.push({prior:key(t),current:u?key(u):null,security:t[0],reporter:t[2],
        portfolio:prior.portfolio,same_ordinal:u?t[7]===u[7]:null,
        same_quantity:u?t[4]===u[4]:null,same_usd:u?t[5]===u[5]:null,
        identity:!u?"absent_from_control":title!==match.title?"class_hold":
          t[1]!==u[1]?"issuer_label_hold":"literal_match"});
    }
  }
  const routes={};
  for(const axis of Object.keys(axes)){
    const rows=ordered(controls,axis);
    routes[axis]={count:rows.length,jsonl:hash(io,rows),csv:io.sha(csv(rows))};
  }
  return {version:128,domain:"firm",main,source,manifest,generation:m.tag,
    asset:m.assets["ownership-firm.parquet"],target,day,pins,predecessor,disclosure,witness:8266977002,
    ledger,comparisons,controls,blocked:excluded.map(f=>f.accession),routes,
    approved:false,admitted:0,host_checked:false,physical_checked:false};
}

// Validate a complete projection scoped by reporter OR accession. This
// cannot waive the independent global revision and omission controls.
export function checkRoute(io,p,axis,rows,body){
  const expected=p.routes[axis];
  requireThat(Object.hasOwn(axes,axis) && Array.isArray(rows),"axis");
  for(const t of rows){
    requireThat(!p.blocked.includes(t[6]),"blocked accession");
    requireThat(t[10]===p.target && t[8]===p.day,"portfolio");
  }
  requireThat(rows.length===expected.count && hash(io,rows)===expected.jsonl,"tuple coverage");
  requireThat(csv(rows)===body && io.sha(body)===expected.csv,"CSV");
}

// Bind an independently retained Scope127 result and original disclosure
// receipt. Acceptance is an instant, first filing is a date. Never use
// a manager/day/security join, or fill a subsequent update on an original.
export function combine(io,p,overlayBytes){
  requireThat(io.sha(overlayBytes)===predecessor,"overlay digest");
  const prior=JSON.parse(io.text(overlayBytes));
  requireThat(prior.generation===p.generation && line(prior.controls)===line(p.controls) &&
    line(prior.routes)===line(p.routes) && prior.blocked.length===25,"overlay");
  const blocked=[...new Set([...prior.blocked,...p.blocked])].sort();
  requireThat(blocked.length===29 && p.controls.every(t=>!blocked.includes(t[6])),"overlap");
  return {...p,blocked,earlier_portfolios:p.blocked,scope127_verified:true};
}
export function bind(io,p,disclosureBytes){
  requireThat(p.scope127_verified && p.blocked.length===29,"combined control");
  requireThat(io.sha(disclosureBytes)===disclosure,"disclosure digest");
  const witnesses=io.text(disclosureBytes).trimEnd().split("\n").map(JSON.parse);
  const byOrdinal=new Map(witnesses.map(c=>[c.accession+"/"+c.source_row,c]));
  requireThat(witnesses.length===98 && byOrdinal.size===98,"clock count");
  const rows=p.controls.map(t=>{
    const c=byOrdinal.get(key(t));
    requireThat(c && c.domain==="firm" && c.reporter_id===t[2] && c.security_id===t[0] &&
      c.portfolio_date===target && c.filing_date===day && c.position_first_public_filed_on===day &&
      c.position_latest_public_update_on===null && Date.parse(c.sec_accepted_at)===Date.parse(cited[t[6]]) &&
      /^[a-f0-9]{64}$/.test(c.raw_sha256),"clock identity");
    return {tuple:[...t.slice(0,12),day,null,c.sec_accepted_at],raw_sha256:c.raw_sha256};
  });
  return {generation:p.generation,rows,blocked:p.blocked,approved:false,admitted:0,host_checked:false};
}

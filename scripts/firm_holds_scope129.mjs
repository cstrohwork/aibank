// Offline firm-only handoff. The minimal ledger proposes one exclusion.
// Expanded identity holds are overlap regression inputs only, never a release.
import {prepare as roles,bind as checkPhysical} from "./firm_role_scope126.mjs";
import {prepare as dates} from "./firm_day_scope128.mjs";
import {bind as joinPrior} from "./firm_overlay_scope127.mjs";
const main="96cb7669b432b81b6d29638adb988848f944e08b",reviewer=8293034020;
const revision="45d50008d6808553d49be698f3f0c7ab06f9f1b2";
const rolePin="2313d108f02c05242b5c713da3e2df701a87a7a016e05548da43ab4d11240393";
const dayPin="bf1e986871ddfd75781015a6b226bc6c279304ba2a2e3d16f737c25e3a1b0e5c";
const coverPin="a7465a42c626fc7a124ebe461a9b693cd3684319a45809294592d2dbaa4d6576";
const line=x=>JSON.stringify(x)+"\n",ok=(x,m)=>{if(!x)throw Error(m);};
const sky="0001848237-26-000014";
const digest=(io,x)=>io.sha(line(x));

export function covers(io,d,body){
  ok(io.sha(body)===coverPin,"cover provenance");
  const times=["12:29:07","13:41:42","09:42:52","09:43:03","09:43:15","09:43:33"];
  return d.ledger.map((x,i)=>{
    const stamp=d.day+"T"+times[i]+"-05:00";
    ok(body.includes(times[i]) && x.filed===d.day && (!x.acceptance_cited || x.acceptance_cited===stamp),"acceptance");
    const usd=x.rows.reduce((n,r)=>n+Number(r.tuple[5]),0);
    if(x.portfolio===d.target){
      const [count,total]=i===1?[14,1008271817]:[84,111923566];
      ok(x.rows.length===count && usd===total && body.includes("$"+String(total).replace(/\B(?=(\d{3})+(?!\d))/g,",")),"cover total");
    }
    return {accession:x.accession,portfolio:x.portfolio,filed:x.filed,source:x.source,
      accepted_cited:stamp,acceptance_utc:new Date(stamp).toISOString(),count:x.rows.length,usd,
      source_lines:x.sha256,first_public:null,latest_position_update:null,effective:null,trade:null};
  });
}

function entry(x){
  return {accession:x.accession,reason:x.accession===sky?"unit_unresolved":"identity_unresolved",
    published_rows:x.screened,archive_sha256:x.packed};
}

// Separate identity of the review from the generation and from any serving ID.
// Always account for all existing exclusions, even if an added hold overlaps.
export function reconcile(io,context,rows,ledger,pin){
  ok(digest(io,ledger)===pin,"ledger pin");
  const byId=new Map(rows.map(x=>[x.accession,x]));
  ok(byId.size===rows.length && ledger.schema_version===1 && ledger.domain==="firm" &&
    ["tag","period","source_sha256"].every(k=>ledger[k]===context[k]) &&
    ledger.filings.length>0,"generation");
  const added=new Map();
  for(const f of ledger.filings){
    const x=byId.get(f.accession);
    ok(x && !added.has(f.accession) && (x.role || x.accession===sky) &&
      x.screened>0 && Number.isSafeInteger(x.screened) && line(f)===line(entry(x)),"filing");
    added.set(f.accession,f.reason);
  }
  ok(added.has(sky),"unit hold");
  const counts={before:0,prior_only:0,intersection:0,ledger_only:0,neither:0};
  const audit=rows.map(x=>{
    const a=x.accession,extra=added.get(a),prior=x.reasons;
    const partition=prior.length?(extra?"intersection":"prior_only"):(extra?"ledger_only":"neither");
    counts.before+=x.screened;
    counts[partition]+=x.screened;
    return [a,x.screened,x.ordered_sha256,partition,prior,extra??null];
  });
  const excluded=counts.prior_only+counts.intersection+counts.ledger_only;
  ok(excluded+counts.neither===counts.before,"partition");
  const inputs={...context,ledger_sha256:pin,dispositions_sha256:digest(io,audit)};
  return {inputs,review_fingerprint:digest(io,inputs),counts,excluded,audit,approved:false,admitted:0};
}

export function prepare(io,body){
  const r=roles(io),d=dates(io);
  ok(digest(io,r)===rolePin && digest(io,d)===dayPin && r.generation===d.generation,"parents");
  const context={domain:"firm",tag:d.generation,period:d.target,source_sha256:d.asset.sha256,
    main,revision,role_sheet:r.roleHash,manifest:r.manifest,rolePin,dayPin,reviewer,coverPin,
    basis:"screened_source_only",physical:null};
  const rows=r.ledger.map(x=>({...x,reasons:x.role?["manager_role"]:[]}));
  const controls=r.controls;
  ok(line(controls)===line(d.controls.map(t=>t.slice(0,11))),"controls");
  const filings=rows.filter(x=>x.accession===sky).map(entry);
  const proposal={schema_version:1,domain:"firm",tag:d.generation,period:d.target,
    source_sha256:d.asset.sha256,filings};
  const overlap={...proposal,filings:rows.filter(x=>x.role || x.accession===sky).map(entry)};
  const minimal=reconcile(io,context,rows,proposal,digest(io,proposal));
  const stress=reconcile(io,context,rows,overlap,digest(io,overlap));
  ok(minimal.excluded===stress.excluded && minimal.review_fingerprint!==stress.review_fingerprint,"distinct reviews");
  return {version:129,context,covers:covers(io,d,body),rows,proposal,minimal,stress,
    controls,earlier:d.blocked,routes:d.routes,screen_rejects:r.rejected,
    approved:false,admitted:0,physical_checked:false,host_checked:false};
}

// Verify exact source-order 11-field survivors across the bounded cohort.
// A host or full physical extract requires independent, wider verification.
export function survivors(io,p,fingerprint,tuples){
  ok(fingerprint===p.minimal.review_fingerprint && digest(io,p.minimal.inputs)===fingerprint,"review");
  const denied=new Set([...p.earlier,...p.minimal.audit.filter(x=>x[3]!=="neither").map(x=>x[0])]);
  for(const t of tuples)ok(!denied.has(t[6]),"whole accession");
  ok(line(tuples)===line(p.controls),"survivors");
}

export function protectedReview(io,p,readPrivate,bytes,physicalPin,overlayBytes){
  ok(io.sha(overlayBytes)==="2bc0423947c5165d3baa17353efe35a735760c590c5b091ce36ead2670f144f2","overlay");
  const overlay=JSON.parse(io.text(overlayBytes));
  const joined=joinPrior(io,overlay,readPrivate,bytes,physicalPin);
  const physical=JSON.parse(io.text(bytes)).physical;
  checkPhysical({ledger:p.rows,preview:overlay.preview},physical);
  const byId=new Map(p.rows.map(x=>[x.accession,x]));
  const rows=physical.pre_exclusion.map(([a,,,,screened,ordered_sha256])=>{
    const x=joined.ledger[a],local=byId.get(a),reasons=[];
    if(local?.role)reasons.push("manager_role");
    if(x.prior.exclusion)reasons.push("prior/"+x.prior.exclusion);
    if(x.whole_accession_hold)reasons.push("scope127_veto");
    if(x.cover_hold)reasons.push("cover_proposal");
    return {accession:a,screened,ordered_sha256,role:local?.role,packed:local?.packed,reasons};
  });
  const context={...p.context,basis:"private_pre_exclusion",physical:physicalPin,
    previous_review:digest(io,joined),omitted:joined.omissions.length};
  const review=reconcile(io,context,rows,p.proposal,p.minimal.inputs.ledger_sha256);
  ok(review.counts.before===3436050 && review.counts.intersection===32 &&
    review.counts.ledger_only===0 && context.omitted===149,"private overlap");
  return {review,joined,approved:false,admitted:0,host_checked:false};
}

// Firm-only review sidecar. These are witnessed expectations, never raw-file pins.
import {prepare as original} from "./firm_day_scope128.mjs";
import {prepare as disclosure,compare,expected} from "./firm_disclosure_scope132.mjs";
export {disclosure,expected};
const main="5d9d27736dadc5d22cce6b352c65be4c003e6ec0";
const archiveBlob="14ba64c23144082c8cb4a216df3425c23d1003c4";
const sources={
  "75/8293034020":"a7465a42c626fc7a124ebe461a9b693cd3684319a45809294592d2dbaa4d6576",
  "757/8297246486":"466bf18ba6a97f27fd4eca9d0435e5a1f114cae7908eeca451404ba35cae1d37"
};
const clocks=["12:29:07","13:41:42","09:42:52","09:43:03","09:43:15","09:43:33"];
const ok=(x,m)=>{if(!x)throw Error(m);};
const pin=(io,x)=>io.sha(JSON.stringify(x)+"\n");
export function prepare(io){
  const d=original(io),p=disclosure(io);
  ok(pin(io,d)==="bf1e986871ddfd75781015a6b226bc6c279304ba2a2e3d16f737c25e3a1b0e5c" &&
    pin(io,p)==="b068c774703a3d894c0f3195e3b2e447af929231fe750428a3f5c21042180ac7" &&
    d.generation===p.tag && d.target===p.period,"predecessors");
  const lead=io.text(io.read("w8293034020")),watch=io.text(io.read("w8297246486"));
  ok(io.sha(lead)===sources["75/8293034020"] && io.sha(watch)===sources["757/8297246486"],"citation");
  const ledger=d.ledger.map((f,i)=>{
    const current=f.portfolio===p.period;
    const g=p.groups.find(x=>x.accession===f.accession);
    const accepted=f.filed+"T"+clocks[i]+"-05:00";
    ok(lead.includes(clocks[i]) && !!g===current && f.revision==="original","day");
    const packed=d.pins[i][4];
    const doc=JSON.parse(io.unpack(io.read("CapitalSignal/data/history/normalized/13f/"+f.accession+".json.gz")));
    let table=null;
    if(current){
      const url=f.source.replace(f.accession+".txt",f.accession.replaceAll("-","")+"/xslForm13F_X02/");
      table=url+(i===1?"fp0102118-4_13fhr-table.xml":"infotable.xml");
      ok(watch.includes(table) && watch.includes(packed) && watch.includes(clocks[i]) &&
        g.acceptance_cited_et===accepted && g.normalized_archive_sha256===packed,"accession");
    }
    const rows=f.rows.map(({tuple,title},j)=>{
      const h=doc.holdings[j];
      ok(!h.figi && !h.investment_discretion && !h.other_manager && !h.voting_authority,"new role data");
      const digest=io.sha(JSON.stringify(tuple));
      if(current){
        const x=g.rows[j];
        ok(x.position_sha256===digest && x.source_row===j+1 && x.share_class===title &&
          x.expected_if_clock_verified[14]===new Date(accepted).toISOString().replace(".000Z","Z"),"join");
      }
      // Amounts are deliberately not allocated to voting categories.
      return {ordinal:j+1,security:tuple[0],issuer:tuple[1],title,position_sha256:digest,
        investment_discretion_cited:"SOLE",other_manager_cited:"",voting_authority_cited:
          current?(i===1?"SOLE":"NONE"):null,figi:null,
        figi_status:i===5?"reported_missing_from_normalization":"unverified",
        first_public:null,latest_position_update:null,effective_date:null,trade_date:null};
    });
    return {accession:f.accession,reporter:f.reporter,portfolio:f.portfolio,filed:f.filed,
      revision:f.revision,acceptance_cited_et:accepted,source:f.source,table,packed,raw_sha256:null,
      disposition:current?"review_only":"deny_other_portfolio",rows};
  });
  return {version:133,domain:"firm",main,archiveBlob,tag:p.tag,period:p.period,as_of:p.as_of,
    sources,ledger,denied:[...p.denied.map(x=>x.accession),...d.blocked],
    archive_checked:false,raw_checked:false,approved:false,admitted:0};
}

// Validate *scoped*, concatenated route results including older denial keys.
// Projected sidecar values must never overwrite unobserved physical fields.
export function routes(p,base,ids,views){
  const blocked=new Set(p.denied);
  for(const k of ["source","by_security","by_reporter","export"])
    for(const row of views[k])ok(!blocked.has(row[6]),"denied");
  compare(base,ids,views);
}

// Extra filings are surfaced per reporter. A later amendment cannot quietly
// disappear just because its portfolio is unknown or normalization failed.
export function census(p,entries){
  const target=new Map(p.ledger.map(f=>[f.accession,f]));
  const byReporter=new Map(p.ledger.map(x=>[x.reporter,{reporter:x.reporter,seen:[],exceptions:[]}]));
  const seen=new Set();
  for(const [a,x] of entries){
    const known=target.get(a),reporter="cik:"+x.cik;
    if(!known && (!byReporter.has(reporter) || !String(x.form).startsWith("13F")))continue;
    ok(!seen.has(a),"duplicate");seen.add(a);
    const group=byReporter.get(reporter);
    if(!known){
      if(!/^\d{4}-\d\d-\d\d$/.test(x.filing_date) || x.filing_date>=p.period)
        group.exceptions.push([a,x.form,x.filing_date??null,"revision_review"]);
      continue;
    }
    ok(known.reporter===reporter && x.accession===a && x.form==="13F-HR" &&
      x.filing_date===known.filed && x.source===known.source && x.status==="archived" &&
      typeof x.raw_file==="string" && x.raw_file.length>0 && Number.isSafeInteger(x.raw_bytes) &&
      x.raw_bytes>0 && /^[a-f0-9]{64}$/.test(x.sha256) && x.sha256!==known.packed,"metadata");
    group.seen.push([a,x.raw_file,x.raw_bytes,x.sha256]);
  }
  for(const f of p.ledger)if(!seen.has(f.accession))
    byReporter.get(f.reporter).exceptions.push([f.accession,null,null,"missing_original"]);
  return {reporters:[...byReporter.values()],raw_checked:false,approved:false,admitted:0};
}

// Node 22+, offline only. Replay from the pinned checkout via test_us_lineage_scope123.mjs.
// Both legacy packets are evidence only. The compact projection does not contain a frame.
import {prepare as strip} from "./us_cash_strip_scope121.mjs";
import {prepare as gated} from "./us_cash_vintage_scope122.mjs";
const main="ce9fa5a5673132a9163598b4c596c6399cac1b17";
const producer="d694db654c9de5f79e0decf7ec464439c755dde5";
const version="cs227.us.cash.123.1";
const check=(ok,message)=>{if(!ok)throw Error(message);};
function source(issuer,tuple){
  const {cik,companyfacts_url}=issuer;
  check(/^\d{10}$/.test(cik) && companyfacts_url==="https://data.sec.gov/api/xbrl/companyfacts/CIK"+cik+".json","default URL");
  check(Array.isArray(tuple) && tuple.length===10 && /^\d{10}-\d\d-\d{6}$/.test(tuple[0]),"source tuple");
  const override=tuple[9];
  if(override!==null){
    const prefix="https://www.sec.gov/Archives/edgar/data/"+Number(cik)+"/"+tuple[0].replaceAll("-","")+"/";
    check(typeof override==="string" && override.startsWith(prefix) && /^R\d+\.htm$/.test(override.slice(prefix.length)),
      "unverified source override");
  }
  check(tuple[3]!=="filed_table" || override!==null,"missing filing URL");
  return {source_url_override:override,source_url:override??companyfacts_url};
}
function inventory(d){
  const {issuer,views}=d,overrides=[];
  let slots=0;
  for(const [kind,view] of [["fy",views.annual],["q",views.quarterly]]){
    for(const [j,tuple] of view.statement_history.sources.entries()){
      const link=source(issuer,tuple);
      slots++;
      if(link.source_url_override!==null) overrides.push({id:kind+"/"+j,tuple,...link});
    }
  }
  return {cik:issuer.cik,companyfacts_url:issuer.companyfacts_url,slots,defaults:slots-overrides.length,overrides};
}
// Pure successor. Input fingerprints below bind all legacy numeric decisions and remaining vetoes.
export function correct(b,d,formula){
  check(b.cik===d.issuer.cik,"issuer");
  const evidence={};
  for(const [id,s] of Object.entries(b.evidence)){
    const [kind,j]=id.split("/");
    check(/^(fy|q)\/\d+$/.test(id) && s.cik===b.cik,"operand");
    const tuple=d.views[kind==="fy"?"annual":"quarterly"].statement_history.sources[j];
    const expected=[s.accession,s.filed,s.form,s.taxonomy,s.tag,s.start_date,s.end_date,s.value,s.unit];
    const link=source(d.issuer,tuple);
    check(expected.every((v,i)=>v===tuple[i]),"detached operand");
    const copy={...s,...link};
    delete copy.frame;
    if(link.source_url_override!==null){
      Object.assign(copy,{cache_metric:null,cache_ordinal:null,cache_frame:null,
        mapping_hold:"non_companyfacts_source"});
    } else copy.mapping_hold=s.cache_ordinal===null?"source_unmatched":null;
    evidence[id]=copy;
  }
  const metrics=b.metrics.map(row=>{
    const veto=row.input_ids.some(id=>evidence[id].mapping_hold==="non_companyfacts_source");
    const out={...row,key:[...row.key.slice(0,6),formula],formula_version:formula};
    if(veto) Object.assign(out,{status:"held",reason:"non_companyfacts_source",
      predecessor_reason:row.reason,review_value:null});
    check(!out.exportable && out.value===null && (out.review_value===null)===!!out.reason &&
      (out.reason || out.input_ids.every(id=>!evidence[id].mapping_hold)),"unbacked operand");
    return out;
  });
  return {...b,metrics,evidence};
}
function packet(io,old,digest){
  check(io.sha(JSON.stringify(old)+"\n")===digest,"predecessor receipt");
  const formula=version+".from."+old.version,docs=new Map(),sources=[];
  for(const name of old.files){
    const raw=io.read("CapitalSignal/data/fundamentals/read_projection/"+name);
    check(io.sha(raw)===name.slice(11,-5),"projection drift");
    const d=JSON.parse(io.text(raw)),cik=d.issuer.cik;
    check(name.startsWith(cik+"-") && !docs.has(cik),"file binding");
    docs.set(cik,d);
    sources.push(inventory(d));
  }
  const apply=b=>correct(b,docs.get(b.cik),formula);
  return {...old,version:formula,predecessor_version:old.version,predecessor_sha256:digest,
    catalog:{...old.catalog,lineage:"Projection index 9 overrides companyfacts_url. Exact Companyfacts mappings exclude filed HTML. cache_frame is cache-only metadata."},
    issuers:old.issuers.map(apply),pilots:(old.pilots??[]).map(apply),sources};
}
export function prepare(io){
  const batches=[
    packet(io,strip(io),"417fa9910936c94c2cc43e633f61b6b45efac8eddcf636989585decbe171fd9a"),
    packet(io,gated(io),"57f3f32ff2cce1d025fbcbd48b438c7ef22f52308752df0b2c6a0eefcf524feb")
  ];
  check(new Set(batches.flatMap(p=>p.sources.map(x=>x.cik))).size===84,"issuer overlap");
  return {version,main,producer,batches,admitted:0,approved:false,exportable:false};
}

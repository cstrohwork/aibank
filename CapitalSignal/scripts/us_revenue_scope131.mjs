// Scope131. US-only offline review. Preserve the normalized projection,
// even when the Q4 bridge can be reconstructed. No network or SQL writes.
import {calculate,visible} from "./us_cash_scope130.mjs";
const source="6bbe81a26c3b6acbcc1dbb1bdb26c36f0ae3bda8",version="cs227.us.revenue.131.1",vintage="2026-12-23";
const tag="RevenueFromContractWithCustomerExcludingAssessedTax";
const directory="0033713e7ea05deac80c2714142749f5b7d67a71e887a2e1eb5d84c0d4b7c2fa";
const root="CapitalSignal/data/fundamentals/";
// Projection filename, [CIK, Git object, gzip, decoded, rank, rank blob], Scope130 issuer digest.
const inputs=[
  ["0000012208-612ec75658a0d732c068b5210f65d19913ec79214e5ff025a437e469c35df072.json",["0000012208","ffbd8395dbb1edfcdd99b57425920f9b0a21f44b","dd2b94cbbc43313b80c54d397bbace6c882312ffa8018ee3e8b6fe79d32988df","d5507b16bee8c242bc76d159fd1c6f4d1e637835c488f904b2b82d6e87405f0c",1221,"ffbd8395dbb1edfcdd99b57425920f9b0a21f44b"],"78c171dc93a8a886469c558536bef846261cae2053d080abfb8acf961437345a"],
  ["0000026324-e830e14d92309c601d330ee9d1accd6d1e303fa8ad4db599ca0656954f45283e.json",["0000026324","89c505bf3d2a8b625a096bb687ea073adfbea6ed","8d788ce52b94322048d87c7933dd65c5f503a6224437f08c82a0bd4da8a39b26","4cfe053bf5e8969290a9c316e367cea7027f6ed7bdba000b6ef1a9292ba9e2d2",1236,"89c505bf3d2a8b625a096bb687ea073adfbea6ed"],"ba245ff875d7bec67d184b74c60aa8d15b2b54a88a227eaa74d87d1e927a97e6"],
  ["0000031462-0e77b3a252226029addb84a468062acaba435e30373b8e229c41e2f3f54cd09a.json",["0000031462","dcb6e516df43622308cf7788e34ed8372c724971","6727c4c59b0070a53f493202b1db09034a50c72900c881dd23910fc1712d9383","587862397b7129bcd00e0093519e6c038462824cde8e77ed1c3dba6778acf620",1244,"dcb6e516df43622308cf7788e34ed8372c724971"],"463de35f66a42b62ff56f83d726c747e2aa3249b2a5ba5152aa66d7df2ecb051"],
  ["0000047111-c78b86bbac197db60ec292307246969659e41bded4d7ed299eb628c919eba5ba.json",["0000047111","fb62c8345e5ff91f0cb6ad6589f7ac24e54e0f1b","6bdf0c6cb4ed27abecf51db287819f6b33678e980172521cd8af1c8005745d16","170c31776ee4f4da1e08fd7c2117cd144b7b32cba0f73ca52f643b0406bb7af1",1259,"fb62c8345e5ff91f0cb6ad6589f7ac24e54e0f1b"],"9c423383dde69749f97091faa304f7ecd8c200c43c3eeaf61d308c29f0e8ff2d"],
  ["0000062709-05a5106cceea5f43a204c10aa8014d55d90d546486a2ebf636673d963d4912f0.json",["0000062709","adbc9e96837ea45f8755e55fc537dec605f5fd24","c72ae5a5dd274d36d7a15dc104d89c56e2dff2b92e6092a40449a8cebadf7cbd","7c12d376e2b6fc637dc77c15525b3e7b89abc1906fbb6ad8a23bee4cd4d17c50",1266,"adbc9e96837ea45f8755e55fc537dec605f5fd24"],"d731c19285b3a0855c0ecf53a42e3a5f903c88a1809aa35b50dfea3be17417d0"],
  ["0000084748-ebc04691e3bee5501e4ff183a519176231d26451ef69bb1279831c69768cb6c6.json",["0000084748","44e27a9153d21edb3b92925a31c3d63c7e3b7a9e","a6a05151c96405581af84bd96682cc4d873d5a266414d275e72bb345f432cc53","75745151edc8aa9bc8cbac7dc26196695fcf6b42ada4d497f6cd2c49cac08bdb",1281,"44e27a9153d21edb3b92925a31c3d63c7e3b7a9e"],"7279e234c6c91f0010ffb91a084e91eb58025ae4a91cd6949049ea1cac08f02d"],
  ["0000097476-90073bf2af0305a6f6d9f4394fc76f99d4f401cfde816e569b2963696d0549e4.json",["0000097476","af1ed1d05d1e64565a791c0365fb7c43768826c4","5c9af0cda6267fd75705a5ab0a17ca96c8996cfe2fbc9a90635a6ceda5fd7b52","361fccf5ce65179bf41f60efb607d4f30a478cf268093ea46b46d9c7862be1a7",1292,"af1ed1d05d1e64565a791c0365fb7c43768826c4"],"1b45e6a3340f9b13e27f569e0dfd8c0c3e89080c4970183c7cfee662cdb5c0f0"],
  ["0000105770-45894c7ee2bf0b51fd82f6cf02f9cfb814eca2faade99ff6862d2977e2bf433a.json",["0000105770","a8a53703aa40935e772f4851471dc987b58f5039","4c0ca971921527e6bed6cea1045e5be3dfe3a789f92328561a7eb8ae3f018f00","51cc54c01938eeb006f3d0ce148b78a5f10cae9ef887c949809cd48e2ec69aa4",1302,"a8a53703aa40935e772f4851471dc987b58f5039"],"d0bc106efe2c3a221de475277335ceca958acd5fcac7bb861c3e8e0168008f8d"],
  ["0000216085-31accd91e84c98e3e01f89dc4d1f11c75eed44e241da7f1852fe72e7be1b3998.json",["0000216085","59fa02dc2b02c1c5849599d72bde26d607a62f4e","6673a8a86ae7077bbf3908a23c7dd1192e4cbfc698cc58df280321f6725bdf85","345a22a9e4c04f6e72cad3c8596bedbf69dd76dd718b9968b6e19397e746acb8",1307,"59fa02dc2b02c1c5849599d72bde26d607a62f4e"],"74ab38a5c056bb1311b5b6ed6ec35cb9063ee3090c5d2fccd7046af60a316908"],
  ["0000277135-0462d74108747f3621f2a9174c087360e5f727643e5bf37f3d487fa37de54333.json",["0000277135","2ba04910ad8b1b6a0a70981a862318a6a63506b0","75df7fb0b7f462fbe002d24c70280d6e7db72a4fe4b4aa0a3c83d89f5623c3e6","3f1790417da9d27bdd4f4a643acceb945f49ab3bfdc2cb61ce328d8d91fd273c",1310,"2ba04910ad8b1b6a0a70981a862318a6a63506b0"],"d42db86352d9eb0beb13d60ac5f309400f96ab38fc897614d3a7902e405514ed"],
  ["0000277509-bc611c0f69c6954ff37275d2a6300e948e49716450442b53a7452a44d7546ea0.json",["0000277509","446090758e2140e7cf03474e083c8e4fc6239f07","6098eb9ae97e7067a6602cbe1f57b29a5f58264402e4d88c4190c96fa7317988","7d2fe517102556224fe727f1ece286cf820a453b64c3f851286a762cc51c5468",1311,"446090758e2140e7cf03474e083c8e4fc6239f07"],"7ecb211b2ba1140799085888bc5bb26c5490e0ca0ae0bfe884b8521781852dad"],
  ["0000315213-0fe481bd3a8f5d162f320725c16ee84f742a944caa00da4c4b65426b3ac96440.json",["0000315213","9c7dae9e3225eef7937a32e81c7785efa8f5b00e","9465738c334c612b7444bfa3336e364bb81c1036326fd6dd4018634395518d42","23203e0bbbfe2da471222465d405756477da1bb2b411c5b687d26955abb5754a",1314,"9c7dae9e3225eef7937a32e81c7785efa8f5b00e"],"d120eb8a7067ef134b7eba7e4dfd9424eebcc3f7daf6a35a6805f2f237650349"],
  ["0000315293-40be3fa7aee0bffe5e322a2e515eb51a47196f1b0f3104ebdd196b70ab369f39.json",["0000315293","02f97cb76b3aa4efc1d90af1f78e3e3f0b6df7d6","617c5391069358a0a3afd6449216bcb22ed8aff7b73970f918de5c13db2fd557","5285fc44d32bd05377b1b1d91ea19ef39070917f308dc16dea8ac4dd3307d4ab",1315,"02f97cb76b3aa4efc1d90af1f78e3e3f0b6df7d6"],"39c018d48fcdba27c79a5186d48d9c93722a9956483f08d0260749be8dd61745"],
  ["0000352915-1d2ed70c85d7b438a7d0c85d527f01580ca33fabec7b88e37809f83bf1732c10.json",["0000352915","55412491b7e2e90d817f053d0ae9160b8b60c8d6","834511f90b3129f4f67cfaaf2f33ff30fbaf4d6f9348f3ef103da8d2c9994216","60bd366ee2224c8687551a1b0a7de6c3c5182d2393d701d2306b328477761ec5",1321,"55412491b7e2e90d817f053d0ae9160b8b60c8d6"],"1f7bd4a76dd75cbb9c66d629da0c9e38a0ede7ec1a749c11a8de5222822393e4"]
];
const ok=(v,msg)=>{if(!v)throw Error(msg);};
const line=x=>JSON.stringify(x)+"\n";
const day=s=>Date.parse(s)/86400000;
const catalog={tag,unit:"USD",vintage,
  q4:"Annual ex-tax contract revenue less first nine months from the same fiscal year. Check all competing period values, preserve projection nulls.",
  ttm:"Q4 plus following nine months. Reconcile those nine months to three separately reported quarters. Match the three revenue filing windows to both OCF and capex.",
  margin:"Trailing free cash flow divided by positive TTM revenue. Change is in percentage points.",
  growth:"Current divided by positive prior less one. No annualization of partial windows.",
  source:"One-based Companyfacts field ordinals. Filing-day evidence only. Separate source, period, calculation and input dates. No publication approval."};

// Match the exact fiscal window and filing, retain differing eligible
// values as veto evidence even if a newer filing agrees with the projection.
export function match(series,anchor){
  const rows=series.filter(r=>visible(r) && r.start===anchor.start_date && r.end===anchor.end_date);
  const same=rows.filter(r=>r.accn===anchor.accession && r.filed===anchor.filed &&
    r.form===anchor.form && r.tag===tag);
  if(same.length!==1)return {reason:same.length?"duplicate_ordinal":"unbound_revenue",rows};
  const r=same[0];
  if(!Number.isSafeInteger(r.val))return {reason:"unsafe_amount",rows};
  const rivals=rows.filter(x=>x.val!==r.val);
  if(rivals.length)return {reason:"competing_revenue",rows};
  return {fact:r,rows};
}
function windowFor(q,cash,series,start){
  const index=start+3,cells=q.statements.income_statement.revenue;
  const oc=cash.bridges["operating_cash_flow/"+start],cap=cash.bridges["capital_expenditure/"+start];
  const evidence=cash.evidence;
  ok(!oc.reason && !cap.reason && oc.ids.length===3 && cap.ids.length===3,"cash bridge");
  const anchors=oc.ids.map((id,i)=>{
    const a=evidence[id],b=evidence[cap.ids[i]];
    ok(["accession","filed","form","start_date","end_date"].every(k=>a[k]===b[k]) &&
      a.form===(i?"10-Q":"10-K"),"cash basis");
    return a;
  });
  const [fy,current,prior]=anchors;
  const qStart=q.statements.cash_flow.operating_cash_flow[index][2];
  const missing=cells[index]===null;
  const audit=[],reasons=[];
  function operand(name,ref){
    const result=match(series,ref);
    audit.push({name,candidates:result.rows.map(f=>f.ordinal),selected:result.fact?.ordinal??null,
      reason:result.reason??null});
    if(result.reason)reasons.push(result.reason);
    return result.fact?.val;
  }
  const annual=operand("fy",fy),now=operand("current_ytd",current),then=operand("prior_ytd",prior);
  const widths=[current,prior].map(a=>day(a.end_date)-day(a.start_date)+1);
  const days=day(fy.end_date)-day(qStart)+1;
  if(fy.end_date!==q.periods[index] || fy.start_date!==prior.start_date ||
    day(qStart)!==day(prior.end_date)+1 || current.end_date!==q.periods[start] ||
    day(current.start_date)!==day(fy.end_date)+1 || days<84 || days>98 ||
    widths.some(n=>n<266 || n>280) || Math.abs(widths[0]-widths[1])>3)
    reasons.push("fiscal_mismatch");
  let strip=0,previous=fy.end_date;
  for(let j=index-1;j>=start;j--){
    const cell=cells[j],end=q.periods[j];
    if(!cell || cell[3]!=="reported" || cell[4].length!==1){
      reasons.push("missing_discrete_quarter");break;
    }
    const [a,filed,form,tax,concept,s,e,amount,u,override]=q.sources[cell[4][0]];
    const cashRef=q.sources[q.statements.cash_flow.operating_cash_flow[j][4][0]];
    const x=operand("quarter_"+j,{accession:a,filed,form,start_date:s,end_date:e});
    if(tax!=="us-gaap" || concept!==tag || form!=="10-Q" || override!==null ||
      a!==cashRef[0] || filed!==cashRef[1] || amount!==x || u!=="USD" || cell[1]!==u ||
      cell[0]!==amount || cell[2]!==s || end!==e || day(s)!==day(previous)+1 ||
      day(end)-day(previous)<84 || day(end)-day(previous)>98)reasons.push("quarter_basis");
    strip+=amount;
    previous=end;
  }
  if(!Number.isSafeInteger(strip) || strip!==now)reasons.push("ytd_reconciliation");
  const q4=annual-then,ttm=q4+now,fcf=oc.amount-cap.amount;
  const direct=series.filter(r=>visible(r) && r.start===qStart && r.end===fy.end_date);
  audit.push({name:"q4_crosscheck",candidates:direct.map(r=>r.ordinal),selected:null,reason:null});
  if(direct.some(r=>r.val!==q4))reasons.push("direct_disagreement");
  if(!missing){
    const cell=cells[index],r=q.sources[cell[4][0]];
    if(cell[4].length!==1 || cell[3]!=="reported" || cell[0]!==q4 || cell[1]!=="USD" || cell[2]!==qStart ||
      !direct.some(t=>t.tag===tag && t.accn===r[0] && t.filed===r[1] && t.form===r[2] &&
        t.taxonomy===r[3] && t.tag===r[4] && t.start===r[5] && t.end===r[6] &&
        t.val===r[7] && t.unit===r[8] && r[9]===null))reasons.push("reported_q4_basis");
  }
  if(!reasons.length && ![q4,ttm,fcf].every(Number.isSafeInteger))reasons.push("unsafe_amount");
  if(!reasons.length && (q4<=0 || ttm<=0))reasons.push(q4===0||ttm===0?"zero_revenue":"negative_revenue");
  const reason=reasons[0]??null;
  const cash_ids=[...oc.ids,...cap.ids];
  const inputs=[...new Set(audit.flatMap(x=>x.candidates))].sort((a,b)=>a-b);
  const last=[...inputs.map(n=>series[n-1].filed),...cash_ids.map(id=>evidence[id].filed)].sort().at(-1);
  return {start_date:qStart,quarter_end:fy.end_date,period_end:current.end_date,missing,days,
    audit,inputs,cash_ids,last_input_filed_on:last,reason,
    q4:reason?null:q4,ttm:reason?null:ttm,margin:reason?null:fcf/ttm};
}

function issuer(io,[file,[cik,blob,packed,decoded,rank],pin]){
  const raw=io.read(root+"read_projection/"+file);
  ok(io.sha(raw)===file.slice(11,-5),"projection pin");
  const gz=io.read(root+"companyfacts/"+cik+".json.gz");
  ok(io.sha(gz)===packed,"packed pin");
  const plain=io.unpack(gz);
  ok(io.sha(plain)===decoded,"decoded pin");
  const d=JSON.parse(io.text(raw)),cache=JSON.parse(plain);
  ok(d.issuer.cik===cik && d.as_of===vintage && cache.cik===cik &&
    d.issuer.companyfacts_url===cache.source_url,"identity");
  const cash=calculate(d,cache);
  ok(io.sha(line(cash))===pin && cash.metrics.length===35 &&
    cash.metrics.every(r=>r.status==="source_review" && !r.reason && !r.exportable &&
      r.value===null && Number.isFinite(r.review_value)),"cash source");
  const series=cache.fields.revenue.map((r,i)=>({...r,ordinal:i+1}));
  const windows=[0,4].map(j=>windowFor(d.views.quarterly.statement_history,cash,series,j));
  const [a,b]=windows,metrics=[];
  ok(day(b.period_end)+1===day(a.start_date),"ttm continuity");
  for(const [field,metric,kind] of [["q4","revenue","quarterly"],["ttm","revenue","ttm"],["margin","fcf_margin","ttm"]]){
    const end=w=>kind==="quarterly"?w.quarter_end:w.period_end;
    function add(indices,calc,reason,value){
      const w=windows[indices[0]],period=end(w);
      const ids=indices.map(i=>windows[i]);
      metrics.push({key:[cik,kind,period,metric,calc,vintage,version],cik,metric,period_type:kind,
        period_end:period,start_date:w.start_date,as_of:vintage,calculation:calc,formula_version:version,
        currency:"USD",unit:field==="margin"?(calc==="actual"?"ratio":"percentage_points"):
          calc==="actual"?"USD":"ratio",windows:indices,
        last_input_filed_on:reason?null:ids.map(z=>z.last_input_filed_on).sort().at(-1),
        status:reason?"held":"source_review",reason,review_value:reason?null:Number(value.toFixed(12)),
        value:null,exportable:false});
    }
    windows.forEach((w,i)=>add([i],"actual",w.reason,w[field]));
    const length=w=>day(end(w))-day(w.start_date)+1;
    const reason=a.reason||b.reason||(Math.abs(length(a)-length(b))>3?"duration_mismatch":null);
    add([0,1],"yoy",reason,reason?null:field==="margin"?100*(a.margin-b.margin):a[field]/b[field]-1);
  }
  return {cik,rank,file,blob,packed,decoded,cash_sha256:pin,source_url:cache.source_url,
    revenue:series.filter(r=>windows.some(w=>w.inputs.includes(r.ordinal))),
    cash:Object.fromEntries([...new Set(windows.flatMap(w=>w.cash_ids))].map(id=>[id,cash.evidence[id]])),
    windows,metrics};
}
export function prepare(io,group="all"){
  const index=["1","2","3","4"].indexOf(group);
  ok(group==="all" || index>=0,"group");
  const raw=io.read(root+"sec_listed_universe.json");
  ok(io.sha(raw)===directory,"directory");
  const ids=new Set(JSON.parse(io.text(raw)).securities.map(x=>x.cik));
  const subset=index<0?inputs:inputs.slice(index*4,index*4+4);
  ok(ids.size===6019 && subset.every(([,x])=>ids.has(x[0])),"listed");
  const issuers=subset.map(x=>issuer(io,x));
  return {source,version,vintage,catalog,directory,group,issuers,approved:false,admitted:0,exportable:false};
}

// The review owner can reopen up to four issuer pairs at a time.
// A scoped replay has its own pin and is never a full-set certificate.
const receipts={
  "1": "2cf0a339dddaa1f4154ea1b5fdb8c247d7a68c7df0f5cb71d481b5c56eaa99ce",
  "2": "a4997570287d461fc3a3c813bcef6728ae918b3eb0093e404caeb07c9fba114c",
  "3": "aeaf3026e6590b83c42bb25d3b979878eb750a80634b7bfc6f3849ed96ddbad4",
  "4": "22f6b4751b90890a965eeafd1b555ff38f7deb1ed1b08b6b9518ead417ab2cd3",
  "all": "6051af0d9e1821eafdd0b39a23a9811135cffeaee590cf04cb4bccfbced500e2"
};
export function replay(io,group="all"){
  const data=line(prepare(io,group));
  ok(io.sha(data)===receipts[group],"review digest");
  return data;
}

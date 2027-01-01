// Firm 13F only. Offline anti-join controls for a bounded review, never grants.
// Read archived files at source and the role sheet separately at #593.
const source="71ba223e828df2a3d28e26062c561056cfed5ee6",main="db283bd34dc8720fb709587f1c48be39a1f2bace";
const roleRef="1152e6f243a8a48f1573c14925879c390ede4fd0";
const roleHash="54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff";
const manifest="3edf8ece6e3f5c36029235da4cb6cce421b77328aec42d8dcb5feba0a406466c";
const period="2026-09-30",dir="CapitalSignal/data/";
const pins=[
  ["0001021944-26-000015","54027ebb749f6fe7b3ef2de134e7ca244ab64c2e","0d6ca0b721b715cb4c7cc8480c89ebedca5b36ba6fa586b172f9d3c2507e695e","54876ea8ee8ba46379842f47e0c9fcd43835d76afcabe0a3357d6bc88bbead31","0001021944",190,179],
  ["0001080107-26-000007","4b528234cf18e0d31f96e18412e02f2c87e828a8","2ea1ee7791eddb0c0aa0d158245648c56fdd3e22755f1286b3fb71fb4f217259","8984f38cac18d258e188b9d1187ac110845ba083dcb3e438aa377c4d6b2348e5","0001080107",1605,1593],
  ["0001104659-26-119380","9af81026d94e9c33ea6137565019375c8abd348a","9f9dffbafb81c73895e8c32eea9a60ec1fd1c0070e2a44970a0005d1dfe35f05","880660e9b7c83a07ffe2deb10acfac15ae1d86cc19b34f0a0492ce48ca0056fa","0002000314",557,557],
  ["0001386935-26-000006","edeab2d22224baa79082e53e0d7bbb0381926517","14f0e4adf9563c59d57dfb2306149b2794553ae3d4b9699401f3b1cdf9ccab0a","1fd9fd6b66d1a759f5fe655f30f55a9e4c7d51be759c0b83bd56355d289d72c0","0001386935",576,568],
  ["0001398344-26-020162","4d310516c1abc12da5b298f290e5eb9ce4e454f3","055d424aef2a0e998bc79195a30631de3ebf8354a6aa2e1e91ad4dbeea0456e0","59d12c61803417de2a9ea918bd04a8ac3411b202074e872f8a2066002edd58be","0001695078",351,351],
  ["0001398344-26-020192","6fa3c678baad90d50a0f20444bad7986bb231e76","b7ad3da5178548219024ae0f61a8475d751ca640a10c3da45fe2b9489e8df5f0","2267df9bc662c976bc8493f2519e7f3af11c080790481b5ee0035b8170a19cb1","0002105684",141,141],
  ["0001481045-26-000015","a4101c907a98efb7b132b5dd46fba90cfa1b4eb4","6d12a6ca904a8e123b7aa3b3f12e88269861b87013d66cb254d1a2aaa42e4fa9","5322b049971b935bb1f87ee4aaef07c8c1bc195e938c400dea876c9e0074936d","0001481045",1641,1577],
  ["0001540944-26-000005","9dcb6eebee0db8cf085414d6da11c81f9eaf55a7","5ce31671ec33b26663454aa974ecf6281a2b42d7b7f7a38d68c0f942f917a35e","d3aea4f8259e230ce6b20cee675b1395f85462679ffb889db8913301808f549a","0001540944",158,158],
  ["0001664656-26-000006","c57724577bfd33760ace60983579142decd8f621","6ac050d5ed5cd148a7bb5a044d9bafc9c336e69a2d51dda8c5dec20b9210d954","d1dbd1e79103314a43649c8cb3eafb2c01e420f1bf9c54ad3893cae96f314915","0001664656",119,119],
  ["0001696731-26-000004","3389c8ca4b5fe517d48632b300a052ad97b5c6f1","5d337e4a6b3345ed0ec2c7991baf36ba1d3975a6e57377a0bc174d61ac5c7c65","192f16bb9e3930f8e0b62b0bd07cf61a2dab5fa0811f6790b28605bf23943354","0001696731",58,58],
  ["0001705819-26-000084","a895203b5f60188911254a02bfd323beda527087","432d29b67e7c9c80e7b584bedcc2ecf7bb8cb2b6591b68c8aabd9b420565bf1e","f2f4a90101b7b14af09c378e6af75a3c657d73b88303a7e11246694b7e7ca01a","0001767617",71,71],
  ["0001764970-26-000007","b914e49c333ca112bca9ed9150b7df282a3c1aca","8b8199eadf544fc04c845cf4a3adf995b611c86512da28d02fed12d4125f5419","a443c58b9f9a0ff196b393fca4b36ddccfe574dad9335d2d95a9ce943d7730cc","0001764970",392,391],
  ["0001789310-26-000004","727427d54384d63a9dc77fc178818305736b40b9","2cf8f4aa18afcaad659a20f2965fc1c3b828b302ec741410c0fc0ec1494fd7c9","7cb3df3dbff4ef98e282e39dcd9aa1b775d02075d0226c61f91cff0e8d6a3e18","0001789310",95,95],
  ["0001894921-26-000005","689daf0548194e2c556cf3e557b9c4d2ccadcaa8","c039060f611605587610f4ed6614bdcc648bd6d865ddc4b570d901a34a51dd35","3064696d7bf922762f9ebc24169003952d1603a35d7aece42ded3023ca148c76","0001894921",106,106],
  ["0002003557-26-000005","ee431eade2ed9ae663c1037fa90eb90023d979be","65fe681bc17dc455fb2a6e088112def1478835f7d6a3e97821b20c5613b6c788","2d991545d99af223600375bace8f55309a49f4287f1ddfe9b325aedaa4574d00","0002003557",288,288],
  ["0002012031-26-000005","177eb69e88e4c4486d204817aa27d213eff7b044","adcd4eae2bf153eed8af3da0442e4629458baf0525adf96b291c66c3ef70785b","8e81ca9207cf5395912a8bd121247e45c0d1a965e04e4794cf4223098a52065b","0002012031",908,908],
  ["0002012674-26-000006","292f9e87079b1f1dbf4f943fa8a37c4d4a0a0351","c4d6a3f5c6af3ac31e866e4278669980d125ad9d48149c82de36005c60a3da82","c7724b15f49edcaf5c7cb50928a5ed002d3015ed8f94728632c5b4c3cf3153d2","0002012674",125,118],
  ["0002015721-26-000002","d6a07ed3a9739ecb2f673f62e9ced355a8899b15","47ce4de50e55f56a50ee77f8129ecca09381b086eeeed2e9342ce2dc28f6251b","4d74e15a83d3964282797c987d5fdcedbcde3de8533ab4ec498d9d02b2764807","0002015721",218,218],
  ["0001848237-26-000014","3ad179df056c79af437c73529666c3cf6f8c4a29","eee8369312323b529e8fb96aed52d7f0d4cd294fc400beaf4d0931e6e6e3e7e6","ed11a4a9eaea158b66ee782d378767cea33216ed66bda51006c0675a60ad858c","0001848237",32,32],
  ["0001398344-26-022269","59dfaa6589247382a052a87e703f1f4e14a35561","1a398dd51f52c8b5181727626af0f2e9764602668a4c1502a6eff80b7a80dbcc","a4bca94256ef0484e4b397f307c00edce90f9ee5fde13ec88ff5919e5a5e5420","0001670322",14,14],
  ["0002170497-26-000004","8dcf114772c8a6708014e9a6f4643cbfa3b28f15","5dcf6f949a887d4397698d5760606bc34c137a245cc86bd2915952188a0e26ca","20b835081dee0459652861019dea793bee00f823af42186c7b16dde4b456a245","0002170497",84,84]
];
const mirrors=[
  ["0001021944","4245c3c19f58db1c2aeb498dd23b2a4cd3b6f450","c1952bb4e9f44549d567978db1f6a57f97c46a6fc57447f1ce4ba011d51876b0"],
  ["0001080107","a2ea136019744d04e7ee88de214fddff624a20f9","56d60eaf91d22064eb3c14f8f4ba7b020101cb0092698008c60a06143e7e4005"],
  ["0002000314","c2cc6acb0fa40b8ca0b39e3f15dddf6598aa7a07","cf0555e0d578e8ed8b559e6575285fdfd283c2ff437dd9d9f93f7f9b6b670f7b"],
  ["0001386935","d9687318cc0866586117a742b3db12040f0beb7d","202dc119fe53d02cba7a7a33cc3c2f9c729243158d120210291c42e2e1661c19"],
  ["0001695078","4e9ba6977189830171cae8bd74cbc50438187090","79d383bee776cac9a7a181deb771437eeaecbcd8a1bf264243da869c324f150a"],
  ["0002105684","9fe4db0744adff297d80cdafddef08d8619bbf16","de1b3c01c637edfcc1d469a4d11f8cf8981ff54f3d0ccf0044197ee5d2b50f42"],
  ["0001481045","0c6b15e56c1fb4dfe76b1a09a312290de9acb274","39a53151a1f704fd42805ddd3f2f55bed77eb551b8c93fd89954db5d0c5a15a0"],
  ["0001540944","f05e05a554d5a67c3a940d3e2afacbf225246839","8e6547d0f6abdd7d623e0b64e428ea064affc7f2e6e07ba82a8d38e48637b2e4"],
  ["0001664656","53703d7ad406a0bf0412a4d860dcc75a8b15e796","694ce1460f121cc9fb52793c0004389f54fed27ba10cd4b8aee0d9b2d4dc94d5"],
  ["0001696731","8530ff9694a01c13aa247eb3fc03957d61783de4","b159e4bf2c7c91d707ce87d4abcfe59094364881f00c68e62d6a8efdf83a2b40"],
  ["0001767617","84b42300ba46709f1bcf0d4f0dd4136bb4ce2c70","ee8b4f765fa9414c88483060f29b302c1cb7bb2c0d91c64c28fa2f3c8398fe7c"],
  ["0001764970","2e7fd00977e591bec3760d4bac7a5890da5ee461","f95beac28c57ebb84fbf8e9cf2e391e1808e8bfc60cb0395b05d7978c46253ff"],
  ["0001789310","15296e8e0a1ed99afa12a893f4a8ec249c69e143","b2c5826ab9642d6edfa2b15dce4da036cb3364f39d959ba511f1151bd4c73f08"],
  ["0001894921","4cab3d09723588a8941338be13f40047fdcba160","490a89a423d1d9f5359db41bce8b4d963c904ef54b8af6ba59294fde990a0603"],
  ["0002003557","28bbb4eea04b4c157df6a31136e6e23b7dc6cc35","22b2f7184ed18be688d8f94d2667510fdeec72709738c8eb363dfc7b2778753e"],
  ["0002012031","297f25e2e5daa4477d4f7a179f145b44a939b700","58cf40a605d28429fa3f744a1c281dffbefd697e04fc3e29a88a0096240d7f8f"],
  ["0002012674","6d90063f8c3dea8553b1347830c4d6291fdc6132","7b8cf8be23f891aefabe1b28c21a887780fc4537a713162e2371ce3c829a01e4"],
  ["0002015721","ab0c445f36a7216adc7de667b64d3b4199b0fe7b","c9341a0b12e76877204e072b3855af18e2333d16eefb7acdb0082caf50250605"]
];
const requireThat=(x,msg)=>{if(!x)throw Error(msg);};
const line=x=>JSON.stringify(x)+"\n";
const hash=(io,rows)=>io.sha(rows.map(line).join(""));
const id=t=>t[6]+"/"+t[7];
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
function order(a,b){
  for(const i of [0,2,6,7])if(a[i]!==b[i])return a[i]<b[i]?-1:1;
  return 0;
}
function pinned(io,path,sha,plain){
  const bytes=io.read(path);
  requireThat(io.sha(bytes)===sha,"input "+path);
  const raw=plain?io.unpack(bytes):io.text(bytes);
  if(plain)requireThat(io.sha(raw)===plain,"decoded "+path);
  return JSON.parse(raw);
}
export function compareMirror(d,m){
  requireThat(["accession","form","filing_date","source","report_date","manager_cik","manager_name"]
    .every(k=>d[k]===m[k]) && m.amendment_review_required===false &&
    line(m.source_filings)===line([d.source]) && line(d.holdings)===line(m.holdings),"mirror revision");
}
export function prepare(io){
  const m=pinned(io,dir+"ownership_market/manifest.json",manifest);
  requireThat(m.report_period===period && m.source_revision===source &&
    m.tag==="ownership-market-20260930-7000b84589048e60","generation");
  const roles=pinned(io,"scripts/us_snapshot_roles.json",roleHash).filings;
  const catalogue=pinned(io,dir+"history/catalogue/2026Q4.json.gz",
    "3e6fd14b055c92ca2a5201ab6f6fe1b46a437d26c2c9223d69748d2bae1b84b4",
    "147a45017f33d7082167c570707c1183168ef253508ea07aa98d2901ae31dd71");
  const cohort=new Set(pins.map(x=>x[4]));
  const revisions=catalogue.filter(x=>cohort.has(x.cik) && x.form.startsWith("13F"));
  requireThat(roles.length===18 && revisions.length===18 && cohort.size===21,"population");
  const ledger=[],controls=[],denied=[],rejected=[],classes=[],reasons={};
  for(const [i,[a,blob,packed,plain,cik,n,k]] of pins.entries()){
    const d=pinned(io,dir+"history/normalized/13f/"+a+".json.gz",packed,plain);
    requireThat(d.accession===a && d.cik===cik && d.manager_cik===cik && d.manager_name &&
      d.form==="13F-HR" && !d.amendment_type && d.report_date===period && d.value_unit==="USD" &&
      d.holdings.length===n && d.filing_date>period && d.filing_date<="2026-12-31" &&
      d.source==="https://www.sec.gov/Archives/edgar/data/"+Number(cik)+"/"+a+".txt","identity");
    const role=roles[i],cat=revisions.filter(x=>x.cik===cik);
    if(role){
      requireThat(role.accession===a && role.normalized_archive_sha256===packed &&
        role.source_rows===n && cat.length===1 && ["accession","filing_date","source","form"]
          .every(key=>cat[0][key]===d[key]),"role witness");
      requireThat(mirrors[i][0]===cik,"mirror identity");
      compareMirror(d,pinned(io,dir+"13f/"+cik+"-"+period+".json",mirrors[i][2]));
    }else requireThat(!cat.length && d.filing_date>"2026-11-20","catalogue cutoff");
    const rows=[];
    for(const [j,h] of d.holdings.entries()){
      const {tuple,reason,title}=project(d,h,j+1);
      if(reason){
        reasons[reason]=(reasons[reason]||0)+1;
        rejected.push([a,j+1,reason,title,h.share_type,h.put_call]);
      }else{
        rows.push(tuple);
        classes.push([a,j+1,title]);
      }
    }
    requireThat(rows.length===k,"screen count");
    (i<19?denied:controls).push(...rows);
    ledger.push({accession:a,reporter:"cik:"+cik,source:d.source,revision:"original",
      portfolio:period,filed:d.filing_date,acceptance_cited:([null,
        "2026-12-31T08:59:52-05:00","2026-12-28T13:41:42-05:00","2026-12-28T09:43:33-05:00"][Math.max(0,i-17)]),
      witness:i<18?null:i===18?8288490004:8266977002,
      first_filing_cited:i>=19?d.filing_date:null,first_public:null,latest_position_update:null,
      trade_date:null,effective_date:null,revision_complete:false,raw_verified:false,
      catalogue_and_mirror:!!role,role:role??null,
      disposition:role?"manager_role":i===18?"unit_and_role":"positive_control_only",
      blob,packed,plain,source_rows:n,screened:k,rejected:n-k,ordered_sha256:hash(io,rows.slice().sort(order))});
  }
  const legacy=rows=>hash(io,rows.map(t=>[...t,null,null,null,null]));
  requireThat(legacy(controls)==="aacdeea66b9838ba6412b9fbb8785be43c54902b5386b2cb2ba69a1ab873782f" &&
    legacy(denied.slice(-32))==="b0576b62ac3d3a5957172c203ed2e21bf51c16926f4d95cb226a9bf78a3f8fd9","prior controls");
  const overlap=[];
  for(const t of controls){
    const collisions=denied.filter(y=>y[0]===t[0]).map(id);
    if(collisions.length)overlap.push([t[0],id(t),collisions]);
  }
  return {source,main,roleRef,roleHash,manifest,generation:m.tag,preview:m.published.firm,
    catalogue_cutoff:"2026-11-20",mirrors,ledger,controls,denied,rejected,reasons,classes,overlap,
    admitted:0,approved:false,physical_checked:false,host_checked:false};
}

// Use only with a scoped 98-row response. Deny any ordinal on a held
// accession, even unknown ones. The class witness travels separately.
export function compileProbes(p){
  const veto=new Set(p.ledger.filter(x=>x.disposition!=="positive_control_only").map(x=>x.accession));
  const names=new Map(p.classes.map(([a,n,c])=>[a+"/"+n,c]));
  const expected=new Map(p.controls.map(t=>[id(t),line(t)]));
  return function probe(tuples,titles){
    const pending=new Map(expected);
    requireThat(tuples.length===titles.length,"titles");
    for(const [j,t] of tuples.entries()){
      requireThat(!veto.has(t[6]),"whole accession");
      requireThat(pending.get(id(t))===line(t) && pending.delete(id(t)),"control mismatch");
      requireThat(titles[j] && titles[j]===names.get(id(t)),"class mismatch");
    }
    requireThat(!pending.size,"missing control");
    return true;
  };
}

// Join the protected Scope125 pre-exclusion result only. Additional
// revision/veto lists and independent physical validation remain mandatory.
export function bind(p,physical){
  const rows=physical.pre_exclusion;
  requireThat(physical.quarantine===pins[18][0] && physical.approved===false &&
    physical.admitted===0 && rows.length===p.preview.filing_count &&
    rows.reduce((n,r)=>n+r[4],0)===p.preview.position_rows &&
    new Set(rows.map(r=>r[1])).size===p.preview.reporter_count,"population");
  const lookup=new Map(rows.map(r=>[r[0],r]));
  requireThat(lookup.size===rows.length,"duplicate accession");
  for(const x of p.ledger)match(x,lookup.get(x.accession));
  return {matched:p.ledger.length,approved:false,admitted:0};
}
export function match(x,row){
  requireThat(line(row)===line([x.accession,x.reporter,x.filed,x.source,x.screened,x.ordered_sha256]),"pre-exclusion mismatch");
}

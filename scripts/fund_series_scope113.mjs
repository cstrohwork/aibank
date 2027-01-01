// Private replay with Node 22+ and a checkout of the pinned data revision.
// node tests/test_fund_series_scope113.mjs ROOT NEW_OUTPUT
// March keys lack the dated companion. Use the retained Q2 filing catalogue
// b7d7f01de253e43b231a51bfb59b2122afd7511e to locate registrant candidates,
// then require the actual normalized series and report date. Never infer an
// amendment or filing absence from the dated tree. September is anchor-only.
// Pin columns: dated file and SHA256 (null if absent), accession, packed and
// decoded normalized SHA256, dated and normalized Git blobs.
export const main = "1803c07a55d2af8677180499da671ac7a24c43ff";
const pins = [
 [
  "S000001966-2025-12-31.json",
  "20de1fa53507ac94f431173e3c507f769e78b4d4035860b92d853518f0e79c72",
  "0000940400-26-008306",
  "c331ac1257bdd8978f1b3c3dfab496be40dcb869ea05229ac2df31b8762e854a",
  "20de1fa53507ac94f431173e3c507f769e78b4d4035860b92d853518f0e79c72",
  "70bcebe7724330e10bb6854a9558a846935cd445",
  "31c24b6a02eea0b5139105314e639636a377bdce"
 ],
 [
  "S000001966-2026-03-31.json",
  null,
  "0000940400-26-021309",
  "53ab72231e9bffd1ab9acc920b63543f7d5593c810f01ab75a859864832950f2",
  "1da75d9074aef0c79e87b16e3fbf9a70c124fa853c04e54627803d7d4b499189",
  null,
  "daf1fe907c21e2604d481ee44dff81596883ef82"
 ],
 [
  "S000001966-2026-06-30.json",
  "6eb9c35ca3f7581381a482971d141556e1b7748359ea1eab9d8b528841d24111",
  "0000940400-26-035430",
  "ba889610e7a808096234fc61c004a2ca38cb4321761dd3326d6b8475615068f2",
  "6eb9c35ca3f7581381a482971d141556e1b7748359ea1eab9d8b528841d24111",
  "7364276c4a28516baff86499231646c502a691fc",
  "35cde4050264daf76985debc2519f8a352db8924"
 ],
 [
  "S000001966-2026-09-30.json",
  "21010ffe39a1a937892e35eba98378164840a2e4848d4b771cf09ac79f44776e",
  "0000940400-26-048273",
  "70e61727148c1dab740672489454c7a2e1d7c314bac4e0ae8729d4592d088aae",
  "1f4f0546d038928464708fa557397682f8d5f5657d39bda3f889d4b19aa7021f",
  "f3c1a92ce5cb63c975722ca882e471e20b48b2f3",
  "d7434b16415bfc3adb331017a282bd94aab6577c"
 ],
 [
  "S000002177-2025-12-31.json",
  "0a5e439d96cfca68f382a61dbe3adf03b93e13bef46dec6d6d0b87cc973e2c93",
  "0002071691-26-004216",
  "bcc1256d1dd3ce34a4d083c67b7d176405b149fdc2b4de0652e518fdda5207b1",
  "0a5e439d96cfca68f382a61dbe3adf03b93e13bef46dec6d6d0b87cc973e2c93",
  "dd34b083f628e7a435e576018488bd332bf23699",
  "d0bfb0cca16c9cba3bcb218f3e03ce02682dad77"
 ],
 [
  "S000002177-2026-03-31.json",
  null,
  "0002071691-26-012465",
  "f35af1d6e3276339f6305954f21061a5d46a7a97b1d5cb49aafe6fbe3e6ce733",
  "7ecb84d045e621e2d86c227ddacb03d5378fbe62bdfb62468c2f623f9c636079",
  null,
  "30a0c3dbe4b77038d222371c443d67042a48cb25"
 ],
 [
  "S000002177-2026-06-30.json",
  "0c95cf4100a76c1cae163b347d7395b0ba9c125d35e9406305050eae95a09d5a",
  "0002071691-26-019771",
  "734a833046381a4580256b6ae0971efc8a1a898afd77f859d92752528c505768",
  "0c95cf4100a76c1cae163b347d7395b0ba9c125d35e9406305050eae95a09d5a",
  "e9c66d5d2307baf1cee9f1f3f8c4cdd4488f956b",
  "9a22f49c49c34f174f10af4e02d6fd75f2ca4244"
 ],
 [
  "S000002177-2026-09-30.json",
  "da6d24db8569dcd1c1f5012e8091032101778c1b9b8a81ede35d522e00afe798",
  "0002071691-26-029095",
  "53bf5a01fdccd65b78cd367d4bcbad38ea4f88d5828efd432f60f8c32d40448c",
  "dbc401c905be6d9c0f4bba0f26799de309018c14baad8ef5d745164ed67f88ee",
  "f9d83ffea584cfdbbad05aa241581f22e1749b3d",
  "e43c5f74d8db6949a8fe935e8ce39acf06dfa23b"
 ],
 [
  "S000008231-2025-12-31.json",
  "da1dfd948892f512294df1d0280b083e93a84253083faf092b3aec3ce97cace9",
  "0001193125-26-080765",
  "14ed15cb8aa0a93919af23bf0d29011939475127c8e25d3688e24a4b33840c95",
  "da1dfd948892f512294df1d0280b083e93a84253083faf092b3aec3ce97cace9",
  "9ad70687abf285ff2a01f181d473cd4b3d81c331",
  "f090848e8de296a4f2c12a254d855146b23eb16f"
 ],
 [
  "S000008231-2026-03-31.json",
  null,
  "0000756913-26-000271",
  "9518c3cc92e656298dbb6e4923acccf9fcf529795bdcc95e4bc2ae1baae9324b",
  "af279c77eacd5e165aaebfa1cbc521b4279a8fea0311df88713d83b7edcaccc2",
  null,
  "bfdb4aa8194c3e835869fce0a1fa988784634503"
 ],
 [
  "S000008231-2026-06-30.json",
  "c1f4c57cb837567cc6744a6645d44ed8ffa093639a921514c40736ac47fa059a",
  "0000756913-26-000572",
  "56fd23028cbfac1c5004fe60620b792514d9bf6e63e6b28b04bd795d9b9953f8",
  "c1f4c57cb837567cc6744a6645d44ed8ffa093639a921514c40736ac47fa059a",
  "8936644ff03e63cd3176def9f603d0a7e99b8d20",
  "72304b0dba432621bc6ab5f5011d39e0623da9b4"
 ],
 [
  "S000008231-2026-09-30.json",
  "a3c10047d68d0f8af80d1adab185d3a03aae9d55cd8cd95ea4520b1ab0d66488",
  "0000756913-26-000863",
  "90d3a3a7633795428f050be69605cb092551312dbf57d39c72c6e71f7e037ecb",
  "df8123f5c552dfdebab7261e95cb819c796eaf2c669dd4adb83cb2a2b52593b2",
  "9bc1062e1b01734229ea26753b8475d3f1cb3ca0",
  "6b6d853f4e2a2b6025fc2c6624c73709ef31dadc"
 ],
 [
  "S000012821-2025-12-31.json",
  "a24c4a4c098f38ab7fbea727eb91ccbb4aecd60c1cc72630de7a8483ca7883e1",
  "0001410368-26-017983",
  "b8df75350d5613f3360d3143b49a91bbfa76b03fbe820194ab1ce9e6a911a98c",
  "a24c4a4c098f38ab7fbea727eb91ccbb4aecd60c1cc72630de7a8483ca7883e1",
  "a2fffefa8922e1137dbd5aa11176fc2b957a1c1e",
  "fa3de1afc31bc080977c30bd1ae0622acabbf495"
 ],
 [
  "S000012821-2026-03-31.json",
  null,
  "0001410368-26-051051",
  "c2329a2f1d7ca743f595f9dc89162f7d73422a65ba7a75a85fea7a1bbff967a3",
  "bcd982f10403a930c81a6f2c3659361ff8ccb4049d7ba56f7ebfc5a40b501bcb",
  null,
  "1ca24d5947cc750864a20658eec5fbc525d834fb"
 ],
 [
  "S000012821-2026-06-30.json",
  "34fc3d9891385d0a138988bc6d2ce23634e72b4c77bd8c5019b7f6cefd9dffe0",
  "0001410368-26-086881",
  "d3dcc24e16da577dcf8365ef3b20930815bf727c7fd14ad39fa9dd1aac96e597",
  "34fc3d9891385d0a138988bc6d2ce23634e72b4c77bd8c5019b7f6cefd9dffe0",
  "d866e04d6977e93387f80716b1716ef097637730",
  "46ef21d411730b368d16d9f7bc3045866ec34674"
 ],
 [
  "S000012821-2026-09-30.json",
  "cd235f9e0d65d3ff5ed49c2dd4933381faad01d5a887eb51400e0cab4d3945c2",
  "0001410368-26-120769",
  "3ce4354d0e1b6a2cbc6d5cff43b12cc1a9bcd3703041d9e5d67bd55d7435940b",
  "37823291a0177a6911959c709abab0bed1d709c07f3a5f21d83074d8d947a3f2",
  "69b1dc237f17265da386669b2b77005d476543bd",
  "fcd9f4cc660b213e9060afd5d223643992783fe4"
 ],
 [
  "S000061813-2025-12-31.json",
  "bf1a4eca6ac89c7a3bb0e7cfbae66c7b1f81eb7888576131eef637352308edfb",
  "0000790166-26-000138",
  "fb67cca231ec0fe735d8cddf7551cb2590bba1d8f34d974e264ccbcf20a26b24",
  "bf1a4eca6ac89c7a3bb0e7cfbae66c7b1f81eb7888576131eef637352308edfb",
  "697ad42c332de63a6c998d44b33c93001c778968",
  "5bc9367b93cc9e22476b6e4bd993acd49bc415dc"
 ],
 [
  "S000061813-2026-03-31.json",
  null,
  "0000790166-26-000358",
  "bc1c71f3be6c59984bb5d59a19de21e6b63dd59a6b33a2c0b3c80b44c62996e6",
  "8d7cdd6751f48aa2ea0daa6d4e28f0cfbbfbf306fc2a07d48751a3caf12e76c1",
  null,
  "2c61e908a814fe1b40be747be9924925d719850d"
 ],
 [
  "S000061813-2026-06-30.json",
  "59901c7ef26aa61b2c721b43786d74631d3ab603ccfa71f8764caf7aa7a89ffb",
  "0000790166-26-000557",
  "aa8da0a9c6269c3d21b01426aa2ef0ef9ad4585eb1afc4b86565f030363aed88",
  "59901c7ef26aa61b2c721b43786d74631d3ab603ccfa71f8764caf7aa7a89ffb",
  "02c0ce7f74f22e3861142478c45434f9a653a66d",
  "fb0145def38a6048fafc75f5dfd1e7a5c8083f14"
 ],
 [
  "S000061813-2026-09-30.json",
  "fd65967fe2dc81af712afc1b751df59a34b1f56b9da79fdc0010ee0f6094fad6",
  "0000790166-26-000769",
  "6722e90f028d90496bbb5718cfa118ad0130da7c5dd707e56337820904cb931a",
  "a81c15b23eef9f791d920e1cffb7224c942fc2443ba74b0e7ec1a608716c57d4",
  "081a85418723df29cbbb1fdfa5082b5ded37cfcb",
  "03a382775d7779a58f09be62025c0aeda2be4a54"
 ]
];

const check = (ok,label) => { if (!ok) throw Error(label); };
const line = x => JSON.stringify(x)+"\n";
function literal(k,v,context) {
  if (typeof v !== "number" || !["balance","reported_value_usd"].includes(k)) return v;
  check(context?.source, "lossless JSON required");
  return context.source;
}
export function decimal(s) {
  if (s == null || s === "" || s === "N/A") return null;
  const m = /^(-?)(\d+)(?:\.(\d+))?(?:[Ee]([+-]?\d{1,3}))?$/.exec(s);
  check(m,"decimal");
  const scale = 18 + Number(m[4] || 0) - (m[3] || "").length;
  let n = BigInt(m[2]+(m[3] || ""));
  const power = 10n ** BigInt(Math.abs(scale));
  if (scale < 0) check(n % power === 0n, "precision");
  n = scale < 0 ? n/power : n*power;
  check(n < 10n**38n,"overflow");
  const digits = String(n).padStart(19,"0");
  return (n ? m[1] : "") + digits.slice(0,-18)+"."+digits.slice(-18);
}
export function identity(value) {
  const c = (value || "").trim().toUpperCase();
  if (!/^[0-9A-Z*@#]{8}[0-9]$/.test(c) || c==="000000000") return null;
  let sum = Number(c[8]);
  for (let i=0;i<8;i++) {
    const v = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#".indexOf(c[i])*(1+i%2);
    sum += Math.floor(v/10)+v%10;
  }
  return sum%10 ? null : "cusip:"+c;
}
function readReport(pin,io) {
  const [file,dated,a,packed,decoded] = pin;
  const bytes=io.read("CapitalSignal/data/history/normalized/funds/"+a+".json.gz");
  check(io.sha(bytes)===packed,"compressed source");
  const raw=io.unpack(bytes);
  check(io.sha(raw)===decoded,"normalized source");
  const d=JSON.parse(raw,literal), series=file.slice(0,10), end=file.slice(11,21);
  check(d.series_id===series && d.fund_id===series && d.identity_basis==="sec_series_id"
    && d.report_date===end && d.fund_name.trim() && d.form==="NPORT-P" && d.accession===a
    && (!d.identity_registrant_cik || d.identity_registrant_cik===d.registrant_cik)
    && /^\d{10}$/.test(d.registrant_cik) && d.filing_date>end && !d.accepted_at,"identity or clocks");
  const prefix="https://www.sec.gov/Archives/edgar/data/"+Number(d.registrant_cik)+"/";
  check(d.source===prefix+a+".txt" && (d.reported_position_count ?? d.holdings.length)===d.holdings.length,"source");
  if (dated) {
    const witness=io.read("CapitalSignal/data/funds/"+file);
    check(io.sha(witness)===dated,"dated source");
    const x=JSON.parse(io.text(witness),literal);
    for(const k of ["report_date","filing_date","accession","series_id","registrant_cik","fund_name"])
      check(x[k]===d[k],"dated identity");
    check([d.source,prefix+a.replaceAll("-","")+"/primary_doc.xml"].includes(x.source)
      && line(x.holdings)===line(d.holdings),"dated holdings");
  }
  const rows=[],reject=[],reporter="series:"+series;
  for(const [i,h] of d.holdings.entries()) {
    const id=identity(h.cusip);
    let reason=!id?"unresolved_security_identifier":
      h.asset_category!=="EC" || h.balance_units!=="NS"?"ineligible_instrument":null;
    if(!reason) {
      const q=decimal(h.balance), v=decimal(h.reported_value_usd);
      if(!q || !v || q.startsWith("-") || q==="0.000000000000000000" || v.startsWith("-"))
        reason="ineligible_quantity_or_value";
      else rows.push([id,h.issuer,reporter,d.fund_name,q,v,a,i+1,d.filing_date,d.source,end]);
    }
    if(reason) reject.push([i+1,reason]);
  }
  const bySecurity={};
  for(const r of rows) (bySecurity[r[0]]??=[]).push(r[7]);
  return {reporter,registrant:d.registrant_cik,accession:a,portfolio_date:end,official_filed_on:d.filing_date,
    accepted_at:null,first_public_filed_on:null,latest_public_update_on:null,position_effective_date:null,trade_date:null,
    revision:"original",coverage:d.position_coverage||"unknown",dated_copy:!!dated,source_rows:d.holdings.length,
    anchor_only:end==="2026-09-30",holds:["raw_acceptance","revision_census","native_membership"],
    rows,reject,bySecurity,position_sha256:io.sha(rows.map(line).join(""))};
}
export function prepare(io) {
  const reports=pins.map(p=>readReport(p,io)), continuity=[];
  check(new Set(reports.map(r=>r.accession)).size===20,"accessions");
  for(let i=0;i<reports.length;i+=4) {
    const group=reports.slice(i,i+4);
    check(group.every(r=>r.reporter===group[0].reporter && r.registrant===group[0].registrant),"series continuity");
    check(group.map(r=>r.portfolio_date).join()==="2025-12-31,2026-03-31,2026-06-30,2026-09-30","periods");
    // Cross-quarter overlap is not a same-period amendment or a change in beneficial ownership.
    for(const id of [...new Set(group.flatMap(r=>Object.keys(r.bySecurity)))].sort())
      continuity.push([group[0].reporter,id,group.map(r=>r.bySecurity[id]??[])]);
  }
  return {main,pins,domain:"fund",version:"113.1",reports,continuity,admitted:0,exportable:false};
}

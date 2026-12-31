// With Node 20+ use: node tests/firm_role_class_scope100.test.mjs REVIEW DIR
// REVIEW = scripts/ownership_market_role_review.json at 4368119c6beb0330823a253689c1d06c0bd73983.
// DIR = CapitalSignal/data/history/normalized/13f at 1838cabe102c994b4947ed2bbe03b4d5cb256ea3.
import {readFileSync} from "node:fs";
import {prepare,compare,validate} from "../scripts/firm_role_class_scope100.mjs";

const [review,dir]=process.argv.slice(2);
const read=a=>readFileSync(dir+"/"+a+".json.gz");
const roles=readFileSync(review);
let count=0;
function test(ok) {if(!ok) throw new Error("failed "+(count+1));count++;}
function rejects(fn,why) {
  try {fn();} catch(e) {test(e.message===why);return;}
  throw new Error("unexpected success");
}
const p=prepare(roles,read);
test(validate(p).length===64 && p.approved===false);
test(p.negative.length===7496 && p.rejects.length===103 && p.classes.length===7496);
const keys=new Set([...p.negative,...p.rejects].map(([a,n])=>a+"/"+n));
test(keys.size===7599 && Object.entries(p.filings).every(([a,m])=>
  Array.from({length:m.sourceRows},(_,i)=>keys.has(a+"/"+(i+1))).every(Boolean)));
for(const [axis,column] of [[p.security,2],[p.reporter,3]]) {
  const seen=new Set();
  for(const [key,ids] of Object.entries(axis)) for(const j of ids) {
    if(seen.has(j)||p.negative[j][column]!==key) throw new Error("reciprocal");
    seen.add(j);
  }
  test(seen.size===p.negative.length);
}
test(p.negative.every(([a,n,k,m],i)=>p.filings[a].reporter===m &&
  (i===0||p.negative[i-1][0]<a||(p.negative[i-1][0]===a&&p.negative[i-1][1]<n))));
test(p.collisions.some(([j,n,k,,,issuer,title])=>n===7414 && issuer && !title &&
  k==="cusip:38747R710" && p.negative[j][0]==="0002012031-26-000005" && p.negative[j][1]===551));
test(new Set(p.collisions.filter(r=>!r[6]).map(r=>r[2])).size===696);
rejects(()=>prepare("{}",read),"source digest");
rejects(()=>prepare(roles,()=>read(p.comparator.accession)),"source digest");
rejects(()=>compare(p,"[]"),"source digest");
p.negative[0][1]++;
rejects(()=>validate(p),"packet drift");
console.log(count+" checks passed");

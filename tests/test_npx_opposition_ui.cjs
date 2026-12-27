/* Headless DOM-contract test: run with node tests/test_npx_opposition_ui.cjs.
 * No browser or remote network required. Not a visual layout test. */
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const root=path.resolve(__dirname,"../CapitalSignal/corpgov");
const data=JSON.parse(fs.readFileSync(path.join(root,"opposition-pilot.json"),"utf8"));
const script=fs.readFileSync(path.join(root,"opposition.js"),"utf8");
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.textContent="";this.value="";this.handlers={};}
  append(...children){this.children.push(...children);}
  replaceChildren(){this.children=[];this.textContent="";}
  addEventListener(event,fn){this.handlers[event]=fn;}
  setValue(value){this.value=value;this.handlers.change();}
  descendants(tag){return this.children.flatMap(c=>[...(c.tag===tag?[c]:[]),...c.descendants(tag)]);}
  text(){return this.textContent+" "+this.children.map(c=>c.text()).join(" ");}
}
async function page(mode,fail=false){
  const ids=Object.fromEntries(["security","investor","status","summary","proposals","sources",...(mode==="governance"?["topic","investor-summary"]:[])].map(x=>[x,new Element(x)]));
  const document={body:{dataset:{mode,source:"opposition-pilot.json"}},getElementById:id=>ids[id]||null,createElement:tag=>new Element(tag)};
  await vm.runInNewContext(script,{document,Node:Element,URL,fetch:async()=>({ok:!fail,json:async()=>data})});
  return ids;
}
function rows(e){return e.descendants("tbody").flatMap(b=>b.descendants("tr"));}
(async()=>{
  const g=await page("governance");
  assert.equal(rows(g.summary).length,6);
  assert.equal(rows(g["investor-summary"]).length,2);
  g.security.setValue("cusip:88160R101");
  assert.equal(rows(g.summary).length,2);
  assert.match(g.summary.text(),/100\.0%/);
  g.investor.setValue("cik:0001422848");
  g.topic.setValue("SECTION 14A SAY-ON-PAY VOTES");
  assert.equal(rows(g.summary).length,1);
  assert.equal(rows(g.proposals).length,1);
  assert.equal(g.proposals.descendants("a")[0].href,"https://www.sec.gov/Archives/edgar/data/1422848/000110465926102965/0001104659-26-102965.txt");
  const a=await page("activism");
  assert.equal(rows(a.summary).length,6);
  assert.equal((a.summary.text().match(/Not scored/g)||[]).length,6);
  assert.equal((a.summary.text().match(/Historical dissent observed/g)||[]).length,2);
  assert.equal((a.summary.text().match(/No dissent in covered votes/g)||[]).length,4);
  const failed=await page("activism",true);
  assert.equal(rows(failed.summary).length,0);
  assert.match(failed.status.text(),/Verified voting data unavailable/);
  console.log("PASS: governance and activism DOM contract, filters, link, dissent status, missing export.");
})().catch(e=>{console.error(e);process.exitCode=1;});

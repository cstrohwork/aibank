import {readFileSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
export function renderPrivateDashboard(html){
 const raw="https://raw.githubusercontent.com/cstrohwork/aibank_public/main/CapitalSignal/",pub="https://ainvestmentbank.ai";
 return html.replace(/href="(\/(?:CapitalSignal\/[^"]*)?|\.\.\/[^"]+)"/g,(_,path)=>'href="'+(path.startsWith("../")?pub+"/CapitalSignal/"+path.slice(3):pub+path)+'"')
 .replace(/(["'])\.\.\/(data\/|sustainability\/status\.json)/g,(_p,q,path)=>q+raw+path)
 .replace(/(["'])\/CapitalSignal\/spotlight\/investors\/manifest\.json/g,(_p,q)=>q+raw+"spotlight/investors/manifest.json")
 .replace('const base="/CapitalSignal/";','const base="'+raw+'";')
 .replace('Project, data pipeline, and GitHub worker status','Project, data pipeline, and GitHub worker status · shared public mirror checkpoints')
 .replace("https://capitalsignal-ownership-pilot.cstrohwork.workers.dev/ownership/v1/coverage?include_counts=1","/dashboard-evidence/ownership/coverage")
 .replace("https://capitalsignal-ownership-pilot.cstrohwork.workers.dev/ownership/v2/manifest","/dashboard-evidence/ownership/market-manifest");
}
if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
 const html=readFileSync(new URL("../CapitalSignal/workerdashboard/index.html",import.meta.url),"utf8");
 writeFileSync(new URL("./dashboard-template.mjs",import.meta.url),"export default "+JSON.stringify(renderPrivateDashboard(html))+";\n");
}

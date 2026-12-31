"""Public existing release assets only, no SEC or release writes."""
import concurrent.futures,hashlib,json,pathlib,subprocess,time,sys
p=pathlib.Path(sys.argv[1]);assets=json.loads((p/'assets.json').read_text())
if len(assets)!=23 or sum(a['size'] for a in assets)>1_500_000_000 or max(a['size'] for a in assets)>150_000_000:raise ValueError('bounded asset limit')
def one(a):
 n=a['name'];name=p/'retained'/n;start=time.monotonic()
 prior=next((x/n for x in map(pathlib.Path,sys.argv[2:]) if (x/n).exists()),None)
 if prior and not name.exists():name.symlink_to(prior)
 if not name.exists():
  tmp=name.with_suffix('.partial')
  r=subprocess.run(['curl','--fail','--silent','--show-error','--location','--max-time','70','--max-filesize',str(a['size']),'-o',str(tmp),a['browser_download_url']],capture_output=True)
  if r.returncode:
   tmp.unlink(missing_ok=True);return {'name':n,'state':'held','curl_code':r.returncode}
  tmp.rename(name)
 with name.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 size=name.stat().st_size;ok=size==a['size'] and a['digest']=='sha256:'+sha
 return {'name':n,'size':size,'sha256':sha,'state':'verified' if ok else 'held','reused':prior is not None,'asset_id':a['id'],'seconds':round(time.monotonic()-start,3)}
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
 result=[]
 for receipt in ex.map(one,assets):
  result.append(receipt);print(json.dumps(receipt),flush=True)
  (p/'evidence'/'downloads.json').write_text(json.dumps(result,indent=2)+'\n')

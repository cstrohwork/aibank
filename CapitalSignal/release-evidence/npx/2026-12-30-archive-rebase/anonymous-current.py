"""Five bounded real anonymous GETs on existing protected host after Watch deploy.
No token, cookie, provider account call, new login, redirects, mutations or secret output.
Version override selects only the version reported in Watch's deployed incumbent log;
a denial cannot prove that this override reached the Worker.
"""
import json,time,urllib.request,urllib.error,urllib.parse,ssl
HOST="https://dashboard.ainvestmentbank.ai"
ACCESS="aibank-ai.cloudflareaccess.com"
INCUMBENT="742cb1b5-1f2e-4aea-a6d4-05bae0ee10db"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
o=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
paths=[("root","/",False),("governance","/CapitalSignal/corpgov/",False),("asset","/api/npx/v1/asset/serving-index.json",False),("governance","/CapitalSignal/corpgov/",True),("asset","/api/npx/v1/asset/serving-index.json",True)]
receipts=[]
for kind,path,override in paths:
    r={"surface":kind,"existing_incumbent_selector":override,"auth_sent":False}
    try:
        h={"Accept-Encoding":"identity","User-Agent":"CapitalSignal-existing-protected-surface-readback"}
        if override:h["Cloudflare-Workers-Version-Overrides"]='aibank-dashboard="'+INCUMBENT+'"'
        if kind=="asset":h["Range"]="bytes=0-0"
        t=time.monotonic()
        try:response=o.open(urllib.request.Request(HOST+path,headers=h,method="GET"),timeout=8)
        except urllib.error.HTTPError as e:response=e
        with response:
            r["http_status"]=response.status
            loc=urllib.parse.urlsplit(response.headers.get("location",""))
            access_redirect=response.status==302 and loc.scheme=="https" and loc.hostname==ACCESS
            r["existing_access_redirect"]=access_redirect
            r["range_header_absent"]="content-range" not in response.headers
            r["candidate_marker_absent"]="x-npx-worker-version" not in response.headers
            # Never log any body, location, identity, diagnostic or cookie.
            body=b"" if 300<=response.status<400 else response.read(200001)
            r["denied_without_candidate_bytes"]=(response.status in (401,403) or access_redirect) and len(body)<=200000 and not any(x in body for x in (b'RELEASE_PIN=Object.freeze',b'0001903883-26-000002',b'npx-range-activism')) and r["range_header_absent"] and r["candidate_marker_absent"]
            r["wall_ms"]=round((time.monotonic()-t)*1000,1)
    except Exception:
        r["transport_failed"]=True;r["denied_without_candidate_bytes"]=False
    receipts.append(r)
ok=all(x["denied_without_candidate_bytes"] for x in receipts)
print("NPX_CURRENT_ANON_RECEIPT "+json.dumps({"reported_incumbent_version":INCUMBENT,"requests":receipts,"all_anonymous_denied":ok,"selector_application_proven":False,"signed_access_verified":False,"candidate_stage_verified":False,"rollback_verified":False,"production_write":False},separators=(",",":")))
raise SystemExit(0 if ok else 2)

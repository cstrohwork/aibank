#!/usr/bin/env python3
"""Isolated source adapter; not a provider mutation or deploy command.

Insert version metadata only on the already authenticated, successful N-PX preview
response. Fail closed on missing metadata for candidate success. Run on approved
isolated bundle, not on shared main. Preserve all other routes and auth logic.
"""
import re,sys
from pathlib import Path
OLD='    if (res !== null) return res;'
NEW='''    if (res !== null) {
      if (res.status !== 200 && res.status !== 206) return res;
      const stageId = env.CF_VERSION_METADATA?.id;
      if (typeof stageId !== "string" || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(stageId))
        return new Response("Candidate version unavailable", {status:503, headers:{"Cache-Control":"private, no-store","Content-Type":"text/plain; charset=utf-8","X-Content-Type-Options":"nosniff"}});
      const stageHeaders = new Headers(res.headers);
      stageHeaders.set("X-NPX-Worker-Version", stageId);
      return new Response(res.body, {status:res.status,statusText:res.statusText,headers:stageHeaders});
    }'''
def instrument(source):
    if source.count(OLD)!=1: raise ValueError('exact candidate branch anchor required')
    if 'NPX_ADMIN_PREVIEW_ENABLED === "true" && isNpxPreviewPath(request)' not in source: raise ValueError('opt-in candidate branch missing')
    if 'authenticate(r.headers.get("Cf-Access-Jwt-Assertion"), env, fetcher)' not in source: raise ValueError('existing authentication anchor missing')
    changed=source.replace(OLD,NEW,1)
    if changed.replace(NEW,OLD,1)!=source: raise ValueError('nonlocal change')
    return changed
if __name__=='__main__':
    a,b=map(Path,sys.argv[1:])
    if a.resolve()==b.resolve() or b.exists(): raise ValueError('disposable output only')
    b.write_text(instrument(a.read_text()))

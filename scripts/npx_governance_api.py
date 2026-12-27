#!/usr/bin/env python3
"""Local, read-only N-PX preview API. Never bind this unprotected preview publicly.

Use independently verified read-model manifests. Production needs the project's
authenticated serving/release review, not this loopback process.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from npx_governance_read_model import validate_models,query

ROUTES={"/":"research.html","/CapitalSignal/corpgov/research.html":"research.html",
        "/CapitalSignal/corpgov/research.js":"research.js","/CapitalSignal/corpgov/research.css":"research.css",
        "/CapitalSignal/corpgov/opposition.css":"opposition.css"}
MIME={".html":"text/html; charset=utf-8",".js":"application/javascript; charset=utf-8",".css":"text/css; charset=utf-8"}

def create_server(models,root,port=0):
    root=Path(root)
    class Handler(BaseHTTPRequestHandler):
        def respond(self,status,body,mime):
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")
            self.end_headers()
            self.wfile.write(body)
        def json_response(self,status,obj):
            self.respond(status,json.dumps(obj,allow_nan=False,ensure_ascii=False).encode(),"application/json; charset=utf-8")
        def do_GET(self):
            u=urlsplit(self.path)
            if u.path in ROUTES:
                file=root/ROUTES[u.path]
                if not file.is_file():return self.json_response(404,{"error":"Preview asset not available"})
                return self.respond(200,file.read_bytes(),MIME[file.suffix])
            if u.path=="/api/npx/v1/status":
                return self.json_response(200,{"partitions_available":len(models),"partition_count":64,
                    "source_commit":next(iter(models.values()))[1]["source_commit"],
                    "archive_commit":next(iter(models.values()))[1]["archive_commit"],
                    "scope":"Verified read models only; local preview, not production"})
            if u.path!="/api/npx/v1/query":return self.json_response(404,{"error":"Not found"})
            try:
                params=parse_qs(u.query,keep_blank_values=True,max_num_fields=8)
                allowed={"kind","period","security","investor","topic","limit","offset"}
                if set(params)-allowed or any(len(v)!=1 for v in params.values()):
                    raise ValueError("Unknown or duplicate query parameters")
                a={k:v[0] for k,v in params.items()}
                if not a.get("kind") or not a.get("period"):
                    raise ValueError("Query kind and report period are required")
                result=query(models,a["kind"],a["period"],a.get("security") or None,
                             a.get("investor") or None,a.get("topic") or None,
                             int(a.get("limit","100")),int(a.get("offset","0")))
                return self.json_response(200,result)
            except (ValueError,TypeError):
                return self.json_response(400,{"error":"Invalid query: check canonical security/CIK, scope, report period and pagination."})
            except Exception:
                return self.json_response(503,{"error":"Verified read model unavailable; no rates displayed."})
        def do_POST(self): self.json_response(405,{"error":"Read-only endpoint"})
        def log_message(self,*args): pass
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root",type=Path,required=True,help="verified read-model directory")
    ap.add_argument("--static",type=Path,default=Path(__file__).resolve().parents[1]/"CapitalSignal"/"corpgov")
    ap.add_argument("--port",type=int,default=8767)
    args=ap.parse_args()
    models=validate_models(args.root)
    server=create_server(models,args.static,args.port)
    print(f"Read-only loopback preview: http://127.0.0.1:{server.server_port}/ ({len(models)}/64 CIK partitions)",flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=="__main__":main()

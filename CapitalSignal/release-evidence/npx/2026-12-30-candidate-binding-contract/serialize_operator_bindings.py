"""Use actual old/new payload code, only its serialized binding roster.
The exact prepared source module is an input to serialization, NOT a compiled
deployment artifact; no provider transport is instantiated or called.
Run separately with old/new operator directory on PYTHONPATH.
"""
import json,sys,pathlib,hashlib
import private_witness_upload as u
raw=pathlib.Path(sys.argv[1]).read_bytes()
sha=hashlib.sha256(raw).hexdigest()
synthetic="11111111-1111-4111-8111-111111111111"
candidate=dict(source_commit="a"*40,main_module="worker.mjs",
 modules=[dict(name="worker.mjs",content_type=u.MIME,bytes=len(raw),sha256=sha)])
payload=u.payload(synthetic,candidate,raw)
assert all(x.get("version_id",synthetic)==synthetic for x in payload["bindings"])
print(json.dumps({"candidate_source_sha256":sha,"bindings":payload["bindings"],
  "synthetic_incumbent":synthetic,"network":False,
  "contract_sha256":getattr(u.z,"candidate_binding_contract_sha256",lambda:None)()},indent=2))

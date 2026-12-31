#!/usr/bin/env python3
"""Pure proposed config comparison; no deploy, no auth values emitted.

Use only after the actual private operator and Core QA approve the bounded
witness and Watch explicitly coordinates its existing publication path. This
function does not authorize the transition or validate actual provider vars.
"""
import argparse,copy,json,tomllib
from pathlib import Path
from materialize_watch_witness import CONTRACT,IntegrityError,require

BASE_KEYS={"name","main","compatibility_date","workers_dev","preview_urls","keep_vars","vars"}
AUTH_NAMES={"CF_ACCESS_AUD","ADMIN_EMAIL_SHA256"}
def validate(before,after):
    base=tomllib.loads(before);proposed=tomllib.loads(after)
    require(set(base)==BASE_KEYS and base["name"]=="aibank-dashboard" and base["main"]=="worker.mjs"
            and base["compatibility_date"]=="2026-11-24" and base["workers_dev"] is False
            and base["preview_urls"] is False and base["keep_vars"] is True,"legacy config drift")
    require(isinstance(base["vars"],dict) and set(base["vars"])==AUTH_NAMES and
            all(isinstance(x,str) and x for x in base["vars"].values()),"legacy auth roster drift")
    allowed=copy.deepcopy(base)
    allowed["main"]="npx-generated/worker.mjs"
    allowed["vars"]["NPX_ADMIN_PREVIEW_ENABLED"]="true"
    allowed["version_metadata"]={"binding":"CF_VERSION_METADATA"}
    require(proposed==allowed,"proposed config is not exact reviewed delta")
    return {"schema":"npx-watch-config-delta-v1","candidate_binding_contract_sha256":CONTRACT,
            "existing_auth_names_unchanged":sorted(AUTH_NAMES),"existing_auth_values_equal":True,
            "candidate_only_bindings":{"NPX_ADMIN_PREVIEW_ENABLED":{"type":"plain_text","text":"true"},
                                      "CF_VERSION_METADATA":{"type":"version_metadata"}},
            "existing_runtime_and_preview_config_equal":True,"new_main":"npx-generated/worker.mjs",
            "provider_actual_config_inferred":False,"authorization_verified":False,
            "actual_hosted_acceptance":False,"deployment_attempted":False}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--proposed",type=Path,required=True);a=p.parse_args()
    for x in (a.baseline,a.proposed):require(x.is_file() and not x.is_symlink() and x.stat().st_size<16000,"config missing or oversized")
    print(json.dumps(validate(a.baseline.read_text(),a.proposed.read_text()),indent=2,sort_keys=True))
if __name__=="__main__":main()

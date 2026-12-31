#!/usr/bin/env bash
# Existing Watch publisher review-only build step. No network, config, upload,
# deployment, commit or activation. Only after Watch adopts exact source files
# in its own reviewed checkout; before adoption this fails without output.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
d=private-dashboard
builder="$d/npx-builder"
fixed="$d/npx-fixed"
head=$(git rev-parse HEAD)
template=$(git rev-parse "HEAD:$d/dashboard-template.mjs")
# Current commit's tracked bytes, not ambient altered checkout inputs.
git diff --quiet HEAD -- "$d/worker.mjs" "$d/worker.test.mjs" "$d/dashboard-template.mjs" "$builder" "$fixed"
python3 - "$builder" "$fixed" <<'PY'
import hashlib,json,pathlib,subprocess,sys
b,f=map(pathlib.Path,sys.argv[1:])
m=b/"fixed-manifest.json"
for n in ("materialize_watch_witness.py","validate_watch_config.py","fixed-manifest.json","prepare-existing-watch-build.sh"):
    p=b/n
    subprocess.run(["git","ls-files","--error-unmatch",str(p)],stdout=subprocess.DEVNULL,check=True)
for row in json.loads(m.read_bytes())["source_files"]:
    p=f/row["name"]
    actual=subprocess.check_output(["git","rev-parse","HEAD:"+str(p)],text=True).strip()
    if actual!=row["git_blob"]:raise SystemExit("fixed input not the exact tracked Git blob: "+str(p))
PY
python3 "$builder/materialize_watch_witness.py" assemble \
  --dashboard "$d" --fixed "$fixed" --manifest "$builder/fixed-manifest.json" \
  --out "$d/npx-generated" --main-sha "$head" --template-blob "$template"

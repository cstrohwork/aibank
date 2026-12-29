#!/usr/bin/env python3
"""Fail-closed replay checks for retained data and exact static source pair."""
import argparse,importlib.util,json,pathlib,tempfile
p=argparse.ArgumentParser()
for n in ('assets','original','static','output'):p.add_argument('--'+n,type=pathlib.Path,required=True)
a=p.parse_args()
s=importlib.util.spec_from_file_location('binding',pathlib.Path(__file__).resolve().parent.parent/'scripts/npx_replay_initial_static_binding.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
roots={n:getattr(a,n).resolve() for n in ('assets','original','static')}
cases=[('assets','serving-index.json','tampered index'),('assets','npx-search.bin','tampered data'),('original','research.js','tampered original'),
       ('static','research.js','half reverted research'),('static','range-client.mjs','half reverted range client'),('static','research.css','unexpected unreviewed static changes'),
       ('static','range-relay.mjs','unreviewed relay'),('static','hosted-preview-router.mjs','unreviewed router')]
out=[]
for category,name,label in cases:
    with tempfile.TemporaryDirectory() as td:
        p=pathlib.Path(td)
        for f in roots[category].iterdir():
            if f.name!=name:(p/f.name).symlink_to(f)
        payload=(roots[category]/name).read_bytes()
        if label.startswith('half reverted'):payload=(roots['original']/name).read_bytes()
        else:payload+=b'\n'
        (p/name).write_bytes(payload)
        args=roots|{category:p}
        try:m.reproduce(**args)
        except AssertionError:out.append(label)
        else:raise RuntimeError('Unsafe acceptance: '+label)
raw,wrapper,receipt=m.reproduce(**roots)
assert len(raw)==1320456 and receipt['embedded_assets_replaced']==0 and len(out)==len(cases)
a.output.write_text(json.dumps({'passed_rejections':out,'valid_replay':True,'hosted_acceptance':False},indent=2)+'\n')

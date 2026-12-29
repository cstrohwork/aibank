"""Read-only independent replay of the pinned Shelton slice's range asset roster.
No candidate, network, source acquisition, runner or release is created.
"""
import argparse,hashlib,json,sqlite3,sys
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import npx_range_pack as pack
import npx_range_index as idx
import npx_search_pack as search
import npx_governance_read_model as model
import npx_voting as v

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main(index, slice_db, reader, out):
    assert __debug__
    pin=json.loads(index.read_bytes())
    assert sha(index)=="174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827"
    assert sha(slice_db)=="72ed951502fa6a37c5644d20a346fd00842ea6aed8b1c0ccee7c08af87346980"
    assert sha(reader)==pin["reader_pins"]["11"]=="d641989b8581a8b2f8400688ee4518236a9138f960a501c60179593eba6fa204"
    out.mkdir(exist_ok=False)
    with closing(sqlite3.connect(slice_db.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as raw:
        m=v.manifest(raw,pin["source_commit"])
    cover={"archive_inventory":m["archive_inventory"],"archived":1,"unarchived":0,"filings":m["filings"],"proposals":m["proposals"],"annual_votes":m["annual_votes"],"unattempted_archived":0,"held_error_accessions":0,"vote_metric_coverage":m["vote_metric_coverage"]}
    metadata={"schema_version":2,"source_commit":pin["source_commit"],"archive_commit":pin["archive_commit"],
              "read_database_sha256":sha(reader),"coverage":cover}
    models={11:(reader,metadata)}
    assets,groups,rows=[],0,0
    references=[]
    def verify(desc):
        for a in desc:
            p=out/a["name"]; assert p.stat().st_size==a["bytes"] and sha(p)==a["sha256"],a["name"]
            assets.append(a["name"])
    with closing(sqlite3.connect(reader.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.row_factory=sqlite3.Row
        assert db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
        for route in pin["routes"]:
            kind,scope=route["kind"],route["scope"]
            stem=f"npx-range-{kind}-{scope}"
            data=out/(stem+".bin");root=out/(stem+".root.json");directory=out/(stem+".directory.bin")
            built=pack.build(models,kind,scope,data);idx.build(data,data.with_suffix(".json"),directory,root)
            verify(route["assets"])
            assert built["rows"]==route["rows"] and built["group_count"]==route["group_count"]
            table,sort=model.TABLES[kind];field=pack.SCOPES[scope]
            for group in built["groups"]:
                args=[group["period"],group["id"]]
                if kind=="proposals" and scope=="topic":
                    sql="SELECT p.*, c.category AS category FROM proposal p JOIN category c USING(accession,ordinal)"
                elif kind=="proposals":
                    sql="SELECT p.*,(SELECT json_group_array(category) FROM (SELECT category FROM category c WHERE c.accession=p.accession AND c.ordinal=p.ordinal ORDER BY category)) AS topic_memberships FROM proposal p"
                else: sql=f"SELECT * FROM {table}"
                numeric={"ordinal","split_ordinal"}
                keys=list(dict.fromkeys(["report_period",field,*sort]))
                order=", ".join("COALESCE("+c+",-1)" if c in numeric else "COALESCE("+c+",'')" for c in keys)
                expected=[dict(r) for r in db.execute(f"SELECT * FROM ({sql}) WHERE report_period IS ? AND {field}=? ORDER BY {order}",args)]
                actual=[]
                with data.open("rb") as src:
                    for page in group["pages"]:
                        src.seek(page["offset"]);actual.extend(pack.decode_frame(src.read(page["length"]),page,group["period"],group["id"],field))
                assert actual==expected,(kind,scope,group["id"])
                groups+=1;rows+=len(actual)
                if kind=="proposals":
                    for r in expected:r.pop("topic_memberships",None);r.pop("category",None)
                references.append({"args":{"kind":kind,"period":group["period"],scope:group["id"],"limit":1000},"rows":expected})
    with closing(search.open_stage(out/"search.sqlite")) as directory:
        search.stage(reader,directory);search.build(directory,out/"npx-search.bin",out/"npx-search.root.json",pin["source_commit"],pin["archive_commit"],[11])
    verify(pin["search"]["assets"])
    (out/"serving-index.json").write_bytes(index.read_bytes());assets.append("serving-index.json")
    assert len(assets)==len(set(assets))==45
    (out/"sql-query-reference.json").write_text(json.dumps(references,ensure_ascii=False,allow_nan=False))
    print(json.dumps({"scope":"Exact readback of existing staged data roster from immutable local SQLite; no new candidate or production", "assets":len(assets),"asset_bytes":sum((out/n).stat().st_size for n in assets),"groups":groups,"route_row_instances":rows,"routes":len(pin["routes"]),"index_sha256":sha(index),"source_commit":pin["source_commit"],"archive_commit":pin["archive_commit"],"reader_sha256":sha(reader),"canonical_admission":False},indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("index","slice_db","reader","out"):p.add_argument("--"+arg.replace("_","-"),type=Path,required=True)
    main(**vars(p.parse_args()))

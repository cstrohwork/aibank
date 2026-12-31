"""Actual retained public inputs + local negative cases, no network/provider."""
import gzip,json,os,re,shutil,tempfile,unittest
from pathlib import Path
import materialize_watch_witness as m
import validate_watch_config as cfg

ROOT=Path(os.environ.get("NPX_MATERIALIZATION_FIXTURES",Path(__file__).parent))
MANIFEST=ROOT/"fixed-manifest.json"
CURRENT="5854ac3ae57fbbad4e7628bac5f14c75ccbf5231"
TEMPLATE="72ca651dc8eb4ce8abeb5754035d1b117d66a926"

class Materialization(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.dashboard=self.root/"current";self.fixed=self.root/"fixed"
        shutil.copytree(ROOT/"current",self.dashboard);shutil.copytree(ROOT/"retained",self.fixed)
    def tearDown(self):self.tmp.cleanup()
    def run_build(self,blob=TEMPLATE,man=MANIFEST):
        return m.assemble(self.dashboard,self.fixed,man,self.root/"output",CURRENT,blob)
    def test_current_exact_byte_replay(self):
        r=self.run_build()
        self.assertEqual(r["asset_count"],45);self.assertEqual(r["asset_bytes"],952047)
        self.assertEqual(r["offline_reader_rows"]["proposal"],205)
        self.assertEqual(r["generated_files"]["worker.mjs"]["sha256"],"856fb5d89738caa585cb9b6864c841543325ac6534e037209cf03ef2f8a3fdbb")
        self.assertFalse(r["generated_binding_config"]);self.assertFalse(r["provider_action"])
        self.assertFalse(r["canonical_admission"])
        self.assertEqual((self.root/"output/dashboard-template.mjs").read_bytes(),(self.dashboard/"dashboard-template.mjs").read_bytes())
    def test_fixed_part_corruption_fails_before_output(self):
        p=self.fixed/"parts/npx-initial-release-candidate.mjs.gz.part001"
        b=p.read_bytes();p.write_bytes(bytes([b[0]^1])+b[1:])
        with self.assertRaises(m.IntegrityError):self.run_build()
        self.assertFalse((self.root/"output").exists())
    def test_wrong_template_rejected(self):
        with self.assertRaises(m.IntegrityError):self.run_build("0"*40)
        self.assertFalse((self.root/"output").exists())
    def test_template_mutation_rejected(self):
        p=self.dashboard/"dashboard-template.mjs";p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(m.IntegrityError):self.run_build()
    def test_worker_change_requires_review(self):
        p=self.dashboard/"worker.mjs";p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(m.IntegrityError):self.run_build()
    def test_test_source_change_requires_review(self):
        p=self.dashboard/"worker.test.mjs";p.write_bytes(p.read_bytes()+b"\n")
        with self.assertRaises(m.IntegrityError):self.run_build()
    def test_missing_part_rejected(self):
        (self.fixed/"parts/reader.sqlite.gz.part001").unlink()
        with self.assertRaises(m.IntegrityError):self.run_build()
    def test_symlink_source_rejected(self):
        p=self.fixed/"research.js";tmp=self.root/"other";p.rename(tmp);p.symlink_to(tmp)
        with self.assertRaises(m.IntegrityError):self.run_build()
    def test_manifest_tamper_rejected(self):
        p=self.root/"bad.json";p.write_bytes(MANIFEST.read_bytes()+b" ")
        with self.assertRaises(m.IntegrityError):self.run_build(man=p)
    def test_no_output_overwrite(self):
        self.run_build();p=self.root/"output/build-receipt.json";old=p.read_bytes()
        with self.assertRaises(m.IntegrityError):self.run_build()
        self.assertEqual(p.read_bytes(),old)
    def test_exact_payload_copies_from_existing_repo_paths_only(self):
        root=self.root/"isolated";root.mkdir()
        for f in m.manifest(MANIFEST)["source_files"]:
            p=root/f["source_path"];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((self.fixed/f["name"]).read_bytes())
        dest=self.root/"staged";r=m.stage(root,MANIFEST,dest)
        self.assertEqual(r["files"],21);self.assertEqual(r["bytes"],1005454)
        for p in self.fixed.rglob("*"):
            if p.is_file():self.assertEqual(p.read_bytes(),(dest/p.relative_to(self.fixed)).read_bytes())
    def test_staging_missing_repo_source_fails(self):
        root=self.root/"isolated";root.mkdir()
        with self.assertRaises(m.IntegrityError):m.stage(root,MANIFEST,self.root/"staged")
        self.assertFalse((self.root/"staged").exists())

class Config(unittest.TestCase):
    def setUp(self):
        # Source actual workflow's quoted config parsed only in memory; actual
        # values not printed, retained, changed or sent to provider.
        text=(ROOT/"current/deploy-private-dashboard.yml").read_text()
        hit=re.search(r"cat > wrangler.generated.toml <<'EOF'\n(.*?)\n\s*EOF\n",text,re.S)
        self.base=hit.group(1)
        self.good=self.base.replace('main = "worker.mjs"','main = "npx-generated/worker.mjs"')+'\nNPX_ADMIN_PREVIEW_ENABLED = "true"\n[version_metadata]\nbinding = "CF_VERSION_METADATA"\n'
    def test_exact_config_delta(self):
        r=cfg.validate(self.base,self.good)
        self.assertTrue(r["existing_auth_values_equal"]);self.assertFalse(r["deployment_attempted"])
    def test_flag_and_metadata_required(self):
        for bad in (self.good.replace('NPX_ADMIN_PREVIEW_ENABLED = "true"',''),self.good.replace('"true"','true'),self.good.replace('"true"','"TRUE"'),self.good.split("[version_metadata]")[0]):
            with self.assertRaises(m.IntegrityError):cfg.validate(self.base,bad)
    def test_auth_and_preview_drift_rejected(self):
        for bad in (re.sub(r'ADMIN_EMAIL_SHA256 = "[^"]+"','ADMIN_EMAIL_SHA256 = "changed"',self.good),self.good.replace("workers_dev = false","workers_dev = true"),self.good.replace("preview_urls = false","preview_urls = true"),self.good.replace("keep_vars = true","keep_vars = false")):
            with self.assertRaises(m.IntegrityError):cfg.validate(self.base,bad)
    def test_wrong_entrypoint_and_unreviewed_binding_rejected(self):
        for bad in (self.good.replace("npx-generated/worker.mjs","worker.mjs"),self.good.replace("[version_metadata]","new_var = \"unreviewed\"\n[version_metadata]")):
            with self.assertRaises(m.IntegrityError):cfg.validate(self.base,bad)
    def test_current_config_cannot_be_activated_by_validator(self):
        with self.assertRaises(m.IntegrityError):cfg.validate(self.base,self.base)
if __name__=="__main__":unittest.main()

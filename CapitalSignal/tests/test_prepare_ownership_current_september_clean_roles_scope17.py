import unittest,json,gzip,tarfile
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_clean_roles_scope17 as m

class Scope17Test(unittest.TestCase):
    def test_bound_scope(self):
        self.assertEqual(sum(x[1] for x in m.SCOPE.values()),6211)
        self.assertEqual(len({x[0] for x in m.SCOPE.values()}),3)
        self.assertFalse(set(m.SCOPE)&set(m.s.SCOPE))
    def test_role_requires_witnessed_absence(self):
        a=next(iter(m.SCOPE));row=dict(accession=a,ordinal=1,normalized_sha256="a"*64,other_managers=[])
        self.assertEqual(m.verified_role(row),"clear_role_only")
        for v in ([None],["0"],["1"],None):
            with self.subTest(v=v):
                self.assertTrue(m.verified_role(dict(row,other_managers=v)).startswith("hold_"))
    def test_selected_drift_fails(self):
        n={"source":"x","holdings":[1]}
        with self.assertRaisesRegex(ValueError,"selected_normalized_drift"):
            m.s.verify_snapshot(n,dict(n,holdings=[2],source_filings=["x"],amendment_review_required=False))
    def test_current_scope_has_no_clocks(self):
        row={"accession":next(iter(m.SCOPE)),"ordinal":1,"normalized_sha256":"a"*64,"other_managers":[]}
        self.assertEqual(m.verified_role(row),"clear_role_only")
        self.assertNotIn("first_public_disclosure",row)
    def test_pinned_helpers(self):
        for name,sha in m.HELPERS.items():
            self.assertEqual(m.b.git((Path(m.__file__).parent/name).read_bytes()),sha)
    def test_portable_gzip_header_and_exact_replay(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/"a.gz";b=Path(td)/"b.gz"
            m.write_jsonl(a,[{"x":1}]);m.write_jsonl(b,[{"x":1}])
            self.assertEqual(a.read_bytes(),b.read_bytes())
            self.assertEqual(a.read_bytes()[9],255)
            self.assertEqual(gzip.decompress(a.read_bytes()),b'{"x":1}\n')

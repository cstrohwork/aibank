import gzip
import tempfile
import unittest
from pathlib import Path

from scripts.prepare_ownership_firm_trirange_scope62 import build, groups, page, sha, split


class FirmTransport(unittest.TestCase):
    def test_cuts(self):
        self.assertEqual(split([1,2,3,2,1],3), [0,2,3,5])
        for heavy in range(8):
            w = [1]*8
            w[heavy] = 100
            cuts = split(w,3)
            self.assertEqual(sorted(set(cuts)), cuts)
            self.assertEqual((0,8,4), (cuts[0],cuts[-1],len(cuts)))

    def test_reject_weights(self):
        for w in ([1,2], [1,0,1], [1,True,2]):
            with self.assertRaises(ValueError):
                split(w,3)

    def test_routes(self):
        self.assertEqual(list(page([5,0,8],4,4)), [(0,4,1),(2,0,3)])
        self.assertEqual(list(page([1,1,2],0,7)), [(0,0,1),(1,0,1),(2,0,2)])
        self.assertEqual(list(page([0,0,3],3,1)), [])

    def test_bad_routes(self):
        for args in (([1,2,3,4],0,1), ([0,0,-1],0,1), ([0,1,2],-1,1), ([1]*3,0,False)):
            with self.assertRaises(ValueError):
                list(page(*args))

    def test_wrong_source(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'receipt.json').write_text('{"domain":"fund"}')
            with self.assertRaisesRegex(ValueError,'pin'):
                build(root,root/'out')
            self.assertFalse((root/'out').exists())

    def test_seals(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            raw = b'a\nb\n'
            packed = gzip.compress(raw)
            (root/'part').write_bytes(packed)
            part = dict(file='part', sha256_gz=sha(packed), sha256_plain=sha(raw),
                        reporters=1, rows=2)
            row = ['r',0,0,2,sha(raw)]
            self.assertEqual(list(groups(root,[part],[row]))[0][-1], raw)
            for idx,bad in ((1,2),(2,1),(3,1),(4,'bad')):
                other = row.copy()
                other[idx] = bad
                with self.assertRaises(ValueError):
                    list(groups(root,[part],[other]))
            for field in ('sha256_plain','sha256_gz'):
                with self.assertRaisesRegex(ValueError,'pin|payload'):
                    list(groups(root,[dict(part,**{field:'bad'})],[row]))

    def test_extra_source(self):
        with self.assertRaisesRegex(ValueError,'tail'):
            list(groups(None,[],[1]))

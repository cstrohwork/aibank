import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_range_pack as pack
import npx_range_index as index
import npx_governance_read_model as read
import test_npx_governance_read_model as fixtures

class RangeIndexTest(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.ReadModelTest();self.case.setUp();self.addCleanup(self.case.doCleanups)
        r=self.case.root
        self.data=r/"pack.bin";self.idx=r/"directory.bin";self.root=r/"root.json"
        pack.build(self.case.models,"proposals","security",self.data)
        index.build(self.data,self.data.with_suffix(".json"),self.idx,self.root)
        self.r=index.root_open(self.root.read_bytes(),pack.sha(self.root))
        self.fetch=index.local_range(self.data,self.idx)
    def test_pagination_exact_and_bounded_transport(self):
        calls=[]
        def fetch(asset,off,length):
            calls.append((asset,off,length));return self.fetch(asset,off,length)
        for offset in (0,1,2,3):
            x=index.query(self.r,"2026-06-30","cusip:67066G104",fetch,limit=1,offset=offset)
            y=read.query(self.case.models,"proposals","2026-06-30",security="cusip:67066G104",limit=1,offset=offset)
            for key in ("rows","total_observed_rows","partitions_available","partitions_required","next_offset","processing_coverage_complete"):
                self.assertEqual(x[key],y[key],key)
        self.assertTrue(calls and all(x[2]>0 for x in calls))
    def test_corruption_root_bucket_page_and_scope_fail_closed(self):
        with self.assertRaises(ValueError):index.root_open(self.root.read_bytes()+b"x",pack.sha(self.root))
        for target in ("index","data"):
            def fetch(asset,off,length):
                b=self.fetch(asset,off,length)
                return bytes([b[0]^1])+b[1:] if asset==target else b
            with self.assertRaises(ValueError):index.query(self.r,"2026-06-30","cusip:67066G104",fetch)
        with self.assertRaises(ValueError):index.query(self.r,"2026-06-30","cusip:67066G105",self.fetch)
        with self.assertRaises(ValueError):index.query(self.r,"2026-06-30","cusip:67066G104",self.fetch,limit=1001)
    def test_absent_key_is_explicit_partial_coverage(self):
        d=index.query(self.r,"2025-06-30","cusip:67066G104",self.fetch)
        self.assertEqual(d["rows"],[]);self.assertFalse(d["processing_coverage_complete"])
        self.assertEqual(d["partitions_required"],64)
    def test_hot_key_directory_chunk_pagination(self):
        # Synthetic directory-only census: >500 pages, one pinned byte per
        # descriptor. This tests addressing and pin checks, not ballot data.
        import json
        data=self.case.root/"hot.bin";manifest=data.with_suffix(".json")
        directory=data.with_suffix(".idx");root=data.with_suffix(".root.json")
        n=502;data.write_bytes(b"x"*n)
        m=json.loads(self.data.with_suffix(".json").read_text())
        m.update({"rows":n*pack.PAGE_SIZE,"group_count":1,"pack_bytes":n,"pack_sha256":pack.sha(data),
                  "groups":[{"period":"2026-06-30","id":"cusip:67066G104","count":n*pack.PAGE_SIZE,
                    "pages":[{"offset":j,"length":1,"sha256":pack.digest(b"x"),"raw_sha256":pack.digest(b"x"),"rows":pack.PAGE_SIZE} for j in range(n)]}]})
        manifest.write_bytes(pack.encode(m))
        index.build(data,manifest,directory,root)
        opened=index.root_open(root.read_bytes(),pack.sha(root))
        calls=[];read=index.local_range(data,directory)
        def fetch(asset,off,length):
            calls.append((asset,off,length));return read(asset,off,length)
        group=index.read_bucket(opened,"2026-06-30","cusip:67066G104",fetch)
        self.assertEqual(group["page_count"],502)
        pages=index.group_pages(opened,group,499,502,fetch)
        self.assertEqual([p["offset"] for p in pages],[499,500,501])
        self.assertEqual(len(calls),3) # bucket and two independently pinned windows
        with self.assertRaises(ValueError):
            index.group_pages(opened,group,500,502,lambda a,o,l:b"q"*l)
    def test_topic_proposal_and_investor_ledger(self):
        # Topic membership does not duplicate or modify the returned ballot row.
        topic=read.query(self.case.models,"topic","2026-06-30",security="cusip:67066G104")["rows"][0]["category"]
        investor=read.query(self.case.models,"proposals","2026-06-30",security="cusip:67066G104")["rows"][0]["reporting_investor_id"]
        for kind,scope,key in (("proposals","topic",topic),("filings","investor",investor)):
            data=self.case.root/f"{kind}-{scope}.bin"
            idx=data.with_suffix(".idx");root=data.with_suffix(".root.json")
            pack.build(self.case.models,kind,scope,data)
            index.build(data,data.with_suffix(".json"),idx,root)
            opened=index.root_open(root.read_bytes(),pack.sha(root))
            actual=index.query(opened,"2026-06-30",key,index.local_range(data,idx))
            expected=read.query(self.case.models,kind,"2026-06-30",**{scope:key})
            for field in ("rows","total_observed_rows","coverage","partitions_available","partitions_required"):
                self.assertEqual(actual[field],expected[field])
if __name__=="__main__":unittest.main()

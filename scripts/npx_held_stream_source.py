"""Verified disk-spooled original; bounded XML wrapper indexes and per-row stream.

No canonical admission. A second independent full-tree verifier is required
for the bounded 25MB target before review evidence can be claimed.
"""
import contextlib,gzip,hashlib,mmap,re,tempfile,xml.etree.ElementTree as ET
MAX_HEADER=2*1024*1024
CHUNK=1024*1024
# Scope the new path to the next two retained whole originals. The aggregate
# cohort budget stays 60MB; do not silently extend canonical ingestion limits.
MAX_STREAM_ORIGINAL=25_000_000
# One exact original from the immutable Dec24 baseline exception list.
# The exception is for resource allocation only, never data admission.
HC_ACCESSION='0001104659-26-102416'
HC_RAW_SHA='486e0ecb329c69777104adb3ee29671319138f53bb1fe15dc25623b816dbe086'
HC_RAW_BYTES=67_055_596
HC_ASSET_SHA='016195bf11da34c98bcf9ebbe16d28741ddcbaefc4f13987cba7a99a4af3f4aa'
def baseline_hc_source(record):
    return (record.get('accession'),record.get('sha256'),record.get('raw_bytes'),record.get('release_asset_sha256'))==(HC_ACCESSION,HC_RAW_SHA,HC_RAW_BYTES,HC_ASSET_SHA)
# Exact retained held-original resource exceptions, independent readback required.
# These do not change generic bounds, the canonical parser, or admission gates.
# Two additional exact singletons use the already verified HC maximum (67,055,596 bytes).
EXACT_HELD_PINS={'0001206774-26-000412': ('0b3bbebbed1d6d327271c64e6f5511d8259642ff9fa4c04551c7d30d791c79b0', 39951319, 'ddef1b1b94109e095da9d97966795a25dc8e4fa1af393549a3e4cb011166cfaf'), '0001193125-26-373508': ('d1b516326f354ce40e8b5130f4a1ebc0756137d4488fe22ff280f4e8238948f9', 43958243, '2d56f121013de44f0ab16b4288952b10e4c6e7be18f2b6c0bcb4408f82f91763'), '0001344676-26-000010': ('a2ebba10ab6416c1a31b98d7dbf181907b08d0b31ed13803d80ef26ea9024888', 48094515, '47f2f9a4c311c61cc18bb3cd6941f556a3ee9b20d4e1819482346a51fc5a4c6a'), '0001104659-26-099014': ('9dc2a16f7c97db504390c5b1050e5713a4121ab304ca5bd6bfedf8eb3d0206cb', 26002449, 'a9a3525535bf6c0cffc98bbf53f9ce1c9bea61a6393970943b2531fa20262058'), '0001104659-26-102041': ('9c5c582c7d921a5bfc5eaee4baf9e05508ec8c51a102f2b09f1cae48830ae916', 25075444, '91dc4aecc805358c0ea0993c6111f3caece8d81ab14572f3920cc6f41df3f067'), '0001115418-26-000010': ('e414f7980ddf68e490fc3ebf1670f141c2e2ee46674673049afc9bf0c1562a84', 47112677, '016195bf11da34c98bcf9ebbe16d28741ddcbaefc4f13987cba7a99a4af3f4aa'), '0001193125-26-376108': ('98371fcdb81081bd28deba5b2f5ebd33b3d6a7af8406b89cf15b5e6e786753c5', 51109616, '1c779a733d4d5f34f030929ca55d373dded2b236e92ae011c8f3b423aec26130'), '0001398344-26-016196': ('a275b5d09cafa734a2589bbf537ff23ab0fb661e7fa92c3d178fc70bb0f905f9', 29735726, '1c779a733d4d5f34f030929ca55d373dded2b236e92ae011c8f3b423aec26130'), '0001193125-26-372439': ('4dd3ff353f4267aa057691b61a3bef67690e46d32d58978540bc621751a2ec15', 66898647, '2d56f121013de44f0ab16b4288952b10e4c6e7be18f2b6c0bcb4408f82f91763'), '0001193125-26-376365': ('7fde159727f817802fe9c0ec27a9ba21040e5760a0db1b4b2c3463ee8284cad6', 65226900, '1c779a733d4d5f34f030929ca55d373dded2b236e92ae011c8f3b423aec26130')}
def exact_held_source(record,accession):
    return accession in EXACT_HELD_PINS and record.get('accession')==accession and (record.get('sha256'),record.get('raw_bytes'),record.get('release_asset_sha256'))==EXACT_HELD_PINS[accession]
def original_bound_allowed(record,limit,exact_held_accession=None):
    if exact_held_accession is not None:
        return exact_held_source(record,exact_held_accession) and limit==record['raw_bytes'] and MAX_STREAM_ORIGINAL<limit<=HC_RAW_BYTES
    return (0<limit<=MAX_STREAM_ORIGINAL or (limit==HC_RAW_BYTES and baseline_hc_source(record))) and 0<record['raw_bytes']<=limit
def tag(node):return node.tag.rsplit('}',1)[-1]
@contextlib.contextmanager
def verified_original(t,record,limit,directory,exact_held_accession=None):
    if not original_bound_allowed(record,limit,exact_held_accession):
        raise ValueError('stream original bound')
    members=[m for m in t.getmembers() if m.name.endswith(record['raw_file'])]
    if len(members)!=1 or not members[0].isfile() or members[0].size!=record['archive_bytes']:
        raise ValueError('archive member mismatch')
    digest=hashlib.sha256();size=0
    with tempfile.TemporaryFile(dir=directory) as spool:
        with t.extractfile(members[0]) as f,gzip.GzipFile(fileobj=f) as z:
            while chunk:=z.read(CHUNK):
                size+=len(chunk)
                if size>limit or size>record['raw_bytes']:raise ValueError('stream original size ceiling')
                digest.update(chunk);spool.write(chunk)
        if size!=record['raw_bytes'] or digest.hexdigest()!=record['sha256']:raise ValueError('stream original hash/length')
        spool.flush();spool.seek(0)
        yield spool

class SliceReader:
    """File-like read limited to exact XML body, no document-sized copy."""
    def __init__(self,source,start,end):
        self.source=source;self.pos=start;self.end=end
        while self.pos<end and source[self.pos] in (9,10,13,32):self.pos+=1
    def read(self,size=-1):
        # ElementTree iterparse provides a size. Never allocate an unbounded
        # slice even if a caller passes -1.
        if size<0:size=CHUNK
        stop=min(self.pos+min(size,CHUNK),self.end);data=self.source[self.pos:stop];self.pos=stop;return data

def wrapper_ranges(source):
    header=list(re.finditer(rb'<SEC-HEADER>|</SEC-HEADER>',source,re.I))
    if len(header)!=2 or header[0].group().upper()!=b'<SEC-HEADER>' or header[1].group().upper()!=b'</SEC-HEADER>' or header[1].end()-header[0].start()>MAX_HEADER:
        raise ValueError('missing, duplicate or oversized SEC header')
    ranges=[];start=None
    for m in re.finditer(rb'<XML>|</XML>',source,re.I):
        if m.group().upper()==b'<XML>':
            if start is not None:raise ValueError('nested XML wrapper')
            start=m.end()
        else:
            if start is None:raise ValueError('unmatched closing XML')
            if re.compile(rb'<!DOCTYPE|<!ENTITY',re.I).search(source,start,m.start()):
                raise ValueError('unsafe XML declaration')
            ranges.append((start,m.start()));start=None
    if start is not None or not ranges:raise ValueError('unterminated or absent XML')
    return source[header[0].start():header[1].end()],ranges

def rows_from_documents(source,ranges):
    for begin,end in ranges:
        stack=[];kind=None
        for event,node in ET.iterparse(SliceReader(source,begin,end),events=('start','end')):
            if event=='start':
                stack.append(node)
                if len(stack)==1:kind=tag(node)
                continue
            if len(stack)==2:
                if kind=='proxyVoteTable' and tag(node)=='proxyTable':yield node
                stack[0].remove(node);node.clear()
            stack.pop()

@contextlib.contextmanager
def document_stream(spool,validate_identity,record,witness):
    with mmap.mmap(spool.fileno(),0,access=mmap.ACCESS_READ) as source:
        header,ranges=wrapper_ranges(source);covers=[]
        for begin,end in ranges:
            it=ET.iterparse(SliceReader(source,begin,end),events=('start',))
            _,node=next(it)
            if tag(node)=='edgarSubmission':
                if end-begin>MAX_HEADER:raise ValueError('oversized cover')
                covers.append(ET.fromstring(source[begin:end].lstrip()))
        if len(covers)!=1:raise ValueError('missing or multiple cover')
        cover=validate_identity(header,covers[0],record,witness)
        if 'NOTICE' in cover[1].upper():raise ValueError('expected non-notice source ballots')
        yield cover,rows_from_documents(source,ranges)

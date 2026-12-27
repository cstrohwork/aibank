"""Offline #57 witness extraction. Only a pinned SEC submissions ZIP; no network or admission."""
import argparse, hashlib, json, pathlib, re, zipfile

MAX_MEMBER = 32 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
MAX_MEMBERS = 200

def unique_json(raw):
    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise ValueError('duplicate JSON key: ' + k)
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=pairs)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def extract(queue, archive, out):
    if out.exists():
        raise ValueError('output must be a new isolated directory')
    selected = queue['queue']
    if not 1 <= len(selected) <= 100:
        raise ValueError('issuer budget exceeded')
    ciks = [r['cik'] for r in selected]
    if len(set(ciks)) != len(ciks) or any(not re.fullmatch(r'[0-9]{10}', c) or int(c) == 0 for c in ciks):
        raise ValueError('invalid/duplicate CIK')
    out.mkdir(parents=True)
    count = total = 0
    results = []
    with zipfile.ZipFile(archive) as z:
        entries = {}
        for i in z.infolist():
            if re.fullmatch(r'CIK[0-9]{10}(?:-submissions-[0-9]+)?\.json', i.filename):
                if i.filename in entries:
                    raise ValueError('duplicate archive member: ' + i.filename)
                entries[i.filename] = i
        def get(name):
            nonlocal count, total
            i = entries.get(name)
            if i is None:
                raise ValueError('missing member: ' + name)
            if i.file_size > MAX_MEMBER or total + i.file_size > MAX_TOTAL or count >= MAX_MEMBERS:
                raise ValueError('extraction budget exceeded')
            with z.open(i) as f:
                raw = f.read(MAX_MEMBER + 1)
            if len(raw) != i.file_size or len(raw) > MAX_MEMBER:
                raise ValueError('member size mismatch')
            value = unique_json(raw)
            count += 1
            total += len(raw)
            return raw, value
        for r in selected:
            cik = r['cik']
            root = 'CIK' + cik + '.json'
            staged = []
            try:
                raw, obj = get(root)
                if not isinstance(obj, dict) or str(obj.get('cik')).zfill(10) != cik:
                    raise ValueError('root CIK mismatch')
                staged.append((root, raw))
                files = obj['filings']['files']
                if not isinstance(files, list):
                    raise ValueError('invalid shard manifest')
                names = [x['name'] for x in files]
                if len(set(names)) != len(names) or any(not re.fullmatch(r'CIK' + cik + r'-submissions-[0-9]+\.json', n) for n in names):
                    raise ValueError('invalid/duplicate shard')
                for n in names:
                    raw, data = get(n)
                    if not isinstance(data, dict):
                        raise ValueError('invalid shard JSON')
                    staged.append((n, raw))
                folder = out / cik
                folder.mkdir()
                for n, raw in staged:
                    (folder / n).write_bytes(raw)
                receipts = []
                for n, raw in staged:
                    readback = (folder / n).read_bytes()
                    if readback != raw:
                        raise RuntimeError('raw readback mismatch')
                    receipts.append({'member': n, 'sha256': digest(raw), 'bytes': len(raw), 'path': cik + '/' + n})
                results.append({'cik': cik, 'accession': r['accession'], 'status': 'extracted_held', 'members': receipts})
            except (ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile) as e:
                results.append({'cik': cik, 'accession': r['accession'], 'status': 'held_missing_or_invalid', 'error': str(e), 'members': []})
    receipt = {'scope': 'retained raw bytes only; chronology and source originality still require verification', 'queue_issuers': len(selected), 'extracted_issuers': sum(r['status'] == 'extracted_held' for r in results), 'read_members': count, 'read_bytes': total, 'admissions': 0, 'results': results}
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('queue', type=pathlib.Path)
    p.add_argument('archive', type=pathlib.Path)
    p.add_argument('output', type=pathlib.Path)
    a = p.parse_args()
    print(json.dumps(extract(unique_json(a.queue.read_bytes()), a.archive, a.output)))

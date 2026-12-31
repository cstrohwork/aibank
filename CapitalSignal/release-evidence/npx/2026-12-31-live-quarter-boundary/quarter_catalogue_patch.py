"""Exact-source proposal only: bucket newly observed live rows by literal filing date.
No acquisition or shared-writer install. SEC recovery owner must independently review.
"""
import hashlib
import difflib
from pathlib import Path
BASE_BLOB="cd94356a558a87c516d8acbcaa6bfbf116259bd6"
PATH="scripts/sec_history.py"
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

OLD="""        current_key = f'{today.year}Q{(today.month - 1) // 3 + 1}'
        current_path = history / 'catalogue' / (current_key + '.json.gz')
        current_rows = load(current_path, [])
        merged = {row['accession']: row for row in current_rows}
        for row in live_rows:
            merged[row['accession']] = row
        if live_rows:
            save(current_path, sorted(merged.values(),
                key=lambda row: (row['filing_date'], row['accession'])))
            rows = [row for row in rows if row['accession'] not in {x['accession'] for x in live_rows}]
            rows.extend(live_rows)
"""
NEW="""        # The discovery day and SEC filing date can cross a quarter/year boundary.
        # Preserve literal source dates; do not infer dates from the running clock.
        live_by_quarter = collections.defaultdict(list)
        for row in live_rows:
            filed = dt.date.fromisoformat(row['filing_date'])
            if filed.isoformat() != row['filing_date']:
                raise ValueError('Noncanonical live filing date')
            key = f'{filed.year}Q{(filed.month - 1) // 3 + 1}'
            live_by_quarter[key].append(row)
        for key, additions in sorted(live_by_quarter.items()):
            quarter_path = history / 'catalogue' / (key + '.json.gz')
            quarter_rows = load(quarter_path, [])
            merged = {row['accession']: row for row in quarter_rows}
            for row in additions:
                merged[row['accession']] = row
            save(quarter_path, sorted(merged.values(),
                key=lambda row: (row['filing_date'], row['accession'])))
        if live_rows:
            rows = [row for row in rows if row['accession'] not in {x['accession'] for x in live_rows}]
            rows.extend(live_rows)
"""
def propose(source):
    if blob(source.encode()) != BASE_BLOB or source.count(OLD)!=1:
        raise ValueError("exact reviewed writer source required")
    return source.replace(OLD,NEW,1)
def make_diff(source):
    return ''.join(difflib.unified_diff(source.splitlines(True),propose(source).splitlines(True),fromfile="a/"+PATH,tofile="b/"+PATH))
if __name__=="__main__":
    import sys
    print(make_diff(Path(sys.argv[1]).read_text()),end="")

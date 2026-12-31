"""Private firm evidence only. Never choose a winner by accession or acceptance."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from types import ModuleType
import gzip
import json
import sys
import tarfile

NORMAL = {
    "0000947871-26-000967": "318b04734b9de9170029b033f7040f35413b8eba",
    "0001914606-26-000010": "51fdf5a128dba4227c17b820f3bd727b151252c0",
    "0001914606-26-000009": "623aedfde1f69f65dd44e0a854c013299b5df504",
    "0001914606-26-000008": "5fe0e5be5302dda3fcb744ba26d8cbbeee710e35",
    "0001825611-26-000005": "7ca7923beb728c6feafbdc8757f9a8e03ff7d8c4",
    "0001802533-26-000005": "34121a3fd7b31531aa973be1e4fc47fd72b630f3",
    "0001825611-26-000006": "eef57b296a1effa7e9f22ae88d7377e1989485a4",
    "0002043591-26-000005": "2e0bcbb4575d8fb7bfecf9a6966100944f34593e",
    "0002044420-26-000005": "fbcc4402a600305c2a61ddb501c11d673591b325",
    "0002040901-26-000005": "3c13e05fbb967c81ea0782ed29581031c889c1a9",
    "0001802533-26-000006": "6c1d305cf13f4c8c1e6d48f08658d161e92de104",
    "0002044420-26-000006": "3043c142ff480e748e1c25a150739819482d6bc1",
    "0002043591-26-000006": "d1eb732a5845c75fa06707463617323fb77abe52",
    "0002040901-26-000006": "4b1f703a2f4b9a72be0d42429d8e95ddf963bd8c",
    "0000947871-26-000982": "a9c50f3be9b031ac53f1b40530e6e8b7370e8912"
}
CIKS = set(["0001802533","0002044420","0001914606","0001825611","0002040901","0002043591","0001830731"])
CAT = '463fc3bc0d311a6560155dd570dbe34d5202092e'
PRIOR = '70277d7e094f3317495a279b83ce4b53ea458b972b5ed485c80b704d13fbb5eb'
ACCESS = '20b720f359671124213c3746331b82127e883e3d083d7c84ad7d294418f37f82'


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def helper(root, name, pin):
    path = root/'source'/(name+'.py')
    data = path.read_bytes()
    check(sha256(data).hexdigest() == pin, name)
    module = ModuleType(name)
    exec(compile(data, str(path), 'exec'), vars(module))
    return module


def subset(rows):
    return sorted(r['accession'] for r in rows if r['cik'] in CIKS and
                  r['filing_date'] >= '2026-10-01' and r['form'].startswith('13F'))


def read_reports(root, state, catalogue, shards, h):
    def unpack(path, pin):
        data = path.read_bytes()
        check(h.git_blob(data) == pin, str(path))
        return json.loads(gzip.decompress(data))

    ledger = unpack(state, h.STATE)
    cat = unpack(catalogue, CAT)
    check(subset(ledger.values()) == subset(cat) == sorted(NORMAL), 'bounded census')
    files = {r['accession']: r for r in cat if r['accession'] in NORMAL}
    groups = defaultdict(list)
    for a in sorted(NORMAL):
        groups[ledger[a]['release_asset_sha256']].append(a)
    reports, lines = {}, {}
    for pin, names in sorted(groups.items()):
        path = shards/(pin[:8]+'.tar')
        check(h.digest(path) == pin, 'retained TAR')
        with tarfile.open(path) as tar:
            entries = json.load(tar.extractfile('MANIFEST.json'))
            manifest = {e['accession']:e for e in entries}
            check(len(entries) == len(manifest), 'manifest collision')
            for a in names:
                doc = unpack(root/'norm'/(a+'.json.gz'), NORMAL[a])
                meta = ledger[a]
                rows, report = h.read_source(tar, manifest, meta)
                check(doc['report_date'] == report['portfolio_date'] ==
                      ('2026-06-30' if a=='0001914606-26-000009' else h.PERIOD) and
                      doc['manager_cik'] == meta['cik'] and
                      all(doc[k] == meta[k] == files[a][k] for k in
                          ('accession','form','source','filing_date','cik')), 'filing drift')
                raw = gzip.decompress(tar.extractfile(meta['raw_file']).read())
                report['submission_effective'] = h.iso(h.sec_header(raw,b'EFFECTIVENESS DATE'))
                report['known_on'] = max(h.iso(report['sec_acceptance_header'][:8]), report['filed_as_of'])
                report['normalized_blob'] = NORMAL[a]
                reports[a] = report
                for j,(node,row) in enumerate(zip(rows,doc['holdings'],strict=True),1):
                    check(h.fields(node) == h.normalized(row), 'XML line drift')
                    votes = [h.text(node,'{*}votingAuthority/{*}'+k) for k in ('Sole','Shared','None')]
                    kind = ('option' if row['put_call'] else 'non_share' if row['share_type'] != 'SH'
                            else 'nonpositive' if Decimal(row['shares']) <= 0 else 'share')
                    lines[a,j] = dict(accession=a, ordinal=j, kind=kind, security_id='cusip:'+row['cusip'],
                                      reporter_id='cik:'+meta['cik'], issuer=row['issuer'],
                                      title=row['class'], shares=row['shares'], value=row['value_usd'],
                                      unit=row['share_type'], option=row['put_call'], votes=votes,
                                      discretion=h.text(node,'{*}investmentDiscretion'),
                                      manager=h.text(node,'{*}otherManager'))
    return reports,lines


def valid_cusip(value):
    alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#'
    if len(value)!=9 or value[-1] not in alphabet[:10] or any(c not in alphabet for c in value):
        return False
    digits = (str(alphabet.index(c)*(1+i%2)) for i,c in enumerate(value[:8]))
    return (sum(sum(map(int,d)) for d in digits)+int(value[-1]))%10==0


def compare(before, after, issues):
    """Compare unique ordinary lines only. Missing proof never creates a position date."""
    reasons = set(issues)
    if max(len(before),len(after)) > 1:
        reasons.add('multiple_lines')
    for row in before+after:
        if row['discretion'] != 'SOLE' or row['manager'] not in ('','0'):
            reasons.add('manager_role')
        if row['kind'] != 'share':
            reasons.add('nonpositive')
        if not all(row['votes']) or sum(map(Decimal,row['votes'])) != Decimal(row['shares']):
            reasons.add('vote_quantity')
    if len(before) == len(after) == 1:
        left,right = before[0],after[0]
        if any(left[k] != right[k] for k in ('issuer','title','unit','discretion','manager')):
            reasons.add('identity_or_role_change')
    if reasons:
        return 'unresolved',sorted(reasons)
    if not before:
        return 'new',[]
    if not after:
        return 'removed',[]
    changed = any(Decimal(left[k]) != Decimal(right[k]) for k in ('shares','value'))
    return ('amended' if changed else 'unchanged'),[]


def events(reports, lines, selection):
    groups = defaultdict(list)
    for (a,j),row in lines.items():
        if reports[a]['portfolio_date'] != '2026-09-30':
            check(a not in selection, 'selected other period')
            row['stage'] = 'other_period'
            continue
        row['stage'] = ('candidate' if a in selection and row['kind']=='share' else
                        'outside' if a in selection else
                        'original' if reports[a]['form']=='13F-HR' else 'other_amendment')
        if row['kind'] in ('share','nonpositive'):
            groups[row['reporter_id'],row['security_id'],a].append(row)
    for a in sorted(selection):
        rid = selection[a][1]
        chain = sorted(k for k,v in reports.items() if 'cik:'+v['cik']==rid and
                       v['portfolio_date']=='2026-09-30')
        orig, = [k for k in chain if reports[k]['form']=='13F-HR']
        amendments = [k for k in chain if k!=orig]
        check(a in amendments and all(reports[k]['form']=='13F-HR/A' and
              reports[k]['amendment_type']=='RESTATEMENT' and reports[k]['amendment_number']=='1'
              for k in amendments), 'unexpected chain')
        problems = set()
        if len(amendments)!=1:
            problems.add('repeated_amendment_number')
        if reports[orig]['known_on'] >= reports[a]['known_on']:
            problems.add('day_order')
        for k in chain:
            if reports[k]['table_rows_less_cover'] or reports[k]['table_value_less_cover']:
                problems.add('original_cover' if k==orig else 'amendment_cover')
        for sid in sorted({s for r,s,k in groups if r==rid}):
            check(valid_cusip(sid.removeprefix('cusip:')), 'CUSIP check digit')
            members = {k:[x['ordinal'] for x in groups[rid,sid,k]] for k in chain}
            status,reasons = compare(groups[rid,sid,orig],groups[rid,sid,a],problems)
            first = latest = None
            if not reasons:
                first = reports[a if status=='new' else orig]['filed_as_of']
                if status in ('amended','removed'):
                    latest = reports[a]['filed_as_of']
            yield dict(reporter_id=rid,security_id=sid,original=orig,observed=a,members=members,
                       status=status,reasons=reasons,first_public_filed_on=first,
                       latest_public_update_on=latest,trade_date=None,position_effective_date=None)


def bind(r, row, report):
    check(r[0]==row['security_id'] and r[2]==row['reporter_id'] and
          r[1]==row['issuer'] and Decimal(r[4])==Decimal(row['shares']) and
          Decimal(r[5])==row['value'] and r[6:8]==[row['accession'],row['ordinal']] and
          r[8:]==[report['filed_as_of'],report['source'],report['portfolio_date'],'replace']+[None]*4,
          'candidate mismatch')


def build(root,state,catalogue,shards,base,prior,out):
    h = helper(root,'verify_firm_scope73_raw','7e2549626c9b9b035aa7c6620650a82d743e4362f14625f391919951a16cd5dc')
    g = helper(root,'prepare_ownership_firm_routeguards_scope81','1b0712aee1a2b51272c4c3f60beef5eba517c3bfa6c52f69e34fb73783ed3aff')
    reports,lines = read_reports(root,state,catalogue,shards,h)
    transport = base/'transport'
    info = json.loads(g.read(transport/'receipt.json',g.PINS[0]))
    previous = json.loads(g.read(prior/'receipt.json',PRIOR))
    check(previous['generation']==g.TAG and previous['source']==info['source'] and
          previous['domain']==info['domain']=='firm','generation')
    reporters = {'cik:'+c for c in CIKS}
    selected = {}
    for r in map(json.loads,g.read(base/'input/accessions.jsonl',ACCESS).splitlines()):
        if r[1] in reporters:
            check(r[0] in reports and r[0] not in selected and r[2]==reports[r[0]]['filed_as_of']
                  and r[3]=='replace' and r[5]==0,'selection')
            selected[r[0]] = r
    check(len(selected)==len(reporters) and {r[1] for r in selected.values()}==reporters,'reporters')
    decisions = list(events(reports,lines,selected))
    lookup = {(e['reporter_id'],e['security_id']):e for e in decisions}
    pending = {k for k,v in lines.items() if v['stage']=='candidate'}
    check(Counter(a for a,j in pending)=={a:r[4] for a,r in selected.items()},'slice')
    for name in ('negative.jsonl','holds.jsonl'):
        check(not any((r[0],r[1]) in pending for r in g.rows(prior,previous,name)), 'prior intersection')
    securities = {lines[k]['security_id'] for k in pending}
    routes = {}
    for axis,keys in zip(g.AXES,(securities,reporters)):
        name = axis+'.json'
        gates = json.loads(g.read(prior/name,previous['files'][name]))
        for key in keys:
            routes[key] = dict(prior=gates[key],new_holds=0,first_offset=None)
    hashes = defaultdict(list)
    keys = []
    revisions = Counter()
    for part,raw in g.source(transport,info):
        r = json.loads(raw.decode())
        revisions[r[11]] += 1
        if r[2] in reporters or r[6] in reports:
            k = (r[6],r[7])
            check(k in pending, 'unexpected current key')
            pending.remove(k)
            bind(r,lines[k],reports[r[6]])
            e = lookup[r[2],r[0]]
            pages = []
            for identity in (r[0],r[2]):
                pos = len(hashes[identity])
                pages.append(divmod(pos,137))
                if e['reasons']:
                    gate = routes[identity]
                    gate['new_holds'] += 1
                    if gate['first_offset'] is None:
                        gate['first_offset'] = pos
            keys.append(dict(record=r,part=part,pages=pages,sha256=sha256(raw).hexdigest(),
                             status=e['status'],reasons=e['reasons']))
        if r[0] in securities or r[2] in reporters:
            digest = g.digest(r[:11])
            for identity in (r[0],r[2]):
                if identity in routes:
                    hashes[identity].append(digest)
    check(not pending and revisions==info['revisions'],'coverage')
    for identity,gate in routes.items():
        old = gate['prior']
        check(old['before_paging'] and len(hashes[identity])==old['rows'] and
              g.seal(hashes[identity])==old['sha256'],'whole route')
        gate['status'] = 'hold' if gate['new_holds'] else old['status']
    out.mkdir(mode=0o700)
    payloads = {'reports.json':g.line(reports),'routes.json':g.line(routes)}
    for name,items in [('ledger',[lines[k] for k in sorted(lines)]),('events',decisions),('keys',keys)]:
        payloads[name+'.jsonl'] = b''.join(map(g.line,items))
    for name,data in payloads.items():
        (out/name).write_bytes(data)
    receipt = dict(domain='firm',generation=g.TAG,source=info['source'],prior=PRIOR,accessions=ACCESS,
                   ledger=h.STATE,catalogue=CAT,period=g.PERIOD,transport=g.PINS[0],
                   scanned=sum(revisions.values()),replacements=revisions['replace'],reports=len(reports),
                   raw=len(lines),stages=Counter(x['stage'] for x in lines.values()),
                   events=Counter(x['status'] for x in decisions),current=Counter(x['status'] for x in keys),
                   reasons=Counter(reason for x in keys for reason in x['reasons']),admitted=0,
                   routes={axis:Counter((routes[k]['prior']['status']+'_'+routes[k]['status']) for k in ids)
                           for axis,ids in zip(g.AXES,(securities,reporters))},
                   files={name:sha256(data).hexdigest() for name,data in payloads.items()})
    (out/'receipt.json').write_bytes(g.line(receipt))


if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))

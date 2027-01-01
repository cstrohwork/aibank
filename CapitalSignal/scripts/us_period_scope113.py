"""Offline, private Scope113. Python 3.12 us_period_scope113.py INPUT_DIR NEW_FILE."""
from datetime import date, timedelta
import hashlib
import importlib.util
from pathlib import Path
import sys
import time


def load_catalog():
    path = Path(__file__).with_name("us_catalog_scope112.py")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != "ed2510e014fbf9d6cf8be88e8f306fd1f768027faf54a136c7edf370c4ee78ee":
        raise ValueError("catalog drift")
    spec = importlib.util.spec_from_file_location("private_catalog", path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(data, str(path), "exec"), vars(module))
    return module


base = load_catalog()
require = base.require
VERSION = "cs227.us.113.1"
MAIN = "68516514a169bf14d3e2a64c4d6a2b7b9a6c7efe"
BASE = "a247722df6b8fbb098def78020e56cd16cd2123e"
PINS = {
    "0000004127/inc.gz": "2c4ca4f87ae8db335da9373f7cfe861f6ff1e7c1ca2dbcf3b67d2cc21573b222",
    "0000004127/new.gz": "e47a18068f7b50786923469934ddf0df6510cb4603a7c01738cf367b4b52ba50",
    "0000004127/old.gz": "840ae920f332501601230c5602fd76652a707ea68a5816471d23f65e65c14a6f",
    "0000004127/view.json": "f8ed7e0de636beeddc1372400f7731ce893e3cd140b14b4fb9ed068f84f311e4",
    "0000009389/inc.gz": "3c196a948825721d8d956120325800626d6c93501a5a6b327addfee53bdde927",
    "0000009389/new.gz": "62c5f0cb2dc45333042df16aac820b63fe32e93b617ffddfcfaeb245edb7b658",
    "0000009389/old.gz": "610df4da067a17a0112236998e19b68c16cbda96c26c1c2e40d291e1fe9ce146",
    "0000009389/view.json": "d45d41d4cf3b81511afe34725aaaee86ed29bf9f4f1e05f45d6d6ddbf3a99d28",
    "0000021076/inc.gz": "e663d025791f2b2b2e42aaac5820857d7b30b4b37e855e1adf52f7f58ee8c2a0",
    "0000021076/new.gz": "8edf664a8c62b75fd7270db47dcd0280f741f313e11d13942917530d8680bad2",
    "0000021076/old.gz": "93d0812ee4cd38a43a5dddb7f070aeaa7fa62807c707e972fc19c1ae8b6b7bb4",
    "0000021076/view.json": "93c2b0d1393d4ac73facfe56d0d47f3249124de51646742575750b06151ad9b9",
    "0000036377/inc.gz": "84f24fd6fbade03249224271289c722d83a21f4e870bfc69c4de8c0681477181",
    "0000036377/new.gz": "1a2e41d4add8019809efe88a9f414b139ff7ff9b7264dbb4062e9aff684b5d17",
    "0000036377/old.gz": "195bbbd3e2b64387016bd84edb98df6121c5a304da48317699c9b4c83a28c3e7",
    "0000036377/view.json": "fc18aff7416ad91319dc6c0830c19149c2fe81cd5ff9d5e1115f3335f809407f",
    "0000049196/inc.gz": "ed86cbcfeb0a754c484d06ac45a7427fe50623e590071123ab85c4490b55b13b",
    "0000049196/new.gz": "3e77fbdd04b369ca29c4634fe9226eb73244c7218fde8e3498ce0260f09b7618",
    "0000049196/old.gz": "f2d5e2840a59a3fd340f35dc3fb01a7d3f7ac61cb1b5f6fb38626ed3aa2f7405",
    "0000049196/view.json": "f05b2e0ca9c57828fd76ea13c1db98922d246564270430e73a0cf8ce76c7ff0e",
    "0000066004/inc.gz": "f967f259d2946f4a30f33c3a53ab8e2fc907effdc0088c13fe912d4cb5e7ab33",
    "0000066004/new.gz": "dd0740a465ec03e1e23bdb2456d79c44723a1e5be3e4a1f227caf6e7fee063c0",
    "0000066004/old.gz": "4f374b26567fc54e7936bc2a30bb6f0a5fdb4121795fd0d2f974875d261016c5",
    "0000066004/view.json": "1ec956181a33ff397d6ac01522972c9e6e136fc1c782ac9211baf024b8844447",
    "0000072573/inc.gz": "fd575ce9268d985892f755ead8b71b47063b93ce2e56fabf1c86e959992aeeef",
    "0000072573/new.gz": "6a8e9018a789033d768ebf08484a2d9594906520513119a9a6d94d997bc6fc44",
    "0000072573/old.gz": "5f39f3d17de3a54f2d3242f3c4809688d50711191feeaa679ae57163b10dbd76",
    "0000072573/view.json": "9a177cdbde1386562741f02f7ac18436c930ded3e8a1a49f0b7706e66934d88e",
    "0000874501/inc.gz": "87461170495ef150083fad2d3717fc66a330e7ad6f9f87e57cd511e8680e4afa",
    "0000874501/new.gz": "91f57d29786b2870d778ed7d6884b67da0189030e282691129ef913f3149a132",
    "0000874501/old.gz": "7ec94c45051d664312dc27d1758181fcb201dff42fb2429947b7e2e9b0e86106",
    "0000874501/view.json": "78f9061dc6d15a914c132ee1fff1bd09011ac57bbca84f82e592a80199c537bc",
    "0000877212/inc.gz": "657bda642eb7ca408d046855a9c5e8bf21d744cd0e265f1b70d3ea4a2f06ddbd",
    "0000877212/new.gz": "c5f80b89a5e9fcecfa789498ca3bf0557cef821ce32bf49e19b5ae9c6ebf7d92",
    "0000877212/old.gz": "3e1dcba4c5dcc569eb569a132df066a149516abf06f90c76e796e2beeb15d2aa",
    "0000877212/view.json": "140c047360105ca864d4bbea4a26d01b14b5711d55950eea84440e4f63652597",
    "0000896159/inc.gz": "54b7eefb18ff54d2dac6da49481c19ccb1685f9bf31f47ef3d3ded7131fefb9d",
    "0000896159/new.gz": "2fb5f69cfcb94115cf3cd7c571a309e9be316a9af312036527b29c278e751d64",
    "0000896159/old.gz": "e18d2013432d21fefd6e009d4d6240e80951364c45c518e3fe7c76a8b35b0ada",
    "0000896159/view.json": "9bb64e25f9a619ea58aa4b3958a550c786c0622ac7ecb4aef2587e08add5b202",
    "0000896878/inc.gz": "3c2c05272eefe257f1969b01d1f859d39136c8025e6499cef4f7afb72d819b23",
    "0000896878/new.gz": "06409de143b5536e405b68a1124f1fa0a210dafbdca8023d0c6bc8f19828ceb0",
    "0000896878/old.gz": "90efe79bcd825e6d81a02558b777b462be3ff97e07b7cbb4460d5f307e3b4689",
    "0000896878/view.json": "1939b3a5bdb243ef4dcfb185d838d8e8bff66966af2a6e694ed0689bd77bd2f9",
    "0001035092/inc.gz": "ab125cb9e9336249be5e0f2706cae26e947c3e5547f073a583be7b8c3b10dbd4",
    "0001035092/new.gz": "dd7dc9eede07ee41fe4db78f713c9b3da3c7eab5c88884ad1e0487c9231b7ba9",
    "0001035092/old.gz": "65bb6f967cd246f32d922e3a51bc05454a0ec6b2b7307de988cae1054c27b303",
    "0001035092/view.json": "d0170e89d1c463d07fb8a002800a26921b77da0dbe77131c673bc2660c6ba657",
    "0001037868/inc.gz": "4a791b1361ad362841fe373e0a3547765307546749effee7d2d21c962eacfdd8",
    "0001037868/new.gz": "dccea59812f0694be216d50ceaec7a68a60c3f0d5717fa98a99434b974f46b29",
    "0001037868/old.gz": "ac2d8ce4654eae430ba707e1b35b025e045cc58415539512787d7591393a228c",
    "0001037868/view.json": "0a602961ea89c13b096ba63baa8d947b8f61a0021d634d8ba09ed38535229b50",
    "0001046102/inc.gz": "ab23d5725c4dbebde5cb21e873dbdebdd72fcb89bdcc8ae0631d5cf0411fdc35",
    "0001046102/new.gz": "41700786c99dc7147d2a79b95228918610483152fc5f05e25a1a72839176f6df",
    "0001046102/old.gz": "73324b42fc4ab7d0e662ad12243f66d167bd701cd9725b8200a67a8677d81858",
    "0001046102/view.json": "858aa30801eb11d3afd76e6eede2a7287e99aa7dd53b4828292a40207027b096",
    "0001173489/inc.gz": "920296e5b34cfc593b97ae9a0672737d650f68467b7574e2ca82d87ef9690e5f",
    "0001173489/new.gz": "a1791b5962b35d6970292c2404f9808a625879e51fcd3158422320c6d6ad81c3",
    "0001173489/old.gz": "de9453e713b3cd6c492e0d79ab30382aca79bf0a75a5134ae7102c51c0f3a5a6",
    "0001173489/view.json": "045340a81f8689f79ec9db3ed8f144343fdb18e79bcf032603d41074a4085c23",
    "0001774170/inc.gz": "ded787db40487f7664061b3eafc9533636edb9f51c1852bf05ecbf6588b7da9a",
    "0001774170/new.gz": "818892a98e1db21c0dc0f20e1b08637edd66594ef683239ca272a7f8ee019c29",
    "0001774170/old.gz": "5ad5489f9f878fe057738cb83427163dc1b59b6886cc4ad63cd2dcec74399f3c",
    "0001774170/view.json": "865583759c2ee96a217bc28f715929ef8988c01ece86dfa245e78b51e134729a",
    "pilots/0000064040.json": "3c32c49d30e85d3337b974815cb5a6c8b27fb386a8b7dbfed12141a60adecdf5",
    "pilots/0000320193.json": "826d95cbf5dc54a363c759e2fb889d432560d6c9a17170ae1859b073e2b9ddeb",
    "pilots/0001045810.json": "a0909502623adea5db2d81db9c7d7b744b59c21f87538ccf4f980d4e209ca740",
    "pilots/0001418135.json": "4cfbf244e7ce617c491c2876b58fe27a117bf6d8bc21e64b9824d66737f39a97"
}
PILOTS = {"0000320193": [32, 32], "0001045810": [32, 32],
          "0000064040": [29, 26], "0001418135": [32, 30]}
COHORT = sorted({p.split("/")[0] for p in PINS if p.startswith("0")})
SKY, ZEBRA, TRANSITION = "0000004127", "0000877212", "0001774170"
# Start month of the fiscal year containing the latest 10-Q, number of that quarter.
OFFSET = {"0000021076": (7, 1), "0000896878": (8, 1), TRANSITION: (4, 2), "0000072573": (2, 3)}
DAY = timedelta(days=1)


def shift(start, n):
    y, m = divmod(start.month - 1 + n, 12)
    return date(start.year + y, m + 1, 1)


def windows(cik):
    month, last = OFFSET.get(cik, (1, 3))
    periods = {}
    def add(k, start, stop):
        periods[k] = start.isoformat(), (stop-DAY).isoformat()

    if cik == SKY:
        ends = [date.fromisoformat(x) for x in ("2026-10-02", "2025-10-03", "2024-09-27",
                                                "2023-09-29", "2022-09-30", "2021-10-01", "2020-10-02")]
        for i in range(6):
            start = ends[i+1]+DAY
            add(f"fy{i}", start, ends[i]+DAY)
            if i < 2:
                for q in range(1, 4):
                    add(f"q{q}_{i}", start+91*(q-1)*DAY, start+91*q*DAY)
    else:
        for i in range(6):
            stop = date(2026-i, month, 1)
            if cik != TRANSITION or i < 2:
                add(f"fy{i}", shift(stop, -12), stop)
            if i >= 3:
                continue
            if cik == ZEBRA:
                if i < 2:
                    start = stop
                    for q, end in enumerate((("04-04", "07-04", "10-03"),
                                             ("03-29", "06-28", "09-27"))[i], 1):
                        finish = date.fromisoformat(str(stop.year)+"-"+end)+DAY
                        add(f"q{q}_{i}", start, finish)
                        start = finish
            else:
                for q in range(1, (3 if last == 1 and i == 1 else last)+1):
                    add(f"q{q}_{i}", shift(stop, 3*q-3), shift(stop, 3*q))
        if last == 1:
            add("q4_1", shift(date(2026, month, 1), -3), date(2026, month, 1))
    return periods, last


class Fiscal(base.Calculation):
    def __init__(self, scope, db, facts, current):
        self.cik, self.facts = scope.CIK, facts
        self.periods, self.last = windows(self.cik)
        self.anchor = f"q{self.last}_0"
        self.week = self.cik == SKY
        self.tables, self.windows, self.conflicts, self.lines = {}, {}, {}, []
        for k, (start, end) in self.periods.items():
            if k == "q4_1":
                continue  # Derived only, never represented as a direct 10-Q.
            freq = "annual" if k.startswith("fy") else "quarterly"
            view = db.normalized_statements(facts, self.cik, freq, base.ASOF, end)
            self.tables[k] = {m: r["observation"] for (_, m), r in scope.flattened(view).items()}
            if k not in ("fy0", self.anchor):
                continue
            require(current[freq]["period_end"] == end and view["statements"] == current[freq]["statements"],
                    "anchor drift")
            for metric, obs in self.tables[k].items():
                ids = [facts.ref(p) for p in obs["inputs"]] if obs else []
                reason = self.check(obs, metric, start, end, freq)
                self.lines.append(dict(metric=metric, period=k, input_ids=ids, reason=reason,
                                       status="held" if reason else "source_review",
                                       review_value=None if reason else obs["value"],
                                       value=None, exportable=False))

    def ytd(self, name, i):
        if self.last == 3:
            return self.nine(name, i)
        if self.last == 1:
            return self.direct(name, f"q1_{i}")
        start, end = self.periods[f"q1_{i}"][0], self.periods[f"q2_{i}"][1]
        rows = [p for p in self.facts.rows[name] if (p["start_date"], p["end_date"]) == (start, end)
                and p["unit"] == "USD" and p["taxonomy"] == "us-gaap"
                and (name != "net_income" or p["tag"] == "NetIncomeLoss")
                and p["form"] in ("10-Q", "10-Q/A")]
        if not rows:
            return base.point(reason="missing_h1")
        cutoff = max(p["filed"] for p in rows)
        top = [p for p in rows if p["filed"] == cutoff]
        if len(top) != 1 or self.conflict(top[0]):
            return base.point(None, [self.facts.ref(p) for p in rows], "ambiguous_h1")
        return base.combine([base.point(top[0]["value"], [self.facts.ref(top[0])]),
                             self.direct(name, f"q1_{i}"), self.direct(name, f"q2_{i}")],
                            lambda y, a, b: (y, None if y == a+b else "quarter_tie_failure"))

    def calculate(self, name, k):
        if self.cik == TRANSITION and k in ("fy3", "fy5"):
            return base.point(reason="fiscal_year_transition")
        if name in base.RATIOS or name == "free_cash_flow":
            return super().calculate(name, k)
        if k == "q4_1":
            if name == "eps_diluted":
                return base.point(reason="nonadditive_per_share")
            return base.combine([self.direct(name, "fy0"), self.nine(name, 1)],
                                lambda year, prior: (year-prior, None))
        if not k.startswith("ttm") or self.week:
            return super().calculate(name, k)
        if self.cik == ZEBRA:
            return base.point(reason="irregular_week_bridge")
        if name == "eps_diluted":
            return base.point(reason="nonadditive_per_share")
        i = int(k[-1])
        return base.combine([self.direct(name, f"fy{i}"), self.ytd(name, i+1), self.ytd(name, i)],
                            lambda fy, prior, now: (fy-prior+now, None))

    def emit(self, rows, name, k, calc, prior=None, years=1):
        def growth(a, b):
            if name in base.RATIOS:
                return 100*(a-b), None
            if a*b < 0:
                return None, "sign_change"
            if b == 0:
                return None, "zero_base"
            if min(a, b) < 0:
                return None, "negative_basis"
            if calc.startswith("cagr") and a == 0:
                return None, "zero_cagr_endpoint"
            return (a/b)**(1/years)-1, None

        x = self.level(name, k)
        if prior:
            x = self.consistent(base.combine([x, self.level(name, prior)], growth))
        value, refs, reason = x
        kind = {"fy0": "annual", self.anchor: "quarterly", "ttm0": "ttm"}[k]
        start, end = self.periods[k]
        unit = ("percentage_points" if prior and name in base.RATIOS else
                "ratio" if prior or name in base.RATIOS else "USD/shares" if name == "eps_diluted" else "USD")
        rows.append(dict(key=[self.cik, kind, end, name, calc, base.ASOF, VERSION], cik=self.cik,
                         period_type=kind, start_date=start, period_end=end, end_date=end,
                         metric=name, calculation=calc, as_of=base.ASOF, formula_version=VERSION,
                         input_ids=refs, windows=[k, prior] if prior else [k],
                         currency="USD", unit=unit, status="held" if reason else "source_review",
                         review_value=None if reason else round(value, 12), reason=reason,
                         value=None, exportable=False))


    def build(self):
        rows = []
        if self.cik == TRANSITION:
            self.periods.update(fy3=(None, None), fy5=(None, None))
        for i in (0, 1):
            k = f"ttm{i}"
            if self.week:
                self.periods[k] = self.periods[f"fy{i}"]
            elif self.cik == ZEBRA:
                # Only the reference end is known for a comparable TTM. Never invent the start.
                self.periods[k] = None, self.periods[f"q3_{i}"][1]
            else:
                start = date.fromisoformat(self.periods[f"q{self.last}_{i+1}"][1])+DAY
                end = self.periods[f"q{self.last}_{i}"][1]
                require(shift(start, 12)-DAY == date.fromisoformat(end), "noncontiguous year")
                self.periods[k] = start.isoformat(), end
        for name in (*base.BASES, "free_cash_flow", *base.RATIOS):
            for now, prior in (("fy0", "fy1"), (self.anchor, f"q{self.last}_1"), ("ttm0", "ttm1")):
                self.emit(rows, name, now, "actual")
                self.emit(rows, name, now, "yoy", prior)
            self.emit(rows, name, self.anchor, "qoq", "q4_1" if self.last == 1 else f"q{self.last-1}_0")
            if name not in base.RATIOS:
                for n in (1, 3, 5):
                    self.emit(rows, name, "fy0", f"cagr_{n}y", f"fy{n}", n)
        require(len(rows) == len({tuple(r["key"]) for r in rows}) == 108, "denominator")
        return rows


def build(root):
    pilots = {}
    for cik, expected in PILOTS.items():
        path = "pilots/"+cik+".json"
        view = base.load(root, path, PINS[path])
        require(view["issuer"]["cik"] == cik and view["generation"]["source_revision"] == base.INC, "pilot")
        counts = [sum(bool(r["observation"]) for g in view["views"][f]["normalized"]["statements"].values()
                      for r in g) for f in ("annual", "quarterly")]
        require(counts == expected, "pilot availability")
        pilots[cik] = dict(annual=counts[0], quarterly=counts[1], denominator_each=40)
    catalog = dict(base.CATALOG,
                   ttm="Latest FY when newer, else FY minus prior YTD plus current YTD. "
                       "Tie H1 and 9M to discrete quarters. Hold irregular bridges. No EPS subtraction.",
                   qoq="Discrete quarter over predecessor minus one. Q1 uses FY less tied 9M for Q4. "
                       "Margin changes in percentage points.",
                   fiscal="Hold 53-week FY bases and comparisons across fiscal transitions.")
    require(len(COHORT) == 16 and not set(COHORT) & PILOTS.keys(), "cohort")
    # Isolated module, no mutation of imported #706 globals.
    with base.patch.multiple(base, PINS=PINS, COHORT=COHORT, VERSION=VERSION, MAIN=MAIN,
                             BASE=BASE, CATALOG=catalog, Calculation=Fiscal):
        packet = base.build(root)
    packet["pilot_regression_only"] = pilots
    return packet


if __name__ == "__main__":
    start = time.perf_counter()
    raw = base.reader().encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as output:
        output.write(raw)
    print(base.digest(raw), len(raw), round(time.perf_counter()-start, 5))

# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_watch295.py。需Node及V293旧存档。见V295.md。只核对页面，不取行情。
import csv
from fractions import Fraction
from hashlib import sha256
import json
from math import ceil, floor
from pathlib import Path
import subprocess

from main_data import ROOT
from price_interval293 import grid
from review_prices293 import archived, extract

HERE = Path(__file__).resolve().parent
PAGE = HERE/"V295_watch.html"
SIDES = ("dip", "jump")
CHECK = """
const data=JSON.parse(require("fs").readFileSync(0,"utf8"));
function summarize(p,values,a,b){
  const r=compute(p,values);
  if(r.error)return {error:true};
  return {dip:r.dip,jump:r.jump,diffs:r.rows.filter(x=>x.x!==x.y).length,
    flips:r.rows.filter(x=>x.a!==x.b).length,fa:mode(p,a),fb:mode(p,b),steps:fundGap(p,a)};
}
const base=Object.fromEntries(plan.stocks.map(r=>[r[0],[r[4],r[4],true]]));
const runs=data.trials.map(([name,id,a,b,live])=>{
  const v={...base,[id]:[a,b,live]};
  return summarize(plan,v,plan.ref,plan.ref);
});
const archive=data.archive.map(row=>summarize(row.p,row.values,row.a,row.b));
const modes=data.fund.map(v=>[mode(plan,v),fundGap(plan,v)]);
console.log(JSON.stringify({plan,runs,archive,modes,spans:plan.stocks.map(r=>span(r[4]))}));
"""


def read(name):
    with (HERE/name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def good(price, ref):
    return 300 < price < 9000 and abs(Fraction(price, ref)-1) < Fraction(93, 1000)


def trials(stocks):
    yield ["unchanged", "002456", 497, 497, True]
    for stock in stocks:
        c = stock["code"]
        ref = grid(stock["previous_close"], 100)
        yield ["no_volume", c, ref, ref, False]
        if stock["min_if_unchanged"]:
            low = grid(stock["min_if_unchanged"], 100)
            high = grid(stock["max_if_unchanged"], 100)
            for title, a, b in (("lower", low-1, low), ("upper", high, high+1), ("both_out", low-1, high+1)):
                yield [title, c, a, b, True]


def earlier():
    for day, folder, ranks, refs, cut, _ in archived():
        q = extract(day, folder, refs)
        rows = []
        values = {}
        for c in ranks["dip"]:
            rows.append([c, c, ranks["dip"].index(c)+1, ranks["jump"].index(c)+1, grid(refs[c], 100)])
            values[c] = [grid(q[c]["price"], 100), grid(q[c]["other"], 100), q[c]["volume"] > 0]
        assert len(rows) == 105
        p = dict(stocks=rows, ref=grid(refs["510300"], 1000), down=ceil(cut[0]*1000)-1, up=floor(cut[1]*1000)+1)
        yield dict(day=day, p=p, values=values, a=grid(q["510300"]["price"], 1000),
                   b=grid(q["510300"]["other"], 1000))


def evaluate(payload):
    page = PAGE.read_text(encoding="utf8")
    core = page.split("<script>\n", 1)[1].split("// End of pure calculations", 1)[0]
    result = subprocess.run(["node", "-e", core+"\n"+CHECK], input=json.dumps(payload), encoding="utf8",
                            capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr)
    return json.loads(result.stdout)


def confirm_archives(group, output):
    known = read("V293_archive.csv")
    assert len(group) == len(output) == 3
    for archive, r in zip(group, output, strict=True):
        assert not r.get("error")
        for side in SIDES:
            row = next(k for k in known if k["day"] == archive["day"] and k["side"] == side)
            assert r[side]["a"] == row["primary"].split() and r[side]["b"] == row["secondary"].split()
            assert r[side]["movable"] == bool(row["inside_pair"])
            assert r[side]["nearest"]["steps"] == int(row["distance"])
            assert r["fa"] == row["fund_primary"] and r["fb"] == row["fund_other"]
            assert r["steps"] == int(row["fund_steps"])
            assert r["diffs"] == int(row["stock_price_diffs"]) and r["flips"] == int(row["eligibility_diffs"])
        print(archive["day"], "archived pairs verified", r["diffs"])


def verify(plan, spans, stocks):
    assert len(plan["stocks"]) == len(spans) == len(stocks) == 105
    assert (plan["ref"], plan["down"], plan["up"]) == (4032, 3906, 4071)
    for r, item, limits in zip(stocks, plan["stocks"], spans, strict=True):
        ref = grid(r["previous_close"], 100)
        assert item == [r["code"], r["original_name"], int(r["dip"]), int(r["jump"]), ref]
        if limits[0] > limits[1]:
            assert not r["min_if_unchanged"] and not r["max_if_unchanged"]
        else:
            assert limits == [grid(r[k+"_if_unchanged"], 100) for k in ("min", "max")]
            assert good(limits[0], ref) and good(limits[1], ref)
            assert not good(limits[0]-1, ref) and not good(limits[1]+1, ref)


def validate_one(order, previous, test, observed):
    c = test[1]
    a = test[2]
    b = test[3]
    live = test[4]
    valid = lambda v: abs(v-previous[c])*1000 < 120*previous[c]
    if not valid(a) or not valid(b):
        assert observed.get("error")
        return None
    assert not observed.get("error")
    result = dict(case=test[0], code=c, a=a, b=b, volume=int(live))
    alt = [v for v in (a, b, previous[c], 301, 8999) if min(a, b) <= v <= max(a, b)]
    flags = {v: live and good(v, previous[c]) for v in alt}
    assert observed["flips"] == int(flags[a] != flags[b])
    for side in SIDES:
        r = observed[side]

        def select(value):
            return [x for x in order[side] if (flags[value] if x == c else 300 < previous[x] < 9000)][:5]

        assert r["a"] == select(a) and r["b"] == select(b)
        assert r["movable"] == any(select(v) != select(a) for v in alt)
        result[side+"_different"] = int(r["a"] != r["b"])
        result[side+"_inside"] = int(r["movable"])
        result[side+"_a"] = " ".join(r["a"])
        result[side+"_b"] = " ".join(r["b"])
        # Test every tied distance directly, including the adjacent unchanged price.
        reachable = []
        for x in order[side][:order[side].index(r["a"][-1])+1]:
            if x == c and not live:
                continue
            start = a if x == c else previous[x]
            ref = previous[x]
            for endpoint in {301, 8999, floor(ref*907/1000)+1, ceil(ref*1093/1000)-1}:
                for v in (endpoint-1, endpoint, endpoint+1):
                    if abs(v-ref)*1000 < ref*120 and good(v, ref) != good(start, ref):
                        reachable.append((abs(v-start), x, v))
        best = min(reachable)[0]
        ties = {(t["steps"], t["id"], t["price"]) for t in r["ties"]}
        assert ties == {k for k in reachable if k[0] == best}
    return result


def run():
    if not __debug__:
        raise RuntimeError("requires assertions")
    raw = (HERE/"V278_queue.csv").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(raw).hexdigest() == "191aee26641f046e9fd6dda908c3d2a67506f9015d29ba22f11f867095fd6cf9"
    stocks = read("V278_queue.csv")
    previous = {r["code"]: grid(r["previous_close"], 100) for r in stocks}
    order = {s: [r["code"] for r in sorted(stocks, key=lambda k: int(k[s]))] for s in SIDES}
    cases = list(trials(stocks))
    archive = list(earlier())
    fund = list(range(3500, 4601))
    output = evaluate(dict(trials=cases, archive=archive, fund=fund))
    verify(output["plan"], output["spans"], stocks)
    confirm_archives(archive, output["archive"])
    for v, info in zip(fund, output["modes"], strict=True):
        ratio = Fraction(v, 4032)
        if abs(ratio-1) >= Fraction(12, 100):
            assert info[0] == "invalid"
            continue
        side = "dip" if ratio < Fraction(4069, 4200) else "jump" if ratio > Fraction(162811, 161280) else "cash"
        distance = 3907-v if side == "dip" else v-4070 if side == "jump" else min(v-3906, 4071-v)
        assert info == [side, distance]
    records = [validate_one(order, previous, t, r) for t, r in zip(cases, output["runs"], strict=True)]
    assert all(records)
    for side in SIDES:
        base = [r["code"] for r in read("V292_priority.csv") if r["side"] == side and r["in_five"] == "1"]
        assert records[0][side+"_a"] == " ".join(base) and len(base) == 5
    out = ROOT/"v295"
    out.mkdir(exist_ok=True)
    with (out/"examples.csv").open("w", encoding="utf8", newline="") as f:
        table = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(records)
    print(len(fund), "ETF prices", len(records), "stock scenarios", len(archive), "archives")
    print("default", output["runs"][0]["dip"]["ties"], output["runs"][0]["jump"]["ties"])
    for key in ("lower", "upper", "both_out", "no_volume"):
        rows = [r for r in records if r["case"] == key]
        print(key, len(rows), [sum(r[s+field] for r in rows) for s in SIDES for field in ("_different", "_inside")])


if __name__ == "__main__":
    run()

# 离线诊断 python Stragety/Impulse/Impulse_v220_precheck.py。仅看两池排名，无交易，见V220.md。
# 2020年满20日预热后十点，成交额中位至少1亿、价3至90、量正、涨跌绝对值不足9.3%，
# 分别取高波动和滞后动量前五。年末各侧变动15股按进榜频次取五，核查后来44轮实际入选。
from collections import Counter
from itertools import combinations
from pathlib import Path
import pandas as pd
from formation_window_core import LAST,checked_market
from main_data import ROOT
from priority_core import rankings
from rank_union_core import formation
from selection_core import features_2020

OUT = ROOT/"v220"
SOURCES = ["turn7","blend"]
MODES = ("jump","dip")


def queues(m,i):
    assert i>=20 and m.days[i-20]>=pd.Timestamp("2020-01-01")
    before = slice(i-20,i)
    prior = dict(codes=m.codes,close=m.close[before],reference=m.reference[before],
                 turnover=m.amount.iloc[before].to_numpy())
    rated = rankings(prior)
    prices = m.bars[i,30,:,3]
    volume = m.bars[i,30,:,4]
    ok = (prices>3)&(prices<90)&(volume>0)&(abs(prices/m.reference[i]-1)<.093)
    valid = {code for code,yes in zip(m.codes,ok,strict=True) if yes}
    result = {key:[c for c in rated[key] if c in valid][:5] for key in MODES}
    assert all(len(set(names))==5 for names in result.values())
    return result


def order(codes,counts,amounts):
    assert len(codes)==len(set(codes)) and len(codes)>=5
    by_count = sorted(codes,key=lambda c:(-counts.get(c,0),c))
    by_amount = sorted(codes,key=lambda c:(-amounts[c],c))
    return by_count[:5],by_amount[:5]


def select(m,unique,amounts):
    prior = []
    counts = {mode:Counter() for mode in MODES}
    for i in range(20,len(m.days)):
        if m.days[i].year!=2020:
            break
        day = str(m.days[i].date())
        for mode,names in queues(m,i).items():
            counts[mode].update(names)
            prior.append(dict(pool=m.pool,day=day,mode=mode,picks=" ".join(names)))
    assert prior[-1]["day"]=="2020-12-31"
    total = counts["dip"]+counts["jump"]
    frequency,annual = order(unique,total,amounts)
    rows = [dict(pool=m.pool,code=c,appear=total[c],dip=counts["dip"][c],jump=counts["jump"][c],
                 turnover=amounts[c],frequency=c in frequency,annual=c in annual) for c in sorted(unique)]
    return rows,prior


def attribute(m,k,unique,chosen):
    day = k.day
    pool = m.pool
    names = queues(m,m.days.get_loc(day))[k.mode]
    assert names==k.picks.split() and "2021-01-06"<=day<=LAST
    picks = chosen[pool]
    special = set(names)&unique[pool]
    freq = special&picks["frequency"]
    annual = special&picks["annual"]
    return dict(pool=pool,day=day,mode=k.mode,picks=k.picks,unique=" ".join(sorted(special)),
                seats=len(special),frequency=len(freq),annual=len(annual),
                early=day<"2024-01-01")


def validate(sides,unique):
    a,b = [sides[p].set_index("day") for p in SOURCES]
    assert len(a)==44 and a.index.equals(b.index) and a["mode"].equals(b["mode"])
    rows = []
    for day in a.index:
        old = set(a.at[day,"picks"].split())
        new = set(b.at[day,"picks"].split())
        lost = old-new
        added = new-old
        demoted = lost-unique["turn7"]
        promoted = added-unique["blend"]
        assert len(lost)==len(added) and not (demoted and promoted)
        assert len(lost)==max(a.at[day,"seats"],b.at[day,"seats"])
        rows.append(dict(day=day,mode=a.at[day,"mode"],changes=len(lost),
                         demoted=" ".join(sorted(demoted)),promoted=" ".join(sorted(promoted)),
                         down=len(demoted),up=len(promoted)))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    ranked,lists = formation()
    lock = Path(__file__).with_name("V219_pools.csv")
    pd.testing.assert_frame_equal(lists,pd.read_csv(lock,dtype=str))
    amounts = features_2020().turnover.to_dict()
    common = set(lists.turn7)&set(lists.blend)
    assert len(common)==90
    unique = {p:set(lists[p])-common for p in SOURCES}
    markets = {}
    prior = []
    selections = []
    for p in SOURCES:
        (OUT/p).mkdir(exist_ok=True,parents=True)
        markets[p] = checked_market(p,OUT,sorted(lists[p]))[0]
        choices,history = select(markets[p],unique[p],amounts)
        prior.extend(history)
        selections.extend(choices)
    pd.DataFrame(prior).to_csv(OUT/"prior.csv",index=False)
    fixed = pd.DataFrame(selections)
    fixed.to_csv(OUT/"preselected.csv",index=False)
    chosen = {p:{k:set(fixed.loc[(fixed.pool==p)&fixed[k],"code"]) for k in ("frequency","annual")} for p in SOURCES}
    data = pd.read_csv(ROOT/"v219/coverage.csv",keep_default_na=False)
    sides = {}
    for p in SOURCES:
        sides[p] = pd.DataFrame([attribute(markets[p],k,unique,chosen)
                                 for k in data[data.pool==p].itertuples()])
    shifts = validate(sides,unique)
    assert shifts.changes.sum()==49
    shifts.to_csv(OUT/"changes.csv",index=False)
    events = pd.concat(sides.values(),ignore_index=True)
    events.to_csv(OUT/"events.csv",index=False)
    fixed["actual"] = [sum(row.code in s.split() for s in sides[row.pool]["unique"]) for row in fixed.itertuples()]
    assert fixed.actual.sum()==events.seats.sum()
    fixed.to_csv(OUT/"audit.csv",index=False)
    # Retrospective breadth diagnostic, after all primary comparisons.
    distributions = []
    for name,group in fixed.groupby("pool"):
        totals = Counter(sum(values) for values in combinations(group.actual,5))
        assert sum(totals.values())==3003
        for total,count in sorted(totals.items()):
            distributions.append(dict(pool=name,seats=total,count=count))
    pd.DataFrame(distributions).to_csv(OUT/"alternatives.csv",index=False)
    for col in ("mode","early"):
        print(events.groupby(["pool",col])[["seats","frequency","annual"]].sum())
    print(shifts[["changes","down","up"]].sum())

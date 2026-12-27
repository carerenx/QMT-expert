# 离线诊断 python Stragety/Impulse/Impulse_v221_lead.py。无交易，见V221.md。
# T−11收盘按已知10个收益的波动和复合动量分别排完整105股。各侧15只变动股中取两榜较好名次最前五。
# 仅查哪几只可能影响十点五席，不使用未来成交额、当日价格、方向或实际信号预排。
from pathlib import Path
import pandas as pd
from formation_window_core import checked_market
from lead_order_core import lists
from main_data import ROOT
from rank_union_core import formation

OUT = ROOT/"v221"
POOLS = ("turn7","blend")
LEAD = 11


def shortlist(ranks,candidates):
    a = ranks["dip"]
    b = ranks["jump"]
    assert len(set(a))==len(a)==len(b) and set(a)==set(b) and set(candidates)<=set(a)
    assert len(candidates)==len(set(candidates))>=5
    def key(code):
        x = a.index(code)
        y = b.index(code)
        return min(x,y),x+y,code
    return sorted(candidates,key=key)[:5]


def schedule(m,unique):
    for i in range(19,len(m.days)-LEAD):
        day = str(m.days[i].date())
        if day<"2020-12-31":
            continue
        seen = slice(i-19,i+1)
        ranks = lists(m.codes,m.close[seen],m.reference[seen],LEAD)
        chosen = shortlist(ranks,unique)
        yield dict(pool=m.pool,asof=day,day=str(m.days[i+LEAD].date()),watch=" ".join(chosen))


def score(windows,events):
    assert not windows.duplicated(["day","pool"]).any()
    assert not events.duplicated(["day","pool"]).any()
    first = windows.day.min()
    planned = events[events.day>=first]
    rows = planned.merge(windows,on=["day","pool"],validate="one_to_one")
    assert len(rows)==len(planned) and (rows["asof"]<rows.day).all()
    assert rows["asof"].min()>="2020-12-31"
    results = []
    for r in rows.itertuples():
        actual = set(r.unique.split())
        picked = set(r.watch.split())
        assert len(picked)==5 and len(actual)==r.seats
        hits = actual&picked
        results.append(dict(hit=len(hits),miss=" ".join(sorted(actual-picked)),wrong=5-len(hits),
                            empty=not actual,full=bool(actual) and actual<=picked))
    return rows.join(pd.DataFrame(results))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    locked = pd.read_csv(Path(__file__).with_name("V219_pools.csv"),dtype=str)
    pd.testing.assert_frame_equal(formation()[1],locked)
    common = set(locked.turn7)&set(locked.blend)
    assert len(common)==90
    rows = []
    for p in POOLS:
        (OUT/p).mkdir(exist_ok=True,parents=True)
        m = checked_market(p,OUT,sorted(locked[p]))[0]
        rows.extend(schedule(m,set(locked[p])-common))
    windows = pd.DataFrame(rows)
    assert windows.groupby("day").pool.nunique().eq(2).all()
    windows.to_csv(OUT/"watch.csv",index=False)
    events = pd.read_csv(ROOT/"v220/events.csv",keep_default_na=False)
    assert len(events)==88
    result = score(windows,events)
    assert result.groupby("day").pool.nunique().eq(2).all()
    result.to_csv(OUT/"check.csv",index=False)
    stats = result.groupby("day")[["hit","seats","wrong","frequency","annual"]].sum()
    stats["active"] = stats.seats>0
    stats["complete"] = stats.active&(stats.hit==stats.seats)
    stats.to_csv(OUT/"dates.csv")
    print(windows["asof"].min(),windows.day.min(),len(stats),stats.sum().to_dict())
    for col in ("mode","early"):
        print(result.groupby(["pool",col])[["seats","hit","frequency","annual","empty","full","wrong"]].sum())

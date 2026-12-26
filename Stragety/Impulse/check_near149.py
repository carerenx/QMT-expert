# 离线复核 python Stragety/Impulse/check_near149.py。重建每组微调账户并定位首次股数变化，见 V149.md。
from itertools import product
import pandas as pd
from main_data import ROOT
from selection_core import market_cache,assemble_pool
from restart_audit_core import audit_case

OUT = ROOT/"v149"


def differences(a,b):
    left = a.groupby(["date","code"]).qty.sum()
    right = b.groupby(["date","code"]).qty.sum()
    both = pd.concat([left,right],axis=1,keys=["base","near"]).fillna(0).sort_index()
    return both[both.base!=both.near]


def timing_gap(a,b,calendar):
    def cost(fills):
        use = fills.qty*fills.price+fills.fee
        return use.groupby(fills.date).sum().reindex(calendar,fill_value=0.)
    return (cost(a)-cost(b)).cumsum()


def pair(root,k,x,center,signals):
    path = root/str(x.start)/str(x.capital)/x.arm/k/x.key
    base = ROOT/"v148"
    if root.name=="latest":
        base = base/"latest"
    source = base/str(x.start)/str(center.capital)/x.arm/k/x.key
    a = pd.read_csv(source/"fills.csv",dtype={"code":str})
    b = pd.read_csv(path/"fills.csv",dtype={"code":str})
    old = pd.read_csv(source/"daily.csv",index_col="day")
    new = pd.read_csv(path/"daily.csv",index_col="day")
    assert old.index.equals(new.index)
    change = differences(a,b)
    info = dict(first="",event="",mode="",code="",before=0,after=0,changed=not change.empty)
    if len(change):
        day,code = change.index[0]
        previous = signals[(signals.day<=day)&(signals.day>=x.first_event)].iloc[-1]
        info.update(first=day,code=code,before=int(change.base.iloc[0]),after=int(change.near.iloc[0]),
                    mode=previous["mode"],event=previous.day)
        assert code in previous.picks.split() and info["before"]>=0 and info["after"]>=0
    before = old.index<(info["first"] or "9999")
    timing = timing_gap(a,b,old.index)[before]
    residual = new.nav[before]-old.nav[before]-(x.capital-center.capital)-timing
    assert residual.abs().lt(1e-5).all()
    info["prior_cost_change"] = float(timing.iloc[-1]) if len(timing) else 0.
    info["prior_path_change"] = bool(timing.abs().gt(1e-5).any())
    info.update(pool=k,arm=x.arm,start=x.start,capital=x.capital,center=center.capital,
                reference=center.gain,gain=x.gain,gap=x.gain-center.gain,dd=x.dd,ddgap=x.dd-center.dd,
                flip=x.gain*center.gain<0,empty=x.empty,lost=x.lost)
    return info


def inspect(root,cache,days,pools):
    current = pd.read_csv(root/"results.csv")
    source = ROOT/"v148"
    if root.name=="latest":
        source = source/"latest"
    assert pools.equals(pd.read_csv(root/"members.csv",dtype=str))
    assert pd.read_csv(root/"audit.csv").equals(pd.read_csv(source/"audit.csv"))
    ref = pd.read_csv(source/"results.csv")
    centers = ref[ref.capital.isin([30000,100000])].set_index(["pool","start","arm","capital"],drop=False)
    assert centers.index.is_unique
    starts = ref.start.unique()
    grid = set(product(pools,starts,["full","half","lots"],[29700,30300,99000,101000]))
    assert len(current)==len(grid) and set(zip(current.pool,current.start,current.arm,current.capital))==grid
    assert len(current)==(36 if root.name=="latest" else 684)
    result = []
    for k in pools:
        m = assemble_pool(k,pools[k].tolist(),cache,days)
        signals = pd.read_csv(ROOT/"v147"/(k+"_signals.csv"))
        for x in current[current.pool==k].itertuples():
            amount = 30000 if x.capital<50000 else 100000
            center = centers.loc[(k,x.start,x.arm,amount)]
            assert x.stress and x.key==center.key=="1_long" and x.first_event==center.first_event
            low,events = audit_case(m,root,x,signals,compare=False)
            row = pair(root,k,x,center,signals)
            row["min_cash"] = low
            result.append(row)
        del m
    details = pd.DataFrame(result)
    details.to_csv(root/"pairs.csv",index=False)
    grouped = details.assign(delta=details.gap.abs(),risk=details.ddgap.abs()).groupby(["pool","arm","start","center"])
    assert grouped.size().eq(2).all()
    summary = grouped.agg(delta=("delta","max"),risk=("risk","max"),flip=("flip","any"),changed=("changed","any"))
    summary.to_csv(root/"sensitivity.csv")
    print(root.name,len(current),current.attempts.sum(),current.executions.sum(),details.min_cash.min(),flush=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    lists = pd.read_csv(ROOT/"v148/members.csv",dtype=str)
    cache,days = market_cache(set(lists.values.flatten()),OUT)
    inspect(OUT,cache,days,lists)
    inspect(OUT/"latest",cache,days,lists)

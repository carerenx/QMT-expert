# 离线复核 python Stragety/Impulse/exposure131.py。按成交重建非目标仓位，见 V131.md。
from math import floor
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock


def exposure(m,version,key,targets):
    path = ROOT/version/m.pool/key
    daily = pd.read_csv(path/"daily.csv",index_col="day")
    assert daily.index.equals(targets.index)
    orders = pd.read_csv(path/"orders.csv",dtype={"code":str})
    trades = {day:list(g.itertuples()) for day,g in orders.groupby("date")}
    indices = {c:j for j,c in enumerate(m.codes)}
    pos = {}
    weights = []
    for day,row in daily.iterrows():
        i = m.days.get_loc(day)
        pos = {c:floor(n*m.split[i,indices[c]]+1e-8) for c,n in pos.items()}
        for x in trades.pop(day,[]):
            pos[x.code] = pos.get(x.code,0)+x.qty
            assert pos[x.code]>=0
            if not pos[x.code]:
                del pos[x.code]
        values = {c:n*m.close[i,indices[c]] for c,n in pos.items()}
        assert abs(sum(values.values())+row.cash+row.due-row.nav)<1e-5
        old = set(pos)-set(targets.loc[day])
        assert len(old)==row.stranded
        weights.append(sum(values[c] for c in sorted(old))/row.nav)
    assert not trades
    return pd.Series(weights,index=daily.index)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    rows = []
    for label in "ABCDEF":
        m = market(label)
        targets = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
        assert list(targets.index)==list(m.days[m.days.year>=2021].strftime("%Y-%m-%d"))
        for version in ("v130","v131"):
            for stress in (False,True):
                for policy in ("base","cancel","detail","long"):
                    key = f"{int(stress)}_{policy}"
                    w = exposure(m,version,key,targets)
                    rows.append(dict(pool=label,version=version,stress=stress,policy=policy,days=int((w>0).sum()),
                                     total=w.sum(),peak=w.max(),peak_date=w.idxmax(),over20=int((w>.20).sum())))
        print(label,flush=True)
    table = pd.DataFrame(rows)
    table.to_csv(ROOT/"v131/exposure.csv",index=False)
    print(table.groupby(["stress","policy","version"]).agg(dict(days="sum",total="sum",peak="max",over20="sum")))

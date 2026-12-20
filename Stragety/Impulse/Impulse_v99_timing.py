# 离线诊断 python Stragety/Impulse/Impulse_v99_timing.py。无交易入口，见 V99.md。
# 固定V81，10点ETF十日跌超4%选高波动五股12日，三日涨超2.5%选滞后动量五股3日。
# 价3至90元、涨跌绝对值低于9.3%、有量、20日成交额中位至少1亿。邻分钟扰动仅测敏感性。
import pandas as pd
from breadth_core import market
from main_data import ROOT
from observation_core import VERSION, observe, require
from validation_core import check_lock

OUT = ROOT/"v99"


def run(label):
    m = market(label)
    dates = m.days.strftime("%Y-%m-%d").tolist()
    require(dates[0]>="2020-01-01" and dates[-1]=="2026-08-06","range")
    expected = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",dtype=str,index_col=0)
    variants = [(30,"base")]+[(j,k) for j in (29,31) for k in ("all","etf","stocks")]
    states = {v:dict(codes=m.codes,date=dates[20],mode="cash",targets=[],remaining=0,version=VERSION)
              for v in variants}
    print(label, [dates[i] for i in range(21,len(dates)) if min(m.bars[i,29,0,4],m.bars[i,31,0,4])<=0],flush=True)
    amount = m.amount.to_numpy()
    rows = []
    for i in range(21,len(dates)):
        day = dates[i]
        prior = dict(dates=dates[i-20:i],codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],
                     turnover=amount[i-20:i])
        stamp = day+"T10:00:00+08:00"
        before = states[30,"base"]
        for j,kind in variants:
            # Synthetic stress on the value fields only. No trading or forward data.
            bars = m.bars[i,30].copy()
            subset = slice(1,None) if kind=="stocks" else slice(0,1) if kind=="etf" else slice(None)
            bars[subset,3] = m.bars[i,j,subset,3]
            quote = dict(time=stamp,codes=m.codes,complete=True,bar_times=[stamp]*len(m.codes),
                         close=bars[:,3],reference=m.reference[i],volume=bars[:,4])
            args = dict(codes=m.codes,sessions=dates[i-20:i+1],prior=prior,quote=quote)
            previous = states[j,kind]
            current = observe(**args,state=previous)["state"]
            states[j,kind] = current
            if day<"2021-01-01":
                continue
            if kind=="base":
                require(current["targets"]==[x for x in expected.loc[day] if x!="cash"],"baseline")
                continue
            base = states[30,"base"]
            direct = current if before==previous else observe(**args,state=before)["state"]
            changed = current["targets"]!=base["targets"]
            immediate = direct["targets"]!=base["targets"]
            rows.append(dict(pool=label,day=day,minute=j,part=kind,immediate=immediate,changed=changed,
                             carry=changed and not immediate,mode_change=current["mode"]!=base["mode"],
                             immediate_mode=direct["mode"]!=base["mode"],timer=current["remaining"]!=base["remaining"],
                             base=" ".join(base["targets"]),alternative=" ".join(current["targets"])))
    require(len(rows)==1355*6,"calendar")
    return pd.DataFrame(rows)


if __name__=="__main__":
    require(check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3","version")
    OUT.mkdir(exist_ok=True)
    table = pd.concat([run(c) for c in "ABCDEF"],ignore_index=True)
    table.to_csv(OUT/"detail.csv",index=False)
    keys = ["pool","minute","part"]
    summary = table.groupby(keys)[["immediate","changed","carry","mode_change","immediate_mode","timer"]].sum()
    summary["longest"] = table.groupby(keys).changed.apply(lambda x:int(x.groupby((~x).cumsum()).sum().max()))
    summary.to_csv(OUT/"summary.csv")
    print(summary.loc["A"])
    print(summary.groupby(["minute","part"]).sum())

# 离线分钟检查 python Stragety/Impulse/Impulse_v133_carry.py。无实盘入口，见 V133.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# V132两种卖出窗口。保留原目标时单股新买预算最多为现金和续持市值的25%，空仓首买不变。
from math import floor
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from delayed_core import run,DELAYS
from exit_core import separate,audit

OUT = ROOT/"v133"
CAP = .25


def measure(m,path,plans,policy):
    daily = pd.read_csv(path/"daily.csv",parse_dates=["day"],index_col="day")
    orders = pd.read_csv(path/"orders.csv",dtype={"code":str},parse_dates=["date"])
    assert daily.index.equals(plans.index)
    audit(orders,policy)
    trades = {d:list(g.itertuples()) for d,g in orders.groupby("date")}
    idx = {c:i for i,c in enumerate(m.codes)}
    pos = {}
    weights = []
    old = []
    for d,row in daily.iterrows():
        i = m.days.get_loc(d)
        pos = {c:floor(n*m.split[i,idx[c]]+1e-8) for c,n in pos.items()}
        for x in trades.pop(d,[]):
            pos[x.code] = pos.get(x.code,0)+x.qty
            assert pos[x.code]>=0
            if pos[x.code]==0:
                del pos[x.code]
        values = {c:n*m.close[i,idx[c]] for c,n in pos.items()}
        assert abs(sum(values.values())+row.cash+row.due-row.nav)<1e-5
        residual = set(pos)-set(plans.loc[d])
        assert len(residual)==row.stranded
        old.append(sum(values[c] for c in sorted(residual))/row.nav)
        weights.append(max(values.values(),default=0.)/row.nav)
    assert not trades
    weight = pd.Series(weights,index=daily.index)
    return dict(peak=weight.max(),peak_day=weight.idxmax(),days=int((weight>.30).sum()),
                old_peak=max(old),miss=int((daily.missing>0).sum()),fees=orders.fee.sum(),
                absent=int(daily.missing.sum()),turnover=(orders.qty.abs()*orders.price).sum())


def inspect(m,plans,source,mode):
    folder = OUT/mode
    extend = lambda targets: mode=="all" or not targets
    row = run(m,source.stress,source.policy,plans,folder,separate,extend,CAP)
    key = row["key"]
    assert key==source.key
    src = ROOT/"v132"/mode/m.pool/key
    dst = folder/m.pool/key
    old = measure(m,src,plans,source.policy)
    new = measure(m,dst,plans,source.policy)
    assert abs(old["old_peak"]-source.peak)<1e-9
    assert abs(new["peak"]-row.pop("single_peak"))<1e-9 and new["days"]==row.pop("over30")
    old.update(cagr=source.cagr,dd=source.dd,stranded=source.stranded,attempts=source.attempts)
    row.update({"base_"+k:v for k,v in old.items()})
    row.update(new)
    row.update(mode=mode,relative=row["final"]/source.final-1)
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    base = pd.read_csv(ROOT/"v132/results.csv")
    assert len(base)==96 and not base.duplicated(["pool","mode","key"]).any()
    rows = []
    for label in "CADEFB":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021])
        for x in base[base.pool==label].itertuples():
            assert x.policy in DELAYS and x.mode in ("empty","all")
            rows.append(inspect(m,plans,x,x.mode))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)

# 离线压力验证 python Stragety/Impulse/Impulse_v199_skip.py。无实盘入口，见V199.md。
# 10点510300十日跌超4%优先高波动五股持12日，三日涨超2.5%滞后动量五股持3日。3至90元、
# 有量、涨跌绝对值低于9.3%、20日成交额中位至少1亿元。急跌半预算三日确认第四日追加。
# 仅模拟2024-09-13整轮信号错过，下一轮继续原规则。新买限25%，纯退出最长60分钟，按上市日可卖。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
from capital_core import POOLS
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from omission_core import CASH,load
from paper_session_core import generate

OUT = ROOT/"v199"
EVENT = "2024-09-13"
END = "2024-10-11"


def scenario(inputs):
    origin,_,rounds = inputs.experiment
    goals = origin.copy()
    goals.index = goals.index.strftime("%Y-%m-%d")
    plan = {d:dict(mode="cash",targets=[],event=None) for d in goals.index}
    other = []
    for day,mode,i,n,hold in rounds:
        if day==EVENT:
            assert n==hold==12 and mode=="dip" and goals.index[i+n-1]=="2024-10-09"
            goals.iloc[i:i+n] = "cash"
            continue
        other.append(day)
        picks = inputs.ranking[day][:5]
        for d in goals.index[i:i+n]:
            assert not plan[d]["targets"] and goals.loc[d].tolist()==picks
            plan[d] = dict(mode=mode,targets=picks,event=day)
    assert len(other)==59 and goals.loc[EVENT:END].eq("cash").all().all()
    return goals,plan,min(d for d in other if d>EVENT)


def audit(dest,ref,resume):
    previous = pd.read_csv(ref/"daily.csv",index_col="day")
    today = pd.read_csv(dest/"daily.csv",index_col="day")
    assert previous.index.equals(today.index) and len(today)==1355
    assert previous.loc["2024-09-12",["targets","stranded","due"]].eq(0).all()
    first = previous.at["2024-09-12","cash"]
    skipped = today[(today.index>=EVENT)&(today.index<resume)]
    assert skipped[["targets","stranded","due"]].eq(0).all().all()
    assert (skipped.nav-first).abs().max()<1e-5 and (skipped.cash-first).abs().max()<1e-5
    for f in ("daily.csv","orders.csv","fills.csv","minutes.csv"):
        col = "day" if f in ("daily.csv","minutes.csv") else "date"
        old = pd.read_csv(ref/f,dtype={"code":str})
        new = pd.read_csv(dest/f,dtype={"code":str})
        pd.testing.assert_frame_equal(old[old[col]<EVENT],new[new[col]<EVENT],rtol=0,atol=1e-7,check_dtype=False)
        if f=="minutes.csv":
            cols = ["day","positive","decide","exposure"]
            pd.testing.assert_frame_equal(old.loc[old.day>=resume,cols],new.loc[new.day>=resume,cols])
            assert old.positive.sum()==new.positive.sum()+1 and new.decide.sum()==22
        if col=="date":
            assert not ((new.date>=EVENT)&(new.date<resume)).any()
            assert new.loc[new.date>=resume,"date"].iloc[0]==resume
    return previous


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    goals,plan,resume = scenario(inputs)
    old = pd.read_csv(ROOT/"v198/summary.csv").set_index(["pool","rule","variant"])
    phases = pd.read_csv(ROOT/"v198/phases.csv").set_index(["pool","rule","variant"])
    rows = []
    for rule in ("strict","sell"):
        keys = (pool,rule,"full")
        item = old.loc[keys]
        phase = phases.loc[keys]
        assert phase.best_start==EVENT and phase.best_end==END and item.cutoff=="2026-07-28"
        ref = ROOT/"v195"/pool/"full"/rule
        dest = OUT/pool/rule
        dest.mkdir(exist_ok=True,parents=True)
        with TemporaryDirectory(dir=dest) as tmp:
            tables,counts = generate(Path(tmp)/"account.db",m,plan,"limited",capital=CASH,flat_rule=rule,
                                     verified_listings=True)
        for name,frame in tables.items():
            frame.to_csv(dest/(name+".csv"),index=False)
        counts.to_csv(dest/"minutes.csv",index=False)
        base = audit(dest,ref,resume)
        arrays,ledger = account_window(pool,inputs.cache,inputs.marks,m.days,inputs.grid,dest,goals,CASH)
        daily = tables["daily"].set_index("day")
        nav = np.r_[CASH,arrays["nav"]]
        np.testing.assert_allclose(daily.nav,nav[241::241],rtol=0,atol=1e-6)
        cash_days = (daily.targets==0)&(daily.stranded==0)&(daily.due==0)
        assert cash_days.at[item.cutoff]
        cut = daily.index.get_loc(item.cutoff)+1
        end = daily.at[item.cutoff,"cash"]
        assert abs(end-daily.at[item.cutoff,"nav"])<1e-5
        assert abs(daily.at[phase.early_last,"cash"]-phase.early_cash)<1e-5
        first = m.days[m.days.get_loc(goals.index[0])-1]
        years = (pd.Timestamp(item.cutoff)-first).days/365.25
        simple = CASH*(1+item.omit_best)
        actual = (end/CASH)**(1/years)-1
        fills = tables["fills"]
        full = pd.read_csv(ref/"fills.csv")
        removed = base.at[END,"cash"]-base.at["2024-09-12","cash"]
        assert abs(simple-item.cash/(1+removed/base.at["2024-09-12","cash"]))<1e-5
        rows.append(dict(pool=pool,rule=rule,resume=resume,base=item.cash,annual_base=item.annual,
                         simple=simple,annual_simple=item.annual_omit,cash=end,annual=actual,
                         error=end-simple,missed=removed,later_change=end-item.cash+removed,
                         later=end/phase.early_cash-1,base_dd=item.closed_dd,
                         minute_dd=drawdown(nav[:cut*241+1])[3],full_dd=drawdown(nav)[3],
                         final=nav[-1],old_final=item.final,orders=len(tables["orders"]),fills=len(fills),
                         fees=fills.fee.sum(),old_fees=full.fee.sum(),gross=sum(fills.qty.abs()*fills.price),
                         missing=daily.missing.sum(),old_missing=base.missing.sum(),stranded=daily.stranded.sum()))
        print(pool,rule,resume,round(end,2),round(end-simple,2),flush=True)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        data = pd.DataFrame([r for group in workers.map(run,POOLS) for r in group])
    assert len(data)==10 and data.resume.nunique()==1
    data.to_csv(OUT/"summary.csv",index=False)

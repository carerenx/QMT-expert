# 离线验证 python Stragety/Impulse/Impulse_v197_nightly.py。见V197.md，无实盘入口。
# 周前五日两榜前十并集，每晚按最新20日历史和成交额中位至少1亿元的两榜前十周内累加。
# 在表内按全池10点顺序递补五股。3至90元、有量、涨跌绝对值低于9.3%。510300十日跌超4%
# 优先高波动12日，急跌半预算三日确认才追加。三日涨超2.5%取滞后动量3日。普通新买限25%，
# 纯退出最多60分钟，新增股份按实施公告上市日限制。两套压力撮合，核对首个替换前路径。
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

OUT = ROOT/"v197"


def plan(inputs):
    m = inputs.market
    lists = pd.read_csv(ROOT/"v196/daily.csv",keep_default_na=False)
    nightly = lists[lists.pool==m.pool].set_index("day")
    checks = pd.read_csv(ROOT/"v196/events.csv",keep_default_na=False)
    checks = checks[(checks.pool==m.pool)&(checks.method=="plus10")].set_index("day")
    original,_,rounds = inputs.experiment
    goals = original.copy()
    goals.index = goals.index.strftime("%Y-%m-%d")
    assert goals.index.equals(nightly.index)
    calendar = {d:dict(mode="cash",targets=[],event=None) for d in goals.index}
    details = []
    for d,mode,i,n,hold in rounds:
        assert nightly.at[d,"asof"]==str(m.days[m.days.get_loc(d)-1].date())
        watch = set(nightly.at[d,"list10"].split())
        order = inputs.ranking[d]
        actual = [c for c in order if c in watch]
        assert len(actual)>=5 and goals.iloc[i:i+n].values.tolist()==[order[:5]]*n
        picks = actual[:5]
        lost = [c for c in order[:5] if c not in picks]
        added = [c for c in picks if c not in order[:5]]
        assert len(lost)==len(added) and lost==checks.at[d,"missing"].split()
        goals.iloc[i:i+n] = [picks]*n
        for day in goals.index[i:i+n]:
            assert not calendar[day]["targets"]
            calendar[day] = dict(mode=mode,targets=picks,event=d)
        details.append(dict(pool=m.pool,day=d,mode=mode,asof=nightly.at[d,"asof"],eligible=len(actual),
                            lost=" ".join(lost),added=" ".join(added),picks=" ".join(picks),end=goals.index[i+n-1]))
    return calendar,goals,details


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    calendar,goals,details = plan(inputs)
    first = next(e["day"] for e in details if e["lost"])
    rows = []
    for rule in ("strict","sell"):
        dest = OUT/pool/rule
        dest.mkdir(exist_ok=True,parents=True)
        with TemporaryDirectory(dir=dest) as tmp:
            tables,counts = generate(Path(tmp)/"account.db",m,calendar,"limited",capital=CASH,
                                     flat_rule=rule,verified_listings=True)
        ref = ROOT/"v195"/pool/"full"/rule
        for name,frame in tables.items():
            f = name+".csv"
            frame.to_csv(dest/f,index=False)
            column = "day" if name=="daily" else "date"
            def early(path):
                df = pd.read_csv(path/f,dtype={"code":str})
                return df[df[column]<first]
            pd.testing.assert_frame_equal(early(dest),early(ref),rtol=0,atol=1e-7,check_dtype=False)
        counts.to_csv(dest/"minutes.csv",index=False)
        other = pd.read_csv(ref/"minutes.csv")
        for col in ("decide","positive","exposure"):
            assert counts[col].tolist()==other[col].tolist()
        arrays,ledger = account_window(pool,inputs.cache,inputs.marks,m.days,inputs.grid,dest,goals,CASH)
        nav = np.r_[CASH,arrays["nav"]]
        daily = tables["daily"]
        transactions = tables["fills"]
        np.testing.assert_allclose(nav[241::241],daily.nav,rtol=0,atol=1e-6)
        years = (m.days[-1]-m.days[m.days.get_loc(goals.index[0])-1]).days/365.25
        middle = ledger.close.iloc[int((goals.index<"2024").sum())-1]
        rows.append(dict(pool=pool,rule=rule,first=first,nav=nav[-1],annual=(nav[-1]/CASH)**(1/years)-1,
                         minute_dd=drawdown(nav)[3],close_dd=drawdown(np.r_[CASH,ledger.close])[3],
                         largest=(arrays["largest"]/arrays["nav"]).max(),before=middle/CASH-1,after=nav[-1]/middle-1,
                         missing=daily.missing.sum(),stranded=daily.stranded.sum(),blocked=daily.blocked.sum(),
                         orders=len(tables["orders"]),fills=len(transactions),fees=transactions.fee.sum(),
                         gross=(transactions.qty.abs()*transactions.price).sum()))
        print(pool,rule,first,round(nav[-1],2),flush=True)
    return rows,details


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        cases = list(workers.map(run,POOLS))
    targets = pd.DataFrame([e for _,group in cases for e in group])
    assert len(targets)==300 and targets.lost.str.split().str.len().sum()==8
    targets.to_csv(OUT/"targets.csv",index=False)
    results = pd.DataFrame([r for group,_ in cases for r in group]).set_index(["pool","rule"])
    comparisons = pd.read_csv(ROOT/"v195/summary.csv").set_index(["pool","rule","variant"])
    for k in ("full","week"):
        against = comparisons.xs(k,level=2)
        for key in ("nav","minute_dd","before","after","fees","gross","missing"):
            results[k+"_"+key] = results[key]-against[key]
    results.to_csv(OUT/"summary.csv")

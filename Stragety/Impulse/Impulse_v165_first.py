# 离线分钟检查 python Stragety/Impulse/Impulse_v165_first.py。无实盘入口，见 V165.md。
# 每次触发都从现金开始，10点十日跌超4%优先取高波动五股12日，三日涨超2.5%选滞后动量五股3日。
# 价格3至90元、有量、绝对涨跌低于9.3%、前20日成交额中位至少1亿。持有期末按市值计，不强平。
# 单股普通新买限25%。急跌先用半预算，第3日收盘宽基较首日10点转正则第4日按差额追加。
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from first_budget_core import snapshot
from fixed_pool_core import decisions
from intraday_risk_core import account_window,drawdown
from main_data import ROOT,times
from recovery_core import budgets
from restart_core import case
from selection_core import calendar,market_cache,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v165"
POOLS = ["original","combined","turn7","E","F"]


def first(path,day,codes,details):
    trades = pd.read_csv(path/"fills.csv",dtype={"code":str})
    orders = pd.read_csv(path/"orders.csv",dtype={"code":str})
    requests = orders.loc[orders.date==day]
    same = trades.loc[trades.date==day]
    assert trades.qty.gt(0).all() and set(trades.code)<=set(codes) and orders.side.eq(1).all()
    for c,info in zip(codes,details):
        sent = requests.loc[requests.code==c]
        done = same.loc[same.code==c]
        assert sent.minute.eq(41).any()==info["ready"]
        cost = (done.qty*done.price+done.fee).sum()
        assert cost<=info["allowed"]+1e-5
        if len(done):
            cause = "filled"
        elif len(sent):
            cause = "unfilled"
        elif info["volume"]>0 and not info["affordable"]:
            cause = "budget"
        else:
            cause = "no_order"
        info.update(code=c,sent=len(sent),shares=int(done.qty.sum()),cost=cost,cause=cause)
    return int(same.code.nunique()),int(trades.code.nunique())


def run(pool):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    directory = OUT/pool
    directory.mkdir(exist_ok=True,parents=True)
    codes = pd.read_csv(ROOT/"v157/members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(codes),directory,marks)
    assert len(days)==1437 and set(cache)==set(codes)|{"510300"}==set(marks)
    m = assemble_pool(pool,codes,cache,days)
    clock = times(calendar())[-len(days)*241:].to_numpy().reshape(-1,241)
    plans,signals = decisions(m)
    arms,events = budgets(m,plans,signals)
    limits,adds = arms["confirmed"]
    assert len(events)==23 and len(adds)==11
    results = []
    items = []
    for event in signals.itertuples():
        hold = 12 if event.mode=="dip" else 3
        i = days.get_loc(event.day)
        selected = plans.loc[event.day:].iloc[:hold]
        n = len(selected)
        names = event.picks.split()
        cols = [m.codes.index(c) for c in names]
        assert selected.values.tolist()==[names]*n
        rounds = [(event.day,event.mode,0,n,hold)]
        refill = adds.intersection(selected.index)
        assert not refill or (event.mode=="dip" and refill=={days[i+3]})
        targets = selected.copy()
        targets.index = targets.index.strftime("%Y-%m-%d")
        for capital in (10000,30000,50000,100000):
            tag = dict(pool=pool,day=event.day,mode=event.mode,capital=capital)
            stats,details = snapshot(m.bars[i,39,cols],m.reference[i,cols],limits[days[i]],capital)
            row = case(m,(selected,limits,rounds),OUT,event.day,capital,"confirmed",add_days=refill,entry_cap=.25)
            path = OUT/event.day/str(capital)/"confirmed"/pool/row["key"]
            held,ever = first(path,event.day,names,details)
            items.extend(dict(**tag,**x) for x in details)
            arrays,ledger = account_window(pool,cache,marks,days,clock[i:i+n],path,targets,capital)
            depth = drawdown(np.r_[capital,arrays["nav"]])[3]
            equity = ledger.close.iloc[0]
            assert abs(ledger.close.iloc[-1]-row["final"])<1e-5
            first_weight = 1.-arrays["cash"][240]/equity
            assert held<=ever<=5 and row["lost"]>=5-held
            assert int(row["empty"])==int(n==hold and not ever)
            row.pop("cagr")  # One signal only. Do not annualize an individual holding period.
            row.update(tag)
            row.update(stats)
            row.update(held=held,ever=ever,initial=first_weight,minute_dd=depth,refill=int(bool(refill)),
                       peak=(arrays["largest"]/arrays["nav"]).max(),sessions=n)
            results.append(row)
        print(pool,event.day,len(results),flush=True)
    assert len(results)==240 and len(items)==1200
    pd.DataFrame(results).to_csv(directory/"results.csv",index=False)
    pd.DataFrame(items).to_csv(directory/"items.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for name in ("results","items"):
        filename = name+".csv"
        tables = [pd.read_csv(OUT/p/filename,dtype={"code":str}) for p in POOLS]
        pd.concat(tables,ignore_index=True).to_csv(OUT/filename,index=False)

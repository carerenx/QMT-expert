"""V81 fresh signals starting after the year-end formation date. See V142.md."""
from types import SimpleNamespace
import pandas as pd
from main_data import ROOT
from observation_core import observe,VERSION
from priority_core import rankings
from delayed_core import run
from rematch_core import Router
from exit_core import separate
from check_rematch136 import check


def decisions(m):
    days = m.days.strftime("%Y-%m-%d").tolist()
    assert days[0]>="2020-01-01" and days[-1]=="2026-08-06"
    first = m.days.get_loc("2021-01-06")
    assert days[first-2:first]==["2021-01-04","2021-01-05"]
    state = dict(date=days[first-1],codes=m.codes,version=VERSION,mode="cash",targets=[],remaining=0)
    amount = m.amount.to_numpy()
    calendar = {d:["cash"]*5 for d in days[first-2:first]}
    events = []
    for i in range(first,len(days)):
        d = days[i]
        stamp = d+"T10:00:00+08:00"
        prior = dict(codes=m.codes,dates=days[i-20:i],close=m.close[i-20:i],
                     reference=m.reference[i-20:i],turnover=amount[i-20:i])
        quote = dict(codes=m.codes,complete=True,time=stamp,bar_times=[stamp]*len(m.codes),
                     close=m.bars[i,30,:,3],volume=m.bars[i,30,:,4],reference=m.reference[i])
        obs = observe(m.codes,days[i-20:i+1],prior,state,quote)
        state = obs["state"]
        targets = state["targets"]
        assert len(targets) in (0,5)
        if obs["action"]=="evaluate" and targets:
            order = rankings(prior)[state["mode"]]
            selected = []
            for c in order:
                j = m.codes.index(c)
                px = quote["close"][j]
                if 3<px<90 and quote["volume"][j]>0 and abs(px/quote["reference"][j]-1)<.093:
                    selected.append(c)
            assert selected[:5]==targets
            events.append(dict(day=d,mode=state["mode"],picks=" ".join(targets),qualified=len(selected)))
        calendar[d] = targets or ["cash"]*5
    signals = pd.DataFrame(events)
    old = pd.read_csv(ROOT/"v117/depth.csv").query("pool=='A'").reset_index(drop=True)
    assert len(signals)==60 and signals[["day","mode"]].equals(old[["day","mode"]])
    plans = pd.DataFrame.from_dict(calendar,orient="index")
    plans.index = pd.to_datetime(plans.index)
    assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021])
    return plans,signals


def simulate(m,plans,out,stress,rule,window,baseline="original",limits=None,shortage=None,add_days=None):
    router = Router(window,early=True)
    folder = out/rule/str(window)
    row = run(m,stress,"long",plans,folder,separate,lambda names:not names,flat_rule=rule,
              router=router,limits=limits,shortage=shortage,add_days=add_days)
    assert not router.audit
    path = folder/m.pool/row["key"]
    fills = pd.DataFrame(router.trades,columns="date code start minute qty price fee detail".split())
    fills.to_csv(path/"fills.csv",index=False)
    daily = pd.read_csv(path/"daily.csv",index_col="day")
    old = pd.read_csv(folder/baseline/row["key"]/"daily.csv",index_col="day")
    assert old.index.equals(daily.index) and daily.nav.iloc[:2].eq(30000).all()
    assert fills.date.min()>=pd.Timestamp("2021-01-06")
    early = daily.nav.loc[:"2023-12-31"].iloc[-1]
    row.update(window=window,flat_rule=rule,relative=row["final"]/old.nav.iloc[-1]-1,fees=fills.fee.sum(),
               miss=int(daily.missing.gt(0).sum()),names=fills.code.nunique(),early=early/30000.-1,
               later=row["final"]/early-1,turnover=(fills.qty.abs()*fills.price).sum())
    audit = check(m,SimpleNamespace(**row),out,window,source=out,base_pool=baseline)
    row.update(min_cash=audit["low"],executions=audit["executions"])
    return row


def replay_lists(pools,out):
    from selection_core import market_cache,assemble_pool
    codes = set().union(*pools.values())
    cache,days = market_cache(codes,out)
    assert len(cache)==len(codes)+1
    print("coverage",len(cache),days[0],days[-1],flush=True)
    results = []
    for k,tickers in pools.items():
        m = assemble_pool(k,tickers,cache,days)
        plans,signals = decisions(m)
        plans.to_csv(out/(k+"_targets.csv"))
        signals.to_csv(out/(k+"_signals.csv"),index=False)
        for stress in (True,False):
            for rule in ("strict","sell"):
                for window in (1,10):
                    results.append(simulate(m,plans,out,stress,rule,window,baseline="combined"))
        pd.DataFrame(results).to_csv(out/"results.csv",index=False)
        del m

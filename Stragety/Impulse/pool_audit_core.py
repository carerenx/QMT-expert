"""Independent reconstruction of frozen pool targets and account checks, V143.md."""
from itertools import product
import numpy as np
import pandas as pd
from main_data import ROOT
from selection_core import assemble_pool,market_cache
from check_pool142 import labels
from check_rematch136 import check


def verify(out,pools,exceptions=None,baselines=None,primary_only=False):
    exceptions = exceptions or {}
    baselines = baselines or {}
    table = pd.read_csv(out/"results.csv")
    grid = set(product(pools,("1_long","0_long"),("strict","sell"),(1,10)))
    if primary_only:
        grid = {(k,"1_long","strict",10) for k in pools}
    assert len(table)==len(grid) and set(zip(table.pool,table.key,table.flat_rule,table.window))==grid
    prior = pd.read_csv(out/"audit.csv",dtype={"code":str})
    codes = sorted(set().union(*pools.values()))
    cache,days = market_cache(codes,out)
    fresh = pd.read_csv(out/"audit.csv",dtype={"code":str})
    assert fresh.equals(prior)
    m = assemble_pool("union",codes,cache,days)
    del cache
    reference = pd.read_csv(ROOT/"v142/original_signals.csv")
    orders = {}
    for row in reference.itertuples():
        i = m.days.get_loc(row.day)
        r = m.close[i-20:i]/m.reference[i-20:i]
        rank = np.log(r).std(axis=0,ddof=1) if row.mode=="dip" else r[:10].prod(axis=0)
        price = m.bars[i,30,:,3]
        turnover = m.amount.iloc[i-20:i].median().to_numpy()
        eligible = [j for j in range(1,len(m.codes)) if turnover[j]>=1e8 and 3<price[j]<90
                    and m.bars[i,30,j,4]>0 and abs(price[j]/m.reference[i,j]-1)<.093]
        orders[row.day] = [m.codes[j] for j in sorted(eligible,key=lambda j:(-rank[j],m.codes[j]))]
    all_events = {}
    for k,stocks in pools.items():
        assert len(stocks)==len(set(stocks)) and "510300" not in stocks
        events = pd.read_csv(out/(k+"_signals.csv"))
        assert events[["day","mode"]].equals(reference[["day","mode"]])
        plans = pd.read_csv(out/(k+"_targets.csv"),dtype=str,index_col=0)
        labels(plans,events)
        assert plans.index.tolist()==days[days.year>=2021].strftime("%Y-%m-%d").tolist()
        for row in events.itertuples():
            members = set(exceptions.get((k,row.day),stocks))
            chosen = [c for c in orders[row.day] if c in members]
            assert chosen[:5]==row.picks.split() and len(chosen)==row.qualified
        all_events[k] = events
    for x in table.itertuples():
        base = getattr(x,"base","combined")
        report = check(m,x,out,x.window,source=out,base_pool=base)
        assert abs(report["low"]-x.min_cash)<1e-5 and report["executions"]==x.executions
        path = out/x.flat_rule/str(x.window)/x.pool/x.key
        ledger = pd.read_csv(path/"daily.csv",index_col="day")
        nav = ledger.nav
        orders_book = pd.read_csv(path/"orders.csv")
        assert len(orders_book)==x.attempts and abs(nav.iloc[-1]-x.final)<1e-6
        assert abs((nav/nav.cummax()-1).min()-x.dd)<1e-9
        assert abs((1+x.early)*(1+x.later)-x.final/30000)<1e-9
        if x.pool in baselines:
            original = ROOT/baselines[x.pool]/x.flat_rule/str(x.window)/x.pool/x.key
            for file in ("daily.csv","orders.csv","fills.csv"):
                pd.testing.assert_frame_equal(pd.read_csv(path/file),pd.read_csv(original/file),
                                              check_exact=False,rtol=0,atol=1e-7)
    print(len(table),table.attempts.sum(),table.executions.sum(),table.min_cash.min(),flush=True)
    return all_events

"""Stock-universe perturbations and timing controls."""
import numpy as np
import pandas as pd
from portfolio_core import market, replay, Signals, exit_inputs, leaders, STUDY
from regime_core import two_leg, MarketSignals, registry


def fixed78(f):
    ranks = registry(f)
    signals = exit_inputs(f)
    return two_leg(ranks["resilient"],ranks["volatile"],signals[0],signals[1],5,5,3)


def perturb(m,method,number=30):
    rng = np.random.default_rng(73001)
    rows = []
    f = MarketSignals(m)
    mask = f.mask
    liquid = f.liquid
    for i in range(number):
        excluded = rng.choice(np.arange(1,len(m.codes)),size=(len(m.codes)-1)//4,replace=False)
        f.mask = mask.copy()
        f.mask[:,excluded] = False
        f.liquid = pd.DataFrame(f.amount).where(f.mask).rank(axis=1,pct=True).to_numpy()
        plan = method(f)
        assert not np.isin(plan,excluded).any()
        rows.append(dict(trial=i,removed=" ".join(np.array(m.codes)[excluded]),**replay(m,plan)))
    f.mask = mask
    f.liquid = liquid
    return pd.DataFrame(rows)


def risks(pool,folder,method):
    m = market(pool)
    path = folder/pool
    path.mkdir(exist_ok=True,parents=True)
    f = MarketSignals(m)
    plan = method(f)
    tests = []
    for name,kwargs in [("base",{}),("early",dict(until="2024")),("late",dict(year="2024")),
                        ("pressure",dict(extra=.001,adverse=True,rate=.01,delay=3)),("larger",dict(capital=500000))]:
        tests.append(dict(test=name,**replay(m,plan,**kwargs)))
    stats = pd.DataFrame(tests)
    stats.to_csv(path/"precheck.csv",index=False)
    change = perturb(m,method)
    change.to_csv(path/"perturb.csv",index=False)
    print(pool,stats.cagr.round(4).tolist(),change.cagr.describe().round(4).to_dict(),flush=True)


if __name__=="__main__":
    for code in "ABC":
        risks(code,STUDY.parent/"v78",fixed78)

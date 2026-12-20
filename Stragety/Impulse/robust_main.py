# 离线敏感性检查：python Stragety/Impulse/robust_main.py。需先运行V71。无实盘入口。见 V64.md。
# V72固定组20日广度55%开35%关，开盘涨超3%且动量>1.10，续持>0.88，弱市3日跌3%或10日跌5%做8日反弹。
# 不改变收益候选，随机剔除20%标的，另以历年已知V71结果逐年重选弱市规则。
import numpy as np
import pandas as pd
from main_core import OUT, Market, Release, fixed, replay, execute

DEST = OUT.parent/"v72"/"robust"


def run():
    DEST.mkdir(parents=True,exist_ok=True)
    m = Market()
    table = pd.read_csv(OUT.parent/"v71"/"grid.csv",index_col="key")
    assert len(table)==840
    trial = Release(m)
    trial.initialize()
    plan = trial.release(trial.selections(.98,1),7,0)
    choices = []
    for year in range(2022,2027):
        key = table["end"+str(year-1)].idxmax()
        parts = key.split("_")
        hurdle = parts[0]
        weight = parts[1]
        length = parts[2]
        take = parts[3]
        rule = trial.release(trial.selections(float(hurdle),float(weight)),int(length),int(take))
        idx = m.days.year==year
        plan[idx] = rule[idx]
        choices.append(dict(year=year,rule=key,asof=m.days[m.days.searchsorted(str(year))-1]))
    pd.DataFrame(choices).to_csv(DEST/"yearly.csv",index=False)
    accounts = [execute(m,plan,DEST,40,.05,year) for year in (2021,2022,2024)]
    pd.DataFrame(accounts).to_csv(DEST/"summary.csv",index=False)
    rng = np.random.default_rng(20201220)
    rows = []
    for i in range(50):
        removed = sorted(rng.choice(m.codes[1:],size=21,replace=False))
        scenario = fixed(m,removed)
        assert not np.isin(scenario[:,:-1],[m.codes.index(x) for x in removed]).any()
        nav = replay(m,scenario,2021,100000,40,"normal",return_curve=True,execution="directional")
        path = np.r_[100000,nav]
        years = (nav.index[-1]-m.days[m.days.searchsorted("2021")-1]).days/365.25
        rows.append(dict(removed=" ".join(removed),cagr=(path[-1]/100000)**(1/years)-1,
                         drawdown=(path/np.maximum.accumulate(path)-1).min()))
    results = pd.DataFrame(rows)
    results.to_csv(DEST/"subsets.csv",index=False)
    print(results.cagr.describe())


if __name__=="__main__":
    run()

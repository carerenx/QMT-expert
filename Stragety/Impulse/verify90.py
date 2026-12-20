# 离线核验：python Stragety/Impulse/verify90.py。先运行Impulse_v90_confirm.py，见V90.md。
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]/"output/impulse"
OUT = ROOT/"v90"
r = pd.read_csv(OUT/"results.csv")
checks = pd.read_csv(OUT/"reviews.csv",dtype={"code":str})
positions = pd.read_csv(ROOT/"v89/positions.csv",dtype={"code":str})
winners = positions[positions.strong & (positions.net>.2)]
assert len(winners)==5
assert len(r)==168 and not r.duplicated(["scenario","pool","year","rule"]).any()
assert checks.age.between(2,5).all()
assert not checks.duplicated(["pool","scenario","rule","date"]).any()
rows = []
for x in r.itertuples():
    folder = OUT/x.pool/x.rule
    name = f"{x.year}_100000_40_{x.scenario}"
    nav = pd.read_csv(folder/(name+"_nav.csv"),index_col=0).nav
    path = np.r_[100000,nav]
    assert np.isclose(path[-1]/100000-1,x.ret)
    assert np.isclose((path/np.maximum.accumulate(path)-1).min(),x.drawdown)
    trades = pd.read_csv(folder/(name+".csv"),dtype={"code":str})
    days = checks[(checks.pool==x.pool)&(checks.scenario==x.scenario)&(checks.rule==x.rule)&(checks.year==x.year)]
    assert int(days.exit.sum())==x.exits
    for item in days.itertuples():
        assert nav.index.get_loc(item.date)-nav.index.get_loc(item.entry)==item.age
        assert ((trades.date==item.entry)&(trades.code==item.code)&(trades.qty>0)).any()
        condition = {"base":False,"day2":item.age==2,"behind":True,"trend":item.trend,
                     "volume":item.volume,"industry":item.industry,
                     "two":sum([item.volume,item.industry,item.trend])>=2}
        assert item.exit==(item.excess<0 and condition[x.rule])
        if item.exit:
            sold = trades[(trades.code==item.code)&(trades.date==item.date)&(trades.qty<0)]
            winner = ((winners.pool==x.pool)&(winners.day==item.entry)&(winners.code==item.code)).any()
            rows.append(dict(pool=x.pool,scenario=x.scenario,rule=x.rule,day=item.date,code=item.code,
                             entry=item.entry,sale=not sold.empty,baseline_large=winner))
events = pd.DataFrame(rows)
events.to_csv(OUT/"exits.csv",index=False)
summary = []
for (label,case),g in r.groupby(["pool","scenario"]):
    returns = g.pivot(index="year",columns="rule",values="ret")
    risk = g.pivot(index="year",columns="rule",values="drawdown")
    for rule in returns.columns:
        edge = returns[rule]-returns.base
        diff = risk[rule]-risk.base
        cut = events[(events.pool==label)&(events.scenario==case)&(events.rule==rule)]
        summary.append(dict(pool=label,scenario=case,rule=rule,wins=(edge>1e-9).sum(),losses=(edge< -1e-9).sum(),
                            ties=(edge.abs()<=1e-9).sum(),better_dd=(diff>1e-9).sum(),worse_dd=(diff< -1e-9).sum(),
                            exits=len(cut),sold=cut.sale.sum(),intersect=cut.baseline_large.sum()))
s = pd.DataFrame(summary)
s.to_csv(OUT/"summary.csv",index=False)
print(s.query("scenario=='normal'").to_string(index=False))

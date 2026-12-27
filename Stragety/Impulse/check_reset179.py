# 离线核验 python Stragety/Impulse/check_reset179.py。无实盘入口，见V179.md。
# 仅复现原历史对照，旧账本未限制新增股份上市日期。修正路径见V193.md。
# 对比V166等待组，重置目标变化的首月用V177双源账本复核。按实际起点保留所有相同及相反结果。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from capital_core import POOLS,compare,folder
from main_data import ROOT
from omission_core import CASH,load
from paired_replay_core import simulate

OUT = ROOT/"v179"


def verify(pool):
    inputs = load(pool,OUT/"independent")
    d = OUT/"checks"/pool
    results = pd.read_csv(d/"results.csv",dtype={"start":str})
    choices = pd.read_csv(d/"choices.csv",dtype={"start":str})
    old = pd.read_csv(ROOT/"v166/results.csv",dtype={"start":str})
    reference = old[(old.pool==pool)&(old.capital==CASH)&old.stress&(old.label!="continuous")].set_index("start")
    assert len(reference)==20 and len(results)==80 and results.stress.all() and results.capital.eq(CASH).all()
    pairs = []
    for (start,rule),g in results.groupby(["start","flat_rule"]):
        assert set(g.action)=={"wait","reset"} and len(g)==2
        wait = g[g.action=="wait"].iloc[0]
        reset = g[g.action=="reset"].iloc[0]
        ref = reference.loc[start]
        assert wait["first"]==reset["first"]==ref["first"] and wait["last"]==reset["last"]==ref["last"]
        assert wait.apart==reset.apart
        if rule=="strict":
            for key in ("final","gain","minute_dd","fees","lost","target_days","attempts","executions"):
                assert abs(wait[key]-ref[key])<1e-6
        for item in (wait,reset):
            table = choices[(choices.start==start)&(choices.policy==item.action)]
            assert len(table)==item.events and table.day.iloc[0]==item.first_event
            assert table.days.sum()*5==item.target_days and (table.days<=table.hold).all()
            assert abs(item.final/CASH-1-item.gain)<1e-10
        if reset.apart:
            end = pd.Timestamp(reset["first"])+pd.DateOffset(months=1)
            dates = inputs.market.days
            dates = dates[(dates>=reset["first"])&(dates<end)].strftime("%Y-%m-%d")
            assert reset.first_difference in dates
            with TemporaryDirectory(dir=d) as tmp:
                dest = Path(tmp)
                frames = simulate(dest/"account.db",inputs.market,rule,reset["first"],through=dates[-1],listing_policy="legacy")
                for name,frame in frames.items():
                    frame.to_csv(dest/(name+".csv"),index=False)
                compare(folder(OUT/"reset"/rule,start,CASH,pool,reset.key),dest,dates)
            for r in table[table.day.isin(dates)].itertuples():
                actual = frames["minutes"].set_index("day").loc[r.day]
                assert actual.picks==r.picks and actual.left==r.hold-1 and actual["mode"]==r.mode
        else:
            assert wait.gain==reset.gain and wait.minute_dd==reset.minute_dd
        pairs.append(dict(pool=pool,rule=rule,start=start,label=wait.label,apart=wait.apart,
                          wait_day=wait.first_event,reset_day=reset.first_event,
                          first=wait["first"],last=wait["last"],days=reset.days,
                          wait=wait.gain,reset=reset.gain,delta=reset.gain-wait.gain,
                          old_dd=wait.minute_dd,new_dd=reset.minute_dd,delta_dd=reset.minute_dd-wait.minute_dd,
                          fees=reset.fees-wait.fees,lost=reset.lost-wait.lost,advance=wait.first_index-reset.first_index,
                          extra_adds=reset.extra_adds))
    return pairs


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        tables = list(workers.map(verify,POOLS))
    results = pd.DataFrame([row for rows in tables for row in rows])
    assert len(results)==200 and not results.duplicated(["pool","rule","start"]).any()
    assert results.groupby("start")[["first","last","wait_day","reset_day","apart","advance"]].nunique().eq(1).all().all()
    results.to_csv(OUT/"pairs.csv",index=False)
    summaries = []
    for start,g in results.groupby("start"):
        summaries.append(dict(start=start,changes=g.apart.sum(),gain_min=g.delta.min(),gain_median=g.delta.median(),
                              gain_max=g.delta.max(),dd_min=g.delta_dd.min(),dd_max=g.delta_dd.max(),
                              better=(g.delta>0).sum(),worse=(g.delta<0).sum(),
                              both=((g.delta>0)&(g.delta_dd<0)).sum(),
                              harmed=((g.delta<0)&(g.delta_dd>0)).sum()))
    stats = pd.DataFrame(summaries)
    stats.to_csv(OUT/"summary.csv",index=False)
    print(stats[stats.changes>0].round(6).to_string(index=False))

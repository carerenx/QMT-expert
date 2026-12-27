# 离线核验 python Stragety/Impulse/check_capital166.py。无实盘入口，见V166.md。
# 原样复用V163确认和25%限额，只改变本金。连续与季度空仓启动分别比较3、5、10万元。
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import pandas as pd
from capital_core import POOLS,replay
from main_data import ROOT

OUT = ROOT/"v166"
AMOUNTS = [30000,50000,100000]


def paired(table):
    keys = ["pool","start","stress"]
    assert not table.duplicated(keys+["capital"]).any()
    assert table.groupby(keys).capital.apply(lambda g:sorted(g)==AMOUNTS).all()
    metrics = ["gain","minute_dd","fee_rate","active","lost","first_full","peak","invested"]
    for cash in [30000,100000]:
        ref = table[table.capital.eq(cash)].set_index(keys)[metrics]
        delta = table.set_index(keys)[metrics]-ref.reindex(table.set_index(keys).index)
        for name in metrics:
            table[name+"_vs"+str(cash)] = delta[name].to_numpy()
    return table


def reduce_windows(table):
    rows = []
    for (pool,cash),g in table[table.label=="quarter"].groupby(["pool","capital"]):
        assert len(g)==19 and g.stress.all() and g.target_days.sum()==5960
        rows.append(dict(pool=pool,capital=cash,positive=(g.gain>0).sum(),median=g.gain.median(),
                         worst=g.gain.min(),worst_start=g.loc[g.gain.idxmin(),"start"],
                         depth=g.minute_dd.max(),deep_start=g.loc[g.minute_dd.idxmax(),"start"],
                         peak=g.peak.max(),over=g.over_days.sum(),missing=g.lost.sum(),
                         empty=g["empty"].sum(),open_end=(g.at_end>0).sum(),first_full=g.first_full.sum(),
                         events=g.events.sum(),fees=g.fees.median(),fee_rate=g.fee_rate.median(),
                         delta=g.gain_vs30000.median(),up=(g.gain_vs30000>1e-9).sum(),
                         worse=(g.gain_vs30000< -1e-9).sum(),dd_delta=g.minute_dd_vs30000.median(),
                         delta10=g.gain_vs100000.median(),max_penalty=g.gain_vs30000.min()))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    job = partial(replay,root=OUT,amounts=AMOUNTS,verify=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(job,POOLS))==POOLS
    table = pd.concat([pd.read_csv(OUT/k/"results.csv",dtype={"start":str}) for k in POOLS],ignore_index=True)
    assert len(table)==330 and table.ref.value_counts().to_dict()==dict(v163=210,v165=110,independent=10)
    table = paired(table)
    table.to_csv(OUT/"results.csv",index=False)
    reduced = reduce_windows(table)
    reduced.to_csv(OUT/"summary.csv",index=False)
    annual = table[(table.label=="quarter")&table.start.str.endswith("01")]
    assert len(annual)==75
    annual.to_csv(OUT/"years.csv",index=False)
    print(reduced[reduced.capital==50000].round(5).to_string(index=False))

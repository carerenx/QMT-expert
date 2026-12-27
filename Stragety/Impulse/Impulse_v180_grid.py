# 离线核验 python Stragety/Impulse/Impulse_v180_grid.py。无实盘入口，见V180.md。
# 全部交易日各从空仓启动一年，原日历下一轮对照即时重置。10点宽基十日跌超4%优先选20日高波动五股持12日，
# 三日涨超2.5%选滞后动量五股持3日，到期重评。有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。
# 急跌先半预算，第三日转正才在第四日差额追加，普通新买限25%，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS,folder
from main_data import ROOT
from omission_core import CASH,REFERENCES,load
from restart_signal_core import opportunities
from start_grid_core import schedules,path_to,compare_slice

OUT = ROOT/"v180"


def replay(pool):
    inputs = load(pool,OUT)
    dest = OUT/"checks"/pool
    available = opportunities(inputs.market)
    dates = inputs.experiment[0].index
    baseline = [r[0] for r in inputs.experiment[2]]
    schedule = schedules(dates,baseline,available)
    assert schedule.iloc[-1]["first"]=="2025-08-07" and schedule.iloc[-1]["last"]=="2026-08-06"
    schedule.to_csv(dest/"dates.csv",index=False)
    old = pd.read_csv(ROOT/"v179/checks"/pool/"results.csv",dtype={"start":str})
    ends = {}
    for s in schedule.itertuples():
        for first in (s.wait,s.reset):
            ends[first] = max(ends.get(first,""),s.last)
    for row in old.itertuples():
        ends[row.first_event] = max(ends.get(row.first_event,""),row.last)
    results = []
    paths = []
    for rule in REFERENCES:
        cache = {}
        for day,end in sorted(ends.items()):
            table = path_to(inputs,available,day,end,OUT,rule)
            cache[day] = table
            paths.append(dict(pool=pool,rule=rule,day=day,last=end,**table.iloc[-1].to_dict()))
        checks = old[old.flat_rule==rule]
        assert len(checks)==40
        for row in checks.itertuples():
            item = cache[row.first_event].loc[row.last]
            assert abs(item.gain-row.gain)<1e-9 and abs(item.dd-row.minute_dd)<1e-9
            assert abs(item.fees-row.fees)<1e-6 and item.lost==row.lost and item.events==row.events
            ref = folder(ROOT/"v179"/row.action/rule,row.start,CASH,pool,row.key)
            path = folder(OUT/rule,row.first_event,CASH,pool,row.key)
            compare_slice(path,ref,row.first_event,row.last)
        for s in schedule.itertuples(index=False):
            wait = cache[s.wait].loc[s.last]
            reset = cache[s.reset].loc[s.last]
            results.append(dict(pool=pool,rule=rule,**s._asdict(),wait_gain=wait.gain,reset_gain=reset.gain,
                                delta=reset.gain-wait.gain,wait_dd=wait.dd,reset_dd=reset.dd,
                                delta_dd=reset.dd-wait.dd,fees=reset.fees-wait.fees,lost=reset.lost-wait.lost,
                                extra_events=reset.events-wait.events,extra_adds=reset["adds"]-wait["adds"]))
        print("verified",pool,rule,len(ends),len(schedule),flush=True)
    pd.DataFrame(paths).to_csv(dest/"paths.csv",index=False)
    pd.DataFrame(results).to_csv(dest/"results.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(replay,POOLS))==POOLS
    for f in ("paths.csv","results.csv","dates.csv"):
        tables = [pd.read_csv(OUT/"checks"/pool/f,dtype=str) for pool in POOLS]
        if f=="dates.csv":
            for t in tables:
                pd.testing.assert_frame_equal(t,tables[0])
            tables = tables[:1]
        pd.concat(tables,ignore_index=True).to_csv(OUT/f,index=False)

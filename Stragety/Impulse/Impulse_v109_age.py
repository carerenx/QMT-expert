# 离线检查 python Stragety/Impulse/Impulse_v109_age.py。无交易入口，见 V109.md。
# V81目标固定，十日跌超4%优先选高波动五股12日，三日涨超2.5%选滞后动量五股3日。
# V101延后5分钟，先卖后买各20分钟，限价和容量分别取申报前1、2、3根快照，成交时点不变。
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from verify92 import verify
from wallet_core import replay
from batch_check import replay_batches

OUT = ROOT/"v109"


def run(m):
    frame = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",index_col=0,parse_dates=True,dtype=str)
    start = m.days.searchsorted("2021")
    assert frame.index.equals(m.days[start:]) and len(frame)==1355
    plan = np.full((len(m.days),5),-1,dtype=int)
    targets = {}
    for i,day in enumerate(frame.index,start):
        selected = [m.codes.index(c) for c in frame.loc[day] if c!="cash"]
        plan[i,:len(selected)] = selected
        targets[day] = set(selected)
    for stress in (False,True):
        for age in (1,2,3):
            row,book,daily = replay(m,plan,100000,stress,5,5,latency=5,age=age)
            key = f"{int(stress)}_{age}"
            row.update(key=key,latency=5,age=age)
            folder = OUT/m.pool/key
            folder.mkdir(parents=True,exist_ok=True)
            book.to_csv(folder/"orders.csv",index=False)
            daily.to_csv(folder/"daily.csv",index=False)
            verify(m,targets,SimpleNamespace(**row),OUT)
            batches = pd.DataFrame(replay_batches(m,stress,folder,age))
            batches.to_csv(folder/"batches.csv",index=False)
            row["available"] = batches.minimum.min()
            if age==1:
                ref = ROOT/"v101"/m.pool/f"{int(stress)}_5"
                for file in ("orders.csv","daily.csv"):
                    pd.testing.assert_frame_equal(pd.read_csv(folder/file),pd.read_csv(ref/file),check_exact=True)
                base = daily.nav.copy()
            relative = daily.nav/base
            row["end_relative"] = relative.iloc[-1]-1
            annual = relative.groupby(daily.day.dt.year).last()
            for year,value in (annual/annual.shift(fill_value=1)-1).items():
                row[str(year)] = value
            yield row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    rows = []
    for label in "AEFBCD":
        rows.extend(run(market(label)))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)

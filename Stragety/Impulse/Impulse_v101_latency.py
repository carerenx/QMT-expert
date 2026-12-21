# 离线检查 python Stragety/Impulse/Impulse_v101_latency.py。见 V101.md，不能交易。
# V81十日跌超4%高波动五股12日，三日涨超2.5%滞后动量五股3日。价3至90元，20日成交额中位≥1亿。
# 固定10点目标，申报整体额外延后0、5、10、30分钟，先卖后买，每侧20分钟。
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from verify92 import verify
from wallet_core import replay

OUT = ROOT/"v101"


def run(m):
    frame = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",index_col=0,parse_dates=True,dtype=str)
    start = m.days.searchsorted("2021")
    assert frame.index.equals(m.days[start:]) and len(frame)==1355
    plan = np.full((len(m.days),5),-1,dtype=int)
    targets = {}
    for i,day in enumerate(frame.index,start):
        selected = [m.codes.index(c) for c in frame.loc[day] if c!="cash"]
        assert len(set(selected))==len(selected)<=5
        plan[i,:len(selected)] = selected
        targets[day] = set(selected)
    for stress in (False,True):
        for latency in (0,5,10,30):
            row,book,daily = replay(m,plan,100000,stress,5,5,latency=latency)
            key = f"{int(stress)}_{latency}"
            row.update(key=key,latency=latency)
            folder = OUT/m.pool/key
            folder.mkdir(parents=True,exist_ok=True)
            assert book.minute.min()>=32+latency+3*stress and book.minute.max()<=120
            book.to_csv(folder/"orders.csv",index=False)
            daily.to_csv(folder/"daily.csv",index=False)
            verify(m,targets,SimpleNamespace(**row),OUT)
            if not latency:
                ref = ROOT/"v92"/m.pool/f"2021_100000_{int(stress)}_5_5"
                for file in ("orders.csv","daily.csv"):
                    pd.testing.assert_frame_equal(pd.read_csv(folder/file),pd.read_csv(ref/file),check_exact=True)
                base = daily.nav.copy()
            relative = daily.nav/base
            row["min_relative"] = relative.min()-1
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
        print(label,len(rows),flush=True)

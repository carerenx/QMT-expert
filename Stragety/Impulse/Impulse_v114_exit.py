# 离线核验 python Stragety/Impulse/Impulse_v114_exit.py。无交易入口，见 V114.md。
# V81目标，十日跌超4%高波动五股12日优先，三日涨超2.5%滞后动量五股3日。
# 只在目标为空时比较20和60分钟卖出，其余保持V109前两根报价及延迟5分钟，先卖后买。
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from verify92 import verify
from wallet_core import replay
from batch_check import replay_batches

OUT = ROOT/"v114"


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
        for minutes in (20,60):
            row,book,daily = replay(m,plan,100000,stress,5,5,latency=5,age=2,exit_minutes=minutes)
            key = f"{int(stress)}_{minutes}"
            row.update(key=key,latency=5,age=2,exit_minutes=minutes)
            folder = OUT/m.pool/key
            folder.mkdir(parents=True,exist_ok=True)
            book.to_csv(folder/"orders.csv",index=False)
            daily.to_csv(folder/"daily.csv",index=False)
            verify(m,targets,SimpleNamespace(**row),OUT)
            batches = pd.DataFrame(replay_batches(m,stress,folder,2,minutes))
            batches.to_csv(folder/"batches.csv",index=False)
            residual = daily.targets.eq(0)&daily.stranded.gt(0)
            weights = ((daily.nav-daily.cash-daily.due)/daily.nav).where(residual,0.)
            assert weights.gt(1e-8).equals(residual)
            later = book[(book.minute>=57+3*stress)&(book.side<0)]
            assert all(not targets[t] for t in later.date)
            assert later.minute.lt(97+3*stress).all()
            row.update(residual=int(residual.sum()),longest=int(residual.groupby((~residual).cumsum()).sum().max()),
                       peak=weights.max(),weight_days=weights.sum(),extra_attempts=len(later),
                       extra_fills=int(later.qty.ne(0).sum()))
            if minutes==20:
                ref = ROOT/"v109"/m.pool/f"{int(stress)}_2"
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
    for label in "EABCDF":
        rows.extend(run(market(label)))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)

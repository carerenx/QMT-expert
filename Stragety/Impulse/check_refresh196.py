# 离线复核 python Stragety/Impulse/check_refresh196.py。独立计算昨晚榜单、十点淘汰及遗漏，见V196.md。
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v196"


def run(pool):
    inputs = load(pool,OUT/"check")
    m = inputs.market
    week = pd.read_csv(ROOT/"v186/weekly.csv",keep_default_na=False)
    start = week[week.pool==pool].set_index("week_start")
    days = pd.read_csv(OUT/"daily.csv",keep_default_na=False)
    days = days[days.pool==pool]
    events = pd.read_csv(OUT/"events.csv",keep_default_na=False)
    events = events[events.pool==pool].set_index(["day","method"])
    ratios = pd.DataFrame(m.close/m.reference,index=m.days,columns=m.codes)
    # Rebuild along calendar time rather than slicing each twenty-day window.
    dip = np.log(ratios).rolling(20).std().shift(1)
    jump = ratios.rolling(10).apply(np.prod,raw=True).shift(11)
    amount = pd.DataFrame(m.amount.to_numpy(),index=m.days,columns=m.codes).rolling(20).median().shift(1)
    log = []
    prev = None
    assert list(days.day)==m.days[m.days.year>=2021].strftime("%Y-%m-%d").tolist()
    for row in days.itertuples():
        day = row.day
        i = m.days.get_loc(day)
        assert row.asof==str(m.days[i-1].date()) and str(m.days[i].to_period("W").start_time.date())==row.monday
        if prev!=row.monday:
            fixed = set(start.at[row.monday,"week"].split())
            five = fixed.copy()
            ten = fixed.copy()
            all_nights = set()
            prev = row.monday
        valid = np.flatnonzero(amount.iloc[i,1:].to_numpy()>=1e8)+1
        orders = {}
        for mode,score in (("dip",dip),("jump",jump)):
            ordered = score.iloc[i,valid].sort_values(ascending=False,kind="stable").index.tolist()
            orders[mode] = ordered
        night = set(orders["dip"][:10]+orders["jump"][:10])
        small = set(orders["dip"][:5]+orders["jump"][:5])
        assert len(night-ten)==row.extra and len(small-five)==row.mini
        assert sorted(night-ten)==row.new.split()
        five |= small
        ten |= night
        all_nights |= night
        assert sorted(ten)==row.list10.split() and (len(ten),len(five),len(all_nights))==(row.plus10,row.plus5,row.cumulative)
        if day not in inputs.ranking:
            continue
        mode = events.at[(day,"week"),"mode"]
        prefix = []
        viable = []
        chosen = []
        for c in orders[mode]:
            j = m.codes.index(c)
            price = m.bars[i,30,j,3]
            volume = m.bars[i,30,j,4]
            ref = m.reference[i,j]
            if volume<=0:
                status = "volume"
            elif not 3<price<90:
                status = "price"
            elif abs(price/ref-1)>=.093:
                status = "move"
            else:
                status = "eligible"
                chosen.append(c)
            prefix.append(c)
            if ref*1.093>=3-1e-9 and ref*.907<=90+1e-9:
                viable.append(c)
            log.append(dict(pool=pool,day=day,mode=mode,code=c,rank=len(prefix),weekly=c in fixed,
                            plus10=c in ten,status=status,price=price,volume=volume,reference=ref,move=price/ref-1))
            if len(chosen)==5:
                break
        assert chosen==inputs.ranking[day][:5]
        for method,watch in (("week",fixed),("plus5",five),("plus10",ten),("night",night)):
            entry = events.loc[(day,method)]
            assert entry["need"].split()==[c for c in prefix if c not in watch]
            assert entry["missing"].split()==[c for c in chosen if c not in watch]
            assert entry["check"].split()==[c for c in viable if c not in watch]
    return log


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        table = pd.DataFrame([r for group in workers.map(run,POOLS) for r in group])
    assert table.status.eq("eligible").sum()==1500
    assert not table.duplicated(["pool","day","code"]).any()
    table.to_csv(OUT/"prefix.csv",index=False)
    print(pd.crosstab(table.pool,table.status))

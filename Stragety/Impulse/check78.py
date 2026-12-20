# 离线冻结检查：python Stragety/Impulse/check78.py。无实盘。详见 V73.md。
# 510300前5日至10点涨2%选前20至10日强股，2/10日跌2/4%后开盘走高选高成交额高波动股。
# 主板20日成交额中位数≥1亿，最多3只，目标5日，分钟均价2%参与。
from copy import copy
import numpy as np
import pandas as pd
from validation_core import verify, check_lock
from sensitivity_core import fixed78, perturb
from regime_core import STUDY, MarketSignals, replay, market

DEST = STUDY.parent/"v78"


def independent(m,plan):
    adjusted = np.cumprod(m.close/m.reference,axis=0)
    amounts = m.amount.to_numpy()
    expiry = 0
    chosen = np.full(3,-1)
    events = []
    for i in range(21,len(m.days)):
        today = m.bars[i,30,:,3]
        signal = today[0]/m.reference[i,0]*adjusted[i-1,0]
        bull = signal>1.02*adjusted[i-6,0]
        dip = signal<.98*adjusted[i-3,0] or signal<.96*adjusted[i-11,0]
        repair = dip and today[0]>m.bars[i,1,0,0]
        if i>=expiry:
            chosen = np.full(3,-1)
            if bull or repair:
                recent = np.median(amounts[i-20:i],axis=0)
                ids = [j for j in range(1,len(m.codes)) if recent[j]>=1e8 and 3<today[j]<180
                       and m.bars[i,30,j,4]>0 and abs(today[j]/m.reference[i,j]-1)<.093]
                if bull:
                    scores = adjusted[i-11]/adjusted[i-21]
                else:
                    ranks = pd.Series(recent[ids],index=ids).rank(pct=True)
                    ids = [j for j in ids if ranks[j]>.8]
                    scores = np.diff(np.log(adjusted[i-21:i]),axis=0).std(axis=0,ddof=1)
                ids.sort(key=lambda j:-scores[j])
                if ids:
                    chosen[:len(ids[:3])] = ids[:3]
                    expiry = i+5
                    events.append(dict(day=m.days[i],regime="bull" if bull else "repair",
                                       targets=" ".join(m.codes[j] for j in ids[:3])))
        if m.days[i].year>=2021:
            np.testing.assert_array_equal(chosen,plan[i],err_msg=str(m.days[i]))
    return pd.DataFrame(events)


def validate(pool):
    m = market(pool)
    path = DEST/pool
    path.mkdir(parents=True,exist_ok=True)
    plan = fixed78(MarketSignals(m))
    stop = m.days.searchsorted("2025")
    past = copy(m)
    for name in ("close","adjusted","reference","bars","amount","days"):
        setattr(past,name,getattr(m,name)[:stop])
    np.testing.assert_array_equal(fixed78(MarketSignals(past)),plan[:stop])
    independent(m,plan).to_csv(path/"events.csv",index=False)
    rows = []
    for label,kwargs in [("normal",{}),("early",dict(until="2024")),("late",dict(year="2024")),
                         ("stress",dict(rate=.01,adverse=True,delay=3,extra=.001)),("size",dict(capital=500000.))]:
        result = replay(m,plan,save=path/label,**kwargs)
        checked = verify(m,path/label,plan,**kwargs)
        rows.append(dict(test=label,**result,**checked))
    for minute in (25,29,31,35):
        other = fixed78(MarketSignals(m,minute))
        rows.append(dict(test="minute"+str(minute),**replay(m,other,minute)))
    stats = pd.DataFrame(rows)
    stats.to_csv(path/"summary.csv",index=False)
    print(pool,stats.cagr.round(4).tolist(),stats.dd.iloc[0],flush=True)
    change = perturb(m,fixed78)
    change.to_csv(path/"perturb.csv",index=False)
    windows = []
    for begin in pd.date_range("2021-01-01","2023-08-01",freq="MS"):
        windows.append(dict(begin=begin,**replay(m,plan,year=begin.date(),until=(begin+pd.DateOffset(years=3)).date())))
    pd.DataFrame(windows).to_csv(path/"windows.csv",index=False)


if __name__=="__main__":
    assert check_lock(DEST/"freeze.json")["key"]=="resilient_volatile_5_5_3"
    for label in "DABC":
        validate(label)

# 离线盲测与账本复核：python Stragety/Impulse/check81.py。无实盘。见 V73.md。
# 10点，510300前9日至今跌超4%选20日高波动5只持12天，前2日至今涨超2.5%选滞后动量5只持3天。
# 前20日成交额中位数≥1亿，价3至90元，按分钟均价、2%参与。弱市信号优先。
from copy import copy
import numpy as np
import pandas as pd
from breadth_core import STUDY, market, MarketSignals, replay, baskets, sequence
from horizon_core import build
from validation_core import check_lock, verify
from sensitivity_core import perturb

DEST = STUDY.parent/"v81"


def reference(m,plan):
    wealth = np.cumprod(m.close/m.reference,axis=0)
    chosen = np.full(5,-1)
    end = 0
    events = []
    for i in range(21,len(m.days)):
        if i>=end:
            chosen = np.full(5,-1)
            value = wealth[i-1,0]*m.bars[i,30,0,3]/m.reference[i,0]
            dip = value<wealth[i-10,0]*.96
            jump = value>wealth[i-3,0]*1.025
            if dip or jump:
                px = m.bars[i,30,:,3]
                yesterday = m.amount.iloc[i-20:i].median().to_numpy()
                valid = [j for j in range(1,len(px)) if yesterday[j]>=1e8 and 3<px[j]<90
                         and m.bars[i,30,j,4]>0 and abs(px[j]/m.reference[i,j]-1)<.093]
                if dip:
                    score = np.std(np.diff(np.log(wealth[i-21:i]),axis=0),axis=0,ddof=1)
                else:
                    score = wealth[i-11]/wealth[i-21]
                valid.sort(key=lambda j:-score[j])
                if valid:
                    chosen[:len(valid[:5])] = valid[:5]
                    end = i+(12 if dip else 3)
                    events.append(dict(date=m.days[i],mode="dip" if dip else "jump",
                                       targets=" ".join(m.codes[x] for x in chosen if x>0)))
        if m.days[i].year>=2021:
            np.testing.assert_array_equal(chosen,plan[i],err_msg=str(m.days[i]))
    return pd.DataFrame(events)


def tests(pool):
    m = market(pool)
    folder = DEST/pool
    folder.mkdir(exist_ok=True,parents=True)
    f = MarketSignals(m)
    plan = build(f)
    stop = m.days.searchsorted("2025")
    short = copy(m)
    for field in ("days","close","bars","adjusted","amount","reference","pay","div","split","levies","sell_tax"):
        setattr(short,field,getattr(m,field)[:stop])
    np.testing.assert_array_equal(build(MarketSignals(short)),plan[:stop])
    reference(m,plan).to_csv(folder/"events.csv",index=False)
    cases = {"base":{},"early":{"until":"2024"},"late":{"year":"2024"},
             "stress":dict(adverse=True,rate=.01,extra=.001,delay=3),
             "large":dict(capital=500000.),"lag":dict(delay=5)}
    rows = []
    for label,kwargs in cases.items():
        result = replay(m,plan,save=folder/label,**kwargs)
        info = verify(m,folder/label,plan,**kwargs)
        rows.append(dict(test=label,**result,**info))
    for minute in (25,29,31,35):
        variant = build(MarketSignals(m,minute))
        rows.append(dict(test="minute"+str(minute),**replay(m,variant,minute)))
    table = pd.DataFrame(rows)
    table.to_csv(folder/"summary.csv",index=False)
    print(pool,table.cagr.round(4).tolist(),table.dd.iloc[0],flush=True)
    perturb(m,build).to_csv(folder/"perturb.csv",index=False)
    windows = []
    for begin in pd.date_range("2021-01-01","2023-08-01",freq="MS"):
        row = replay(m,plan,year=begin.date(),until=(begin+pd.DateOffset(years=3)).date())
        windows.append(dict(begin=begin,**row))
    pd.DataFrame(windows).to_csv(folder/"windows.csv",index=False)
    controls = []
    for shift in range(20,220,2):
        controls.append(dict(lag=shift,**replay(m,build(f,shift=shift))))
    pd.DataFrame(controls).to_csv(folder/"placebo.csv",index=False)
    rng = np.random.default_rng(8101)
    prior = m.adjusted[0].shift()
    value = prior*(1+f.index[0])
    flags = np.stack([value<prior.shift(9)*.96,value>prior.shift(2)*1.025])
    randoms = []
    from portfolio_core import leaders
    for trial in range(50):
        ranks = leaders(f.mask & (m.bars[:,30,:,3]<90),rng.random(f.mask.shape))
        variant = sequence(flags,np.stack([ranks,ranks]),np.array([12,3]),5)
        randoms.append(dict(trial=trial,**replay(m,variant)))
    pd.DataFrame(randoms).to_csv(folder/"random.csv",index=False)


if __name__=="__main__":
    assert check_lock(DEST/"verified.json")["key"]=="4_12_2.5_3"
    for pool in "EFABCD":
        tests(pool)

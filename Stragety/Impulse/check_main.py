# 离线冻结回测与审计：python Stragety/Impulse/check_main.py。无实盘入口。见 V64.md。
# 主板20日广度55%开35%关，10点涨超3%且动量>1.1，续持>0.88。每侧40分钟，5%量上限。
# 关闭期3日跌3%或10日跌5%，开盘后跌幅小于3%，按开盘增长倍数^1.5除以5日增长倍数排序，持8天或切回强市。
from copy import copy
import numpy as np
import pandas as pd
from main_core import Market, OUT, fixed, execute, replay, primary

DEST = OUT.parent/"v72"/"fixed"


def independently(m,plan):
    # Rebuild the signal one session at a time with trailing slices ending yesterday.
    history = np.cumprod(m.close/m.reference,axis=0)
    active = False
    expiry = 0
    selected = -1
    start = m.days.searchsorted("2021")
    audit = []
    for i in range(20,len(m.days)):
        universe = np.median(m.amount.iloc[i-20:i].to_numpy(),axis=0)>=1e8
        universe[0] = False
        prior = history[i-1]
        width = np.mean(prior[universe]>np.mean(history[i-20:i],axis=0)[universe])
        if width>.55:
            active = True
        if width<.35:
            active = False
        if i<21:
            continue
        mark = m.bars[i,30,:,3]
        move = mark/m.bars[i,1,:,0]
        ratio = mark/m.reference[i]
        liquid = universe & (m.bars[i,30,:,4]>0) & (ratio>.905) & (ratio<1.095)
        returns = {k:prior/history[i-1-k] for k in (3,5,10,20)}
        if active:
            expiry = 0
            strength = np.median([returns[k]/returns[k][0] for k in (5,10,20)],axis=0)
            candidates = np.flatnonzero(liquid & (move>1.03) & (strength>1.10))
            selected = candidates[np.argmax(strength[candidates])] if candidates.size else -1
            target = np.where(universe & (strength>.88),np.arange(len(prior)),selected)
        else:
            if i>=expiry:
                selected = -1
                if np.median(returns[3][universe])<.97 or np.median(returns[10][universe])<.95:
                    candidates = np.flatnonzero(liquid & (move>.97))
                    if candidates.size:
                        score = move[candidates]**1.5/returns[5][candidates]
                        selected = candidates[score.argmax()]
                        expiry = i+8
            target = np.full(len(prior),selected)
        if i>=start:
            np.testing.assert_array_equal(np.r_[target,selected,30],plan[i],err_msg=str(m.days[i]))
            audit.append(dict(day=m.days[i],breadth=width,active=active,when_flat=m.codes[selected] if selected>=0 else "cash"))
    pd.DataFrame(audit).to_csv(DEST/"signals.csv",index=False)
    print("independent states",len(audit)*(len(m.codes)+1),flush=True)


def run(m,plan):
    start = m.days.searchsorted("2021")
    stop = m.days.searchsorted("2025")
    data = copy(m)
    for name in ("days","bars","reference","amount","adjusted","close","pay","split","div","levies"):
        setattr(data,name,getattr(m,name)[:stop])
    np.testing.assert_array_equal(fixed(data),plan[:stop])
    independently(m,plan)
    codes = m.codes+["cash"]
    decisions = pd.DataFrame(np.array(codes)[plan[start:,:-1]],index=m.days[start:],columns=codes)
    decisions.to_csv(DEST/"decisions.csv",index_label="day")
    rows = []
    for year in (2021,2024):
        for stress in ("normal","double","adverse"):
            rows.append(execute(m,plan,DEST,40,.05,year,stress))
    pd.DataFrame(rows).to_csv(DEST/"summary.csv",index=False)
    print("cagr",[round(r["cagr"],4) for r in rows],flush=True)
    tests = []
    for cap in (50000,200000,500000,1000000):
        tests.append(execute(m,plan,DEST/"size",40,.05,capital=cap))
    for delay in (1,3,5,10):
        later = plan.copy()
        later[:,-1] += delay
        row = execute(m,later,DEST/f"delay{delay}",40,.05)
        tests.append({"delay":delay,**row})
    pd.DataFrame(tests).to_csv(DEST/"stress.csv",index=False)
    windows = []
    for begin in pd.date_range("2021-01-01","2023-08-01",freq="MS"):
        stop = m.days.searchsorted(begin+pd.DateOffset(years=3))
        nav = replay(m,plan,begin.date().isoformat(),100000,40,"normal",stop=stop,return_curve=True,execution="directional")
        path = np.r_[100000,nav]
        windows.append(dict(first=nav.index[0],last=nav.index[-1],annual=(path[-1]/100000)**(1/3)-1,
                            drawdown=(path/np.maximum.accumulate(path)-1).min()))
    pd.DataFrame(windows).to_csv(DEST/"windows.csv",index=False)
    exclusions = []
    for code in m.codes[1:]:
        assert primary(code)
        trial = fixed(m,[code])
        assert not (trial[:,:-1]==m.codes.index(code)).any()
        nav = replay(m,trial,2021,100000,40,"normal",return_curve=True,execution="directional")
        path = np.r_[100000,nav]
        years = (nav.index[-1]-m.days[start-1]).days/365.25
        exclusions.append(dict(removed=code,cagr=(path[-1]/100000)**(1/years)-1,
                               drawdown=(path/np.maximum.accumulate(path)-1).min()))
    table = pd.DataFrame(exclusions)
    table.to_csv(DEST/"exclusions.csv",index=False)
    print(table.nsmallest(5,"cagr"))


if __name__=="__main__":
    market = Market()
    DEST.mkdir(parents=True,exist_ok=True)
    run(market,fixed(market))

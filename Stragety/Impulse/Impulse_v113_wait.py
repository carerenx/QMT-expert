# 离线诊断 python Stragety/Impulse/Impulse_v113_wait.py。只读V93和V81，见 V113.md。
# 固定十日跌超4%优先高波动五股12日、三日涨超2.5%滞后动量五股3日。统计现金目标与触发等待，不交易。
import pandas as pd
from main_data import ROOT
from validation_core import check_lock

OUT = ROOT/"v113"


def history():
    for label in "ABCDEF":
        frame = pd.read_csv(ROOT/"v93"/f"{label}.csv",keep_default_na=False)
        target = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",dtype=str,index_col=0)
        assert target.index.tolist()==frame.day.tolist() and len(frame)==1355
        assert frame.day.is_unique and frame.day.is_monotonic_increasing
        assert frame.day.iloc[0]=="2021-01-04" and frame.day.iloc[-1]=="2026-08-06"
        assert [" ".join(c for c in r if c!="cash") for r in target.values]==frame.targets.tolist()
        assert frame.targets.eq("").equals(frame["mode"].eq("cash"))
        if label=="A":
            first = frame
        else:
            pd.testing.assert_frame_equal(first[["day","action","mode","left"]],frame[["day","action","mode","left"]])
    return first


def analyze(frame):
    cash = frame["mode"].eq("cash")
    entry = ~cash & frame.action.eq("evaluate")
    rows = []
    for i in range(1,len(frame)-1):
        if not cash.iloc[i-1:i+1].all():
            continue
        future = frame.iloc[i+1:]
        hit = future[entry.iloc[i+1:]]
        rows.append(dict(day=frame.day[i],available=len(future),
                         wait=int(hit.index[0]-i) if len(hit) else None,
                         branch=hit.iloc[0]["mode"] if len(hit) else "censored"))
    wait = pd.DataFrame(rows)
    counts = []
    for k in (1,5,7,10,20,40,60):
        valid = wait[wait.available>=k]
        next_hit = valid[valid.wait<=k]
        counts.append(dict(days=k,windows=len(valid),none=len(valid)-len(next_hit),
                           jump=next_hit.branch.eq("jump").sum(),dip=next_hit.branch.eq("dip").sum()))
    runs = []
    for _,g in frame.groupby(cash.ne(cash.shift()).cumsum()):
        runs.append(dict(start=g.day.iloc[0],end=g.day.iloc[-1],days=len(g),cash=bool(cash[g.index[0]]),
                         starts=int(entry.loc[g.index].sum()),modes=" ".join(g.loc[entry.loc[g.index],"mode"]),
                         truncated=g.index[0]==0 or g.index[-1]==len(frame)-1))
    return wait,pd.DataFrame(counts),pd.DataFrame(runs)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    frame = history()
    wait,summary,runs = analyze(frame)
    assert runs.days.sum()==len(frame)
    holdings = []
    residuals = []
    for label in "ABCDEF":
        for stress in (0,1):
            daily = pd.read_csv(ROOT/"v109"/label/f"{stress}_2/daily.csv")
            assert daily.day.equals(frame.day)
            held = daily.targets-daily.missing+daily.stranded
            assert held.between(0,5).all()
            assert daily.targets.gt(0).equals(frame["mode"].ne("cash"))
            exposure = (daily.nav-daily.cash-daily.due)/daily.nav
            assert exposure.between(-1e-8,1+1e-8).all()
            assert held.gt(0).equals(exposure.gt(1e-8))
            residual = held.gt(0)&daily.targets.eq(0)
            for _,g in daily[residual].groupby((~residual).cumsum()[residual]):
                i = g.index[0]
                last = g.index[-1]
                peak = exposure.loc[g.index].idxmax()
                end = min(last+1,len(daily)-1)
                clear = end>last and daily.targets[end]==0
                residuals.append(dict(pool=label,stress=stress,start=daily.day[i],last=daily.day[last],
                                      days=len(g),peak_day=daily.day[peak],peak_weight=exposure[peak],
                                      peak_value=daily.nav[peak]*exposure[peak],clear=clear,
                                      after_first=daily.nav[end]/daily.nav[i]-1 if clear else None))
            holdings.append(dict(pool=label,stress=stress,invested=int(held.gt(0).sum()),
                                 residual=int((held.gt(0)&daily.targets.eq(0)).sum()),
                                 absent=int((held.eq(0)&daily.targets.gt(0)).sum()),
                                 mean_weight=exposure.mean()))
    pd.DataFrame(residuals).to_csv(OUT/"residuals.csv",index=False)
    table = pd.DataFrame(holdings)
    table.to_csv(OUT/"holdings.csv",index=False)
    print(table.to_string(index=False))
    print(frame.groupby(["mode","action"]).size())
    print(summary.to_string(index=False))
    print(runs.groupby(["cash","truncated"]).days.agg(["size","min","median","max"]))
    print(runs[runs.cash].nlargest(2,"days"))
    wait.to_csv(OUT/"windows.csv",index=False)
    summary.to_csv(OUT/"summary.csv",index=False)
    runs.to_csv(OUT/"runs.csv",index=False)

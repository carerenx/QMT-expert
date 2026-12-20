# 离线诊断：python Stragety/Impulse/check94.py。依赖quotes94.py核验过的窗口。不交易，见V94.md。
from decimal import Decimal
import hashlib
import pandas as pd
from observation_core import VERSION,observe
from quotes94 import CODES,OUT,RAW,load,validate_snapshot,assess_etf,audit


def check_files():
    manifest = pd.read_csv(OUT/"manifest.csv",dtype={"code":str})
    assert len(manifest)==424 and not manifest.duplicated(["code","kind"]).any()
    for item in manifest.itertuples():
        assert hashlib.sha256((RAW/f"{item.code}_{item.kind}.json").read_bytes()).hexdigest()==item.sha256


def bound(code,days):
    d = {x[0]:x for x in load(code,"daily")}
    s = {x["day"]:x for x in load(code,"cross")}
    ref = []
    floor = []
    prices = []
    for prior,day in zip(days,days[1:]):
        bar = d[day]
        other = s[day]
        base = Decimal(d[prior][2])
        if len(bar)>6:
            assert len(bar)==7 and bar[6]["cqr"]==day and bar[6]["djr"]==prior
            assert set(bar[6])=={"nd","fh_sh","djr","cqr","FHcontent"}
            base -= Decimal(bar[6]["fh_sh"])/10
        assert Decimal(bar[2])==Decimal(other["close"]) and Decimal(bar[4])==Decimal(other["low"])
        assert abs(float(bar[5])*100-int(other["volume"]))<=100
        ref.append(float(base))
        prices.append(float(bar[2]))
        floor.append(float(bar[4])*int(other["volume"]))
    return ref,prices,floor


def run():
    validate_snapshot()
    check_files()
    etf = assess_etf()
    window = pd.DataFrame(row for c in CODES for row in audit(c))
    assert len(window)==530 and not window.duplicated(["date","code"]).any()
    assert window[["grid","midday_equal","close_ok","monotone","in_range"]].all().all()
    assert window.vol10_lots.gt(0).all() and window.vol_diff.abs().le(100).all()
    assert etf.forced_idle.iloc[-2:].all()
    days = [x[0] for x in load("510300","daily")][-23:]
    assert days[-2:]==etf.day.tolist()[-2:]
    arrays = [bound(c,days) for c in CODES]
    frames = [pd.DataFrame([v[k] for v in arrays],index=CODES,columns=days[1:]).T for k in range(3)]
    state = dict(codes=CODES,date=days[-3],mode="cash",targets=[],remaining=0,version=VERSION)
    results = []
    for idx in (21,22):
        date = days[idx]
        frame = window[window.date==date].set_index("code").loc[CODES]
        assert (frame.prec-frames[0].loc[date]).abs().max()<1e-6
        history = days[idx-20:idx]
        lower = frames[2].loc[history].median().iloc[1:].min()
        assert lower>=1e8
        prior = dict(codes=CODES,dates=history,reference=frames[0].loc[history].values,
                     close=frames[1].loc[history].values,turnover=frames[2].loc[history].values)
        stamp = date+"T10:00:00+08:00"
        for key in ("px10","other10"):
            quote = dict(codes=CODES,complete=True,time=stamp,bar_times=[stamp]*len(CODES),
                         reference=frame.prec.values,volume=frame.vol10_lots.values*100,close=frame[key].values)
            obs = observe(CODES,history+[date],prior,state,quote)
            assert obs["state"]["mode"]=="cash" and not obs["state"]["targets"]
            results.append(dict(day=date,price=key,lower=lower,eligible=obs["eligible"],long=obs["long_move"],
                                short=obs["short_move"],mode=obs["state"]["mode"]))
        state = obs["state"]
    report = pd.DataFrame(results)
    report.to_csv(OUT/"diagnostic.csv",index=False)
    print(report.to_string(index=False))


if __name__=="__main__":
    run()

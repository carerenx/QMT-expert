# 离线诊断 python Stragety/Impulse/Impulse_v115_gap.py。仅作事后重建，见 V115.md，无交易。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。双源价格及成交额两端均须一致。
from decimal import Decimal,ROUND_HALF_UP
import json
import numpy as np
from snapshot115 import RAW,OUT,manifest,sha256,CODES
from close_chain import read,ticks,clock_grid,same_daily
from paired_core import parse_pair
from rolling_core import bounded,advance
from verify112 import OUT as PREVIOUS,verify

DATES = ["2026-12-23","2026-12-24","2026-12-25"]


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    verify()
    assert sha256(manifest()).hexdigest()=="a35c55b3b57bf3545e70b2d132c1819c624264a8ecebc39a31bfcadab9d0273c"
    seed = json.loads((PREVIOUS/"record.json").read_bytes())["payload"]
    state = seed["state"]
    prior = seed["prior"]
    rows = []
    assert state["mode"]=="cash" and prior["dates"][-1]=="2026-12-22"
    for day in DATES:
        values = []
        gap = 0
        for j,c in enumerate(CODES):
            daily = read(RAW,c,"daily")
            cross = read(RAW,c,"cross")
            assert [x[0] for x in daily[-3:]]==[x["day"] for x in cross[-3:]]==DATES
            assert all(same_daily(a,b) for a,b in zip(daily[-23:-3],read(PREVIOUS,c,"daily")[-20:],strict=True)),c
            assert cross[-23:-3]==read(PREVIOUS,c,"cross")[-20:],c
            i = DATES.index(day)-3
            bar = daily[i]
            other = cross[i]
            assert all(Decimal(bar[k])==Decimal(other[n]) for k,n in enumerate(("open","close","high","low"),1)),(c,day)
            ref = Decimal(daily[i-1][2])
            assert float(ref)==prior["close"][-1][j]
            if (day,c)==("2026-12-23","002475"):
                assert bar[6]["cqr"]==day and Decimal(bar[6]["fh_sh"])==Decimal("0.600549")
                ref = (ref-Decimal("0.0598210")).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
            else:
                assert len(bar)==6,(day,c)
            minute = json.loads((RAW/f"{c}_minute.json").read_bytes())
            five = json.loads((RAW/f"{c}_five.json").read_bytes())
            q = parse_pair(c,day,minute,five)
            assert float(ref)==q[0],(day,c,ref,q)
            ticks_day = ticks(RAW,c,day)
            grid = [x.split() for x in ticks_day["data"] if x[:4]<="1500" and x[:4]!="1300"]
            assert [x[0] for x in grid]==clock_grid()
            assert all(int(a[2])<=int(b[2]) and Decimal(a[3])<=Decimal(b[3]) for a,b in zip(grid,grid[1:]))
            last = grid[-1]
            vol = int(last[2])*100
            gap = max(gap,abs(vol-int(other["volume"])),abs(vol-float(bar[5])*100))
            assert gap<=100 and Decimal(last[1])==Decimal(bar[2]),(day,c,gap)
            assert 0<Decimal(bar[4])<=Decimal(last[3])/vol<=Decimal(bar[3])
            values.append(list(q)+[float(bar[2]),float(last[3])])
        arr = np.asarray(values).T
        sessions = prior["dates"]+[day]
        stamp = day+"T10:00:00+08:00"
        cases = []
        for px in arr[2:4]:
            quote = dict(codes=CODES,time=stamp,bar_times=[stamp]*len(CODES),complete=True,close=px,reference=arr[0],volume=arr[1])
            cases.extend(bounded(CODES,sessions,prior,state,quote))
        state = cases[0]["state"]
        assert all(x["state"]==state for x in cases)
        out = dict(day=day,source="retrospective",etf=arr[2:4,0].tolist(),eligible=[x["eligible"] for x in cases],
                   same=int((arr[2]==arr[3]).sum()),mode=state["mode"],long=cases[0]["long_move"],short=cases[0]["short_move"],gap=gap)
        print(out)
        rows.append(out)
        prior = advance(prior,day,sessions,dict(day=day,codes=CODES,reference=arr[0],close=arr[4],turnover=arr[5],upper=arr[5]))
    for k in ("reference","close","turnover","upper"):
        prior[k] = prior[k].tolist()
    result = dict(source="retrospective",rows=rows,state=state,prior=prior,codes=CODES)
    raw = json.dumps(result,sort_keys=True,allow_nan=False).encode()
    print(sha256(raw).hexdigest())
    (OUT/"reconstruction.json").write_bytes(raw)


if __name__=="__main__":
    run()

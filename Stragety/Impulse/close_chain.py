"""Read-only closing checks for the frozen observation chain. See V111.md."""
from decimal import Decimal
import json
import numpy as np
from observation_core import require
from rolling_core import advance


def read(folder,c,k):
    raw = json.loads((folder/f"{c}_{k}.json").read_bytes())
    if k=="cross":
        return raw
    symbol = ("sh" if c[0] in "56" else "sz")+c
    require(raw["code"]==0,"source error "+c)
    return raw["data"][symbol]["day" if k=="daily" else "data"]


def ticks(folder,c,day):
    records = [r for r in read(folder,c,"minute") if r["date"]==day.replace("-","")]
    require(len(records)==1,"missing or duplicate "+c)
    return records[0]


def clock_grid():
    return [f"{m//60:02}{m%60:02}" for m in [*range(570,691),*range(781,901)]]


def same_daily(a,b):
    # Tencent pads yesterday's OHLCV to three decimals on the next day.
    if len(a)!=len(b) or len(a) not in (6,7) or a[0]!=b[0] or a[6:]!=b[6:]:
        return False
    return all(Decimal(x).is_finite() and Decimal(x)==Decimal(y) for x,y in zip(a[1:6],b[1:6]))


def roll(data,result,previous,morning,folder):
    prior = data["prior"]
    day = data["sessions"][-1]
    codes = data["codes"]
    require(result["agreed"] and result["state"]["date"]==day and result["state"]["codes"]==codes,"unverified state")
    require(len(prior["dates"])==20 and prior["dates"]+[day]==data["sessions"],"calendar mismatch")
    columns = {key:[] for key in ("reference","close","turnover","upper")}
    changes = np.zeros((3,3),dtype=int)
    gap = 0
    grid = clock_grid()
    for j,c in enumerate(codes):
        daily = read(folder,c,"daily")
        cross = read(folder,c,"cross")
        require([r[0] for r in daily[-21:]]==[r["day"] for r in cross[-21:]]==data["sessions"],"history mismatch "+c)
        require(all(same_daily(a,b) for a,b in zip(daily[-21:-1],read(previous,c,"daily")[-20:],strict=True)) and
                cross[-21:-1]==read(previous,c,"cross")[-20:],"history revised "+c)
        require([float(r[2]) for r in daily[-21:-1]]==[r[j] for r in prior["close"]],"prior close "+c)
        row = daily[-1]
        other = cross[-1]
        for k,key in enumerate(("open","close","high","low"),1):
            require(Decimal(row[k])==Decimal(other[key]),"daily prices "+c)
        ref = Decimal(daily[-2][2])
        require(len(row)==6,"check corporate action "+c)
        early = ticks(morning,c,day)
        final = ticks(folder,c,day)
        require(Decimal(early["prec"])==Decimal(final["prec"])==ref,"reference "+c)
        require(early["data"][:31]==final["data"][:31],"decision rows revised "+c)
        core = [r.split() for r in final["data"] if r[:4]<="1500" and r[:4]!="1300"]
        require([x[0] for x in core]==grid,"minute grid "+c)
        require(all(int(x[2])<=int(y[2]) and Decimal(x[3])<=Decimal(y[3]) for x,y in zip(core,core[1:])),"counters "+c)
        for idx in range(30,33):
            a = early["data"][idx].split()
            b = core[idx]
            require(len(a)==len(b)==4 and a[0]==b[0],"time alignment "+c)
            changes[idx-30] += [Decimal(x)!=Decimal(y) for x,y in zip(a[1:],b[1:])]
        last = core[-1]
        volume = int(last[2])*100
        amount = Decimal(last[3])
        gap = max(gap,abs(volume-int(other["volume"])))
        require(volume>0 and gap<=100 and abs(volume-Decimal(row[5])*100)<=100,"volume "+c)
        require(Decimal(last[1])==Decimal(row[2]) and 0<Decimal(row[4])<=amount/volume<=Decimal(row[3]),"close or amount "+c)
        columns["reference"].append(float(ref))
        columns["close"].append(float(row[2]))
        columns["turnover"].append(float(amount))
        columns["upper"].append(float(amount))
    updated = advance(prior,day,data["sessions"],dict(codes=codes,day=day,**columns))
    for key in columns:
        updated[key] = updated[key].tolist()
    return dict(prior=updated,state=result["state"],codes=codes,revisions=changes.tolist(),volume_gap=gap)

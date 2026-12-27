"""Offline diagnostic for concurrent 09:55 and 10:00 counter snapshots. V184.md."""
from decimal import Decimal
import json
from close_chain import ticks
from order_guard import guard


def window(folder,c,day):
    data = ticks(folder,c,day)["data"]
    bars = json.loads((folder/f"{c}_five.json").read_bytes())
    matched = [r for r in bars if r["day"]==day+" 10:00:00"]
    guard(len(matched)==1,"five-minute bar missing")
    raw = [r.split() for r in data[25:31]]
    guard([r[0] for r in raw]==["0955","0956","0957","0958","0959","1000"],"wrong window")
    return [(int(r[2]),Decimal(r[3])) for r in raw],matched[0]


def disturb(raw,kind):
    earlier = raw[-2]
    end = raw[-1]
    output = list(raw)
    if kind=="freeze":
        output[-1] = earlier
    elif kind=="double":
        output[-1] = (2*end[0]-earlier[0],2*end[1]-earlier[1])
    elif kind=="shift":
        output[-2] = end
    else:
        raise ValueError("bad fault")
    return output


def measure(raw,bar):
    guard(len(raw)==6 and all(type(v) is int and v>=0 and a.is_finite() and a>=0 for v,a in raw),"bad counter")
    guard(all(x[0]<=y[0] and x[1]<=y[1] for x,y in zip(raw,raw[1:])),"counter reversal")
    one = (raw[-1][0]-raw[-2][0])*100
    amount = raw[-1][1]-raw[-2][1]
    low = Decimal(bar["low"])
    high = Decimal(bar["high"])
    guard(0<low<=high,"bad range")
    old_ok = one>0 and amount>0 and low*max(0,one-100)<=amount<=high*(one+100)
    total = (raw[-1][0]-raw[0][0])*100
    five = int(bar["volume"])
    guard(five>0,"invalid volume")
    gap = total-five
    return dict(one=one,total=total,five=five,gap=gap,relative=abs(gap)/five,old_ok=old_ok,new_ok=abs(gap)<=100)

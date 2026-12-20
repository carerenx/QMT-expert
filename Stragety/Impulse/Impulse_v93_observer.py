# 离线核对：python Stragety/Impulse/verify93.py。只读示例（核对后）：python Stragety/Impulse/Impulse_v93_observer.py output/impulse/v93/example.json
# 无实盘入口。V81固定规则：10点510300相对9日前基准跌超4%选高波动五股持12日，优先于短期涨超2.5%选滞后动量五股持3日。
# 前20日成交额中位数≥1亿元，价3至90元，距除权参考价涨跌幅绝对值<9.3%。到期再评估。见 V93.md。
import argparse
from datetime import date
import json
from pathlib import Path
import numpy as np

VERSION = "V81-4_12_2.5_3"


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def series(values,shape,positive):
    arr = np.asarray(values)
    require(arr.dtype.kind in "iuf" and arr.shape==shape,"wrong numeric schema")
    require(np.isfinite(arr).all(),"non-finite data")
    require((arr>0).all() if positive else (arr>=0).all(),"invalid sign")
    return arr


def observe(codes,sessions,prior,state,quote):
    """Only previous daily bars and the finished 10:00 bar. No account access."""
    n = len(codes)
    require(n>=6 and codes[0]=="510300" and len(set(codes))==n,"wrong universe")
    require(all(len(c)==6 and c.isascii() and c.isdigit() and c[:3] in
                ("600","601","603","605","000","001","002","003") for c in codes[1:]),"outside main board")
    require(len(sessions)==21 and sessions==sorted(set(sessions)),"wrong calendar")
    require(all(date.fromisoformat(s).isoformat()==s for s in sessions) and sessions[0]>="2020-01-01","date bounds")
    require(prior["dates"]==sessions[:-1] and prior["codes"]==codes,"history misaligned")
    require(quote["codes"]==codes and quote["time"]==sessions[-1]+"T10:00:00+08:00","snapshot misaligned")
    require(quote["complete"] is True and quote["bar_times"]==[quote["time"]]*n,"stale or incomplete")
    require(state["version"]==VERSION and state["codes"]==codes and state["date"]==sessions[-2],"state misaligned")
    left = state["remaining"]
    old = state["targets"]
    require(type(left) is int and 0<=left<=11 and isinstance(old,list),"bad remaining")
    require(len(set(old))==len(old)<=5 and set(old)<=set(codes[1:]),"invalid prior targets")
    require((state["mode"]=="cash" and not old and left==0) or
            (old and (state["mode"]=="dip" or (state["mode"]=="jump" and left<=2))),"bad state")
    close = series(prior["close"],(20,n),True)
    reference = series(prior["reference"],(20,n),True)
    turnover = series(prior["turnover"],(20,n),False)
    px = series(quote["close"],(n,),True)
    ref = series(quote["reference"],(n,),True)
    volume = series(quote["volume"],(n,),False)
    require(volume[0]>0,"missing ETF volume")
    ratios = close/reference
    change = px/ref
    require((abs(ratios-1)<.12).all() and (abs(change-1)<.12).all(),"review large price move or reference")
    long_move = float(np.prod(ratios[-9:,0])*change[0]-1)
    short_move = float(np.prod(ratios[-2:,0])*change[0]-1)
    valid = (np.median(turnover,axis=0)>=1e8)&(px>3)&(px<90)&(volume>0)&(abs(change-1)<.093)
    valid[0] = False
    targets = []
    mode = "cash"
    if left:
        mode = state["mode"]
        targets = list(old)
        left -= 1
        action = "carry"
    else:
        action = "evaluate"
        if valid.any() and (long_move<-.04 or short_move>.025):
            if long_move<-.04:
                mode = "dip"
                left = 11
                scores = np.std(np.log(ratios),axis=0,ddof=1)
            else:
                mode = "jump"
                left = 2
                scores = np.prod(ratios[:10],axis=0)
            indices = np.flatnonzero(valid)
            ranking = np.argsort(-scores[indices],kind="stable")
            targets = [codes[j] for j in indices[ranking[:5]]]
    current = dict(date=sessions[-1],codes=codes,version=VERSION,mode=mode,remaining=left,targets=targets)
    return dict(state=current,action=action,long_move=long_move,short_move=short_move,eligible=int(valid.sum()),
                halted_targets=[c for c in targets if volume[codes.index(c)]==0],read_only=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    data = json.loads(parser.parse_args().input.read_bytes())
    print(json.dumps(observe(**data),ensure_ascii=False,allow_nan=False))

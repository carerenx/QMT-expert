# 离线错位检验：python Stragety/Impulse/selection81.py。无实盘入口。见 V73.md。
# 保留V81前9日下跌做高波动修复、前2日上涨做滞后动量的180组搜索；信号整体滞后20至215天再重选。
# 仅用A至D选参，E和F只复算对应选择。错位不循环，不读取未来行情。
from itertools import product
import numpy as np
import pandas as pd
from breadth_core import STUDY, MarketSignals, baskets, sequence, market, replay
from validation_core import check_lock

DEST = STUDY.parent/"v81"


def grid(m,selection=None):
    f = MarketSignals(m)
    groups = baskets(f)
    orders = np.stack([groups["high"],groups["return"]])
    baseline = f.m.adjusted[0].shift()
    current = baseline.to_numpy()*(1+f.index[0])
    low = current/baseline.shift(9).to_numpy()-1
    high = current/baseline.shift(2).to_numpy()-1
    rows = []
    for lag in [0,*range(20,220,5)]:
        for drop,life,rise,days in product((3,4,5),(6,8,10,12,15),(1.5,2,2.5),(2,3,4,5)):
            key = f"{drop}_{life}_{rise}_{days}"
            if selection is not None and selection[lag]!=key:
                continue
            flags = np.stack([low<-drop/100,high>rise/100])
            if lag:
                flags[:,lag:] = flags[:,:-lag].copy()
                flags[:,:lag] = False
            plan = sequence(flags,orders,np.array([life,days]),5)
            result = replay(m,plan)
            rows.append(dict(lag=lag,key=key,**result))
    print(m.pool,len(rows),flush=True)
    return pd.DataFrame(rows).set_index(["lag","key"]).cagr.rename(m.pool)


if __name__=="__main__":
    check_lock(DEST/"verified.json")
    result = pd.concat([grid(market(label)) for label in "ABCD"],axis=1)
    result["floor"] = result.min(axis=1)
    result.to_csv(DEST/"lag_dev.csv")
    selected = result.reset_index().sort_values("floor",ascending=False).drop_duplicates("lag").set_index("lag").sort_index()
    selection = selected.key.to_dict()
    assert selection[0]=="4_12_2.5_3"
    for label in "EF":
        selected[label] = grid(market(label),selection).droplevel("key")
    selected.to_csv(DEST/"lag_selected.csv")
    print(selected.loc[0],selected.loc[20:].drop(columns="key").describe())

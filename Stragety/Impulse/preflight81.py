# 离线压力检查：python Stragety/Impulse/preflight81.py。无实盘。详见 V73.md。
# 510300前9日至10点下跌4%选高波动5只持12天，前2日至10点涨2.5%选前20至10日强股持3天。
import numpy as np
import pandas as pd
from breadth_core import STUDY, market, MarketSignals, replay, baskets, sequence
from sensitivity_core import perturb

DEST = STUDY.parent/"v81"


from horizon_core import build


def check(label):
    m = market(label)
    f = MarketSignals(m)
    top = pd.read_csv(DEST/"grid.csv").head(10)
    rows = []
    for row in top.itertuples():
        plan = build(f,row.key)
        result = replay(m,plan)
        assert abs(result["cagr"]-getattr(row,label))<1e-8
        rows.append(dict(key=row.key,early=replay(m,plan,until="2024")["cagr"],
                         late=replay(m,plan,year="2024")["cagr"],
                         stress=replay(m,plan,adverse=True,delay=3,rate=.01,extra=.001)["cagr"],**result))
    frame = pd.DataFrame(rows)
    frame.to_csv(DEST/(label+"_stress.csv"),index=False)
    varied = perturb(m,build)
    varied.to_csv(DEST/(label+"_exclude.csv"),index=False)
    print(label,frame.round(4).iloc[0].to_dict(),varied.cagr.describe().round(4).to_dict(),flush=True)


if __name__=="__main__":
    for pool in "ABCD":
        check(pool)

# 离线检查：python Stragety/Impulse/Impulse_v92_wallet.py。无实盘，见 V92.md。
# 冻结V81：510300前9日至10点跌超4%选高波动五股持12天，否则前2日至今涨超2.5%选滞后动量五股持3天。
# 20日成交额中位数≥1亿、10点价格3至90元。每侧20分钟，先卖后买，单股余单确认前不重报。
# 测试每池1/3/5/10/50万元，买高卖低时延后3分钟、1%参与、单边再加10基点。
import numpy as np
import pandas as pd
from breadth_core import market, MarketSignals
from horizon_core import build
from validation_core import check_lock
from main_data import ROOT
from wallet_core import replay

OUT = ROOT/"v92"


def check(m,plan,capital,stress,wait,lag,year):
    row,book,frame = replay(m,plan,capital,stress,wait,lag,year)
    key = f"{year}_{capital}_{int(stress)}_{wait}_{lag}"
    folder = OUT/m.pool/key
    folder.mkdir(parents=True,exist_ok=True)
    if not wait and not lag and year==2021 and capital==100000:
        ref = ROOT/"v81"/m.pool/("stress" if stress else "base")
        expected = pd.read_csv(ref/"book.csv",dtype={"code":str},parse_dates=["date"])
        columns = ["date","minute","code","qty","submit","price","fee"]
        sort = columns[:3]
        observed = book[book.qty!=0][columns].sort_values(sort).reset_index(drop=True)
        pd.testing.assert_frame_equal(observed,expected[columns].sort_values(sort).reset_index(drop=True),
                                      check_dtype=False,atol=1e-6,rtol=0)
        np.testing.assert_allclose(frame.nav,pd.read_csv(ref/"nav.csv").nav,rtol=0,atol=1e-5)
    book.to_csv(folder/"orders.csv",index=False)
    frame.to_csv(folder/"daily.csv",index=False)
    row["key"] = key
    return row


if __name__=="__main__":
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    rows = []
    seen = set()
    for label in "EFABCD":
        m = market(label)
        assert not seen.intersection(m.codes[1:])
        seen.update(m.codes[1:])
        plan = build(MarketSignals(m))
        ref = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
        assert np.array_equal(np.array(m.codes+["cash"])[plan[m.days.searchsorted("2021"):]],ref.values)
        for stressed in (False,True):
            for wait,lag in [(0,0),(2,0),(5,0),(20,0),(0,5),(5,5)]:
                rows.append(check(m,plan,100000,stressed,wait,lag,2021))
            for capital in (10000,30000,50000,500000):
                rows.append(check(m,plan,capital,stressed,5,5,2021))
            rows.append(check(m,plan,100000,stressed,5,5,2024))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
        print(label,len(rows),flush=True)
        del m

# 离线回测：python Stragety/Impulse/Impulse_v73_transfer.py。无实盘入口。见 V73.md。
# 仅沪深主板，10点按510300的1至11日涨跌幅判断普跌或上涨，前20日成交额中位数≥1亿。
# 按超跌修复、趋势等排序选前三，持2/5/8日，两池按较低年化评价。每分钟2%参与。
import numpy as np
import pandas as pd
from portfolio_core import STUDY, market, Signals, replay, schedule


def study(pool):
    m = market(pool)
    f = Signals(m)
    gates = f.gates()
    ranks = f.ranks()
    off = np.zeros(len(m.days),bool)
    rows = []
    for name,gate in gates.items():
        for factor,ids in ranks.items():
            for life in (2,5,8):
                plan = schedule(ids,gate,off,life,3)
                result = replay(m,plan)
                rows.append(dict(key=f"{name}_{factor}_{life}",**result))
    table = pd.DataFrame(rows).set_index("key")
    table.to_csv(STUDY/f"scan_{pool}.csv")
    print(pool,table.nlargest(4,"cagr"),flush=True)
    return table


if __name__=="__main__":
    a = study("A")
    b = study("B")
    table = a.join(b,lsuffix="_a",rsuffix="_b")
    table["floor"] = table[["cagr_a","cagr_b"]].min(axis=1)
    table.to_csv(STUDY/"grid.csv")
    print(table.nlargest(12,"floor")[["cagr_a","cagr_b","dd_a","dd_b"]])

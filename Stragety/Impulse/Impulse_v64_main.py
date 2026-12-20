# 离线回测：python Stragety/Impulse/Impulse_v64_main.py。无实盘入口。见 V64.md。
# 主板前20日成交额中位数≥1亿元，10点交易。动量相对510300>1.05/1.15，续持0.93/1.03，领先20%或不主动换股。
# 比较无择时、510300均线、主板广度55%进入35%退出。
from itertools import product
import numpy as np
import pandas as pd
from main_core import Market, OUT, Breadth, metrics, account


def main():
    m = Market()
    study = Breadth(m)
    benchmark = np.zeros((len(m.days),len(m.codes)+2),dtype=np.int16)
    benchmark[:,-1] = 30
    account(m,benchmark,OUT/"benchmark",True)
    rows = []
    options = {}
    for lengths in [(5,10,20),(10,20,40),(20,40,60),(40,60,120),(20,),(60,),(120,)]:
        raw = study.strength(lengths)
        for gate,entry,hold,gap in product(["always","ma60","ma120","ma200","wide20","wide60","wide120"],(105,115),(93,103),(120,999)):
            name = "-".join(map(str,lengths))+f"_{gate}_{entry}_{hold}_{gap}"
            args = (study.gates[gate],entry/100,hold/100,gap/100 if gap<999 else np.inf)
            options[name] = (lengths,args)
            rows.append(dict(key=name,**metrics(m,study.plan(raw,*args))))
    table = pd.DataFrame(rows).set_index("key")
    table.to_csv(OUT/"grid.csv")
    print(table.nlargest(8,"cagr").iloc[:,:2],flush=True)
    for key in dict.fromkeys(["20-40-60_always_105_93_999",table.cagr.idxmax(),table.end2023.idxmax()]):
        lengths = options[key][0]
        args = options[key][1]
        account(m,study.plan(study.strength(lengths),*args),OUT/key)


if __name__=="__main__":
    main()

# 离线回测：python Stragety/Impulse/Impulse_v72_capacity.py。无实盘入口。见 V64.md。
# 主板广度55%开35%关，10点涨超3%且相对动量>1.10，续持>0.88。
# 弱市3日普跌3%或10日跌5%，开盘后跌幅小于3%，按开盘后增长倍数^1.5除以5日增长倍数排序，持8天。
# 每侧6至100分钟分批，参与率上限1至5%。市场恢复即切回强市规则。
import pandas as pd
from main_core import Market, OUT, fixed, execute

DEST = OUT.parent/"v72"


def main():
    m = Market()
    plan = fixed(m)
    rows = []
    for rate in (.01,.02,.03,.04,.05):
        for length in (6,9,12,15,20,30,40,45,60,75,90,100):
            folder = DEST/f"pct{int(rate*100)}"
            res = execute(m,plan,folder,length,rate)
            nav = pd.read_csv(folder/f"2021_100000_{length}_normal_nav.csv",parse_dates=["date"],index_col="date").nav
            res["end2023"] = nav.loc[:"2023"].iloc[-1]
            rows.append(res)
    grid = pd.DataFrame(rows)
    grid.to_csv(DEST/"grid.csv",index=False)
    print(grid.nlargest(6,"cagr")[["rate","length","cagr","drawdown","incomplete","end2023"]])
    for idx in dict.fromkeys([grid.cagr.idxmax(),grid.end2023.idxmax()]):
        length = int(grid.length[idx])
        rate = grid.rate[idx]
        folder = DEST/f"pct{int(rate*100)}"
        tests = []
        for year in (2021,2024):
            for stress in ("normal","double","adverse"):
                tests.append(execute(m,plan,folder,length,rate,year,stress))
        table = pd.DataFrame(tests)
        table.to_csv(folder/f"summary_{length}.csv",index=False)
        print(length,rate,table.cagr.round(4).tolist(),flush=True)


if __name__=="__main__":
    main()

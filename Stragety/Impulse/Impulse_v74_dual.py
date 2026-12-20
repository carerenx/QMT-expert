# 离线研究：python Stragety/Impulse/Impulse_v74_dual.py。无实盘。详见 V73.md。
# 510300前5日至10点涨超2%至4%，或前2/10日至今跌2%/4%且开盘回升，选主板动量前3/5只持5/8天。
from itertools import product
from portfolio_core import dual, compare, STUDY


def variants(f):
    for params in product((2,3,4),(-.5,0,.5,1),(10,20,40,0),(5,8),(3,5)):
        yield "_".join(map(str,params)),dual(f,*params)


if __name__=="__main__":
    grid = compare(STUDY.parent/"v74",variants)
    print(grid.groupby(grid.index.str.split("_").str[2]).floor.describe())

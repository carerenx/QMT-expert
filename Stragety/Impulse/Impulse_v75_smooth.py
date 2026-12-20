# 离线研究：python Stragety/Impulse/Impulse_v75_smooth.py。无实盘。详见 V73.md。
# 510300前5日至10点均价涨超2%或2/10日跌2/4%后开盘回升，主板动量前三至五只持5/8日。
from itertools import product
from portfolio_core import STUDY, smooth, timing


def variants(f,minute):
    for params in product((1,5,15),("5","10","20","mean","median"),(5,8),(3,4,5)):
        yield "_".join(map(str,params)),smooth(f,*params,minute)


if __name__=="__main__":
    timing(STUDY.parent/"v75",variants)

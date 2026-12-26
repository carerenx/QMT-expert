# 离线分钟回放 python Stragety/Impulse/Impulse_v140_lots.py。无实盘入口，见 V140.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 10点3至90元、涨跌绝对值低于9.3%、有量、20日成交额中位至少1亿。
# V139急跌半仓预算不够全买一手时覆盖最多目标，同数优先原排名。维持V137到期退出和成交规则。
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from event_core import schedule
from risk_replay_core import compare
from shortage_core import Shortage

OUT = ROOT/"v140"
BASE = ROOT/"v139/half"


def inspect(m,plans,x,limits):
    allocator = Shortage(m.codes,plans)
    first = min(str(d.date()) for d,v in limits.items() if v<1.)
    row = compare(m,plans,x,OUT,"lots",first,limits,source=BASE,shortage=allocator)
    source = BASE/x.flat_rule/str(x.window)/m.pool/x.key
    dest = OUT/"lots"/x.flat_rule/str(x.window)/m.pool/x.key
    old = pd.read_csv(source/"daily.csv",index_col="day")
    new = pd.read_csv(dest/"daily.csv",index_col="day")
    start = min(allocator.budgets,default="9999")
    pd.testing.assert_frame_equal(old[old.index<start],new[new.index<start],check_exact=True)
    if not allocator.budgets:
        for name in ("orders.csv","daily.csv","fills.csv"):
            assert (source/name).read_bytes()==(dest/name).read_bytes()
    log = pd.DataFrame(allocator.log,columns="day code held slot required original assigned".split())
    log.to_csv(dest/"budget.csv",index=False)
    row.update(shortage_days=len(allocator.budgets),more=int((new.missing<old.missing).sum()),
               fewer=int((new.missing>old.missing).sum()))
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    previous = pd.read_csv(ROOT/"v139/results.csv").query("arm=='half'")
    assert len(previous)==48 and not previous.duplicated(["pool","key","flat_rule","window"]).any()
    rows = []
    for label in "ABCDEF":
        m = market(label)
        labels = schedule(m)
        limits = {pd.Timestamp(d):.5 if v["mode"]=="dip" else 1. for d,v in labels.items()}
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        for x in previous[previous.pool==label].itertuples():
            rows.append(inspect(m,plans,x,limits))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)

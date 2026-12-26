# 离线分钟回放 python Stragety/Impulse/Impulse_v132_window.py。无实盘入口，见 V132.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# V131分股卖出，20分钟未清尝试延长至60分钟。延长期只卖不新买，不改变目标期限。
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from delayed_core import run
from exit_core import separate,audit
from exposure131 import exposure

OUT = ROOT/"v132"


def empty(targets):
    return not targets


def all_exits(targets):
    return True


def inspect(m,policy,stress,mode,plans):
    output = OUT/mode
    row = run(m,stress,policy,plans,output,separate,empty if mode=="empty" else all_exits)
    path = output/m.pool/row["key"]
    orders = pd.read_csv(path/"orders.csv",dtype={"code":str})
    audit(orders,policy)
    late = orders[(orders.side<0)&(orders.minute>=57+3*stress)]
    assert (late.minute<97+3*stress).all()
    assert set(late.date).isdisjoint(orders[orders.side>0].date)
    original = ROOT/"v131"/m.pool/row["key"]
    old = pd.read_csv(original/"daily.csv",index_col="day")
    daily = pd.read_csv(path/"daily.csv",index_col="day")
    assert old.index.equals(daily.index)
    if mode=="empty":
        assert daily.loc[late.date,"targets"].eq(0).all()
    weights = exposure(m,output,row["key"],plans.rename(index=lambda d:str(d.date())))
    first = min(late.date,default="9999")
    pd.testing.assert_frame_equal(old.loc[old.index<first].iloc[:,:7],
                                  daily.loc[daily.index<first].iloc[:,:7],check_exact=True)
    row.update(mode=mode,late_attempts=len(late),late_fills=int((late.qty<0).sum()),
               late_days=late.date.nunique(),rotation_days=int(daily.loc[late.date.unique(),"targets"].gt(0).sum()),
               cleared=int(daily.loc[late.date.unique(),"stranded"].eq(0).sum()),
               peak=weights.max(),peak_day=weights.idxmax(),total=weights.sum(),over20=int((weights>.20).sum()),
               relative=daily.nav.iloc[-1]/old.nav.iloc[-1]-1,fees=orders.fee.sum())
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    results = []
    for label in "CADEFB":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021])
        for stress in (True,False):
            for policy in ("long","base","cancel","detail"):
                for mode in ("empty","all"):
                    results.append(inspect(m,policy,stress,mode,plans))
        pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)

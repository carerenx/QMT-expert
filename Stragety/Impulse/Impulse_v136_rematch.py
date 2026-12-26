# 离线分钟回放 python Stragety/Impulse/Impulse_v136_rematch.py。无实盘入口，见 V136.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# V134仅空目标延长、长延迟，余单原限价额外保留0、1或10分钟。明细与终态齐后才可重报。
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from delayed_core import run
from rematch_core import Router
from exit_core import separate
from exposure131 import exposure

OUT = ROOT/"v136"


def inspect(m,plans,stress,rule,window):
    output = OUT/rule/str(window)
    router = Router(window)
    row = run(m,stress,"long",plans,output,separate,lambda names:not names,flat_rule=rule,router=router)
    assert not router.audit
    folder = output/m.pool/row["key"]
    trades = pd.DataFrame(router.trades,columns="date code start minute qty price fee detail".split())
    trades.to_csv(folder/"fills.csv",index=False)
    source = ROOT/"v134/empty"/rule/m.pool/row["key"]
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    base = pd.read_csv(source/"daily.csv",index_col="day")
    late = trades[trades.minute>trades.start]
    if late.empty:
        for name in ("daily.csv","orders.csv"):
            assert (source/name).read_bytes()==(folder/name).read_bytes()
    else:
        first = str(late.date.min().date())
        pd.testing.assert_frame_equal(base.loc[base.index<first],daily.loc[daily.index<first],check_exact=True)
    w = exposure(m,output,row["key"],plans.rename(index=lambda d:str(d.date())))
    row.update(window=window,flat_rule=rule,late=len(late),late_orders=len(late.drop_duplicates(["date","code","start"])),
               late_days=late.date.nunique(),miss=int((daily.missing>0).sum()),fees=trades.fee.sum(),
               peak=w.max(),relative=row["final"]/base.nav.iloc[-1]-1)
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    rows = []
    for label in "ABCDEF":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021])
        for stress in (True,False):
            for rule in ("strict","sell"):
                for window in (0,1,10):
                    rows.append(inspect(m,plans,stress,rule,window))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)

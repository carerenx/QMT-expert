# 离线分钟检查 python Stragety/Impulse/Impulse_v137_terminal.py。无实盘入口，见 V137.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# 仅空目标延长，V136余单多1或10根，补足后下一根收终态，明细迟2根，未补足撤成仍迟11根。
from types import SimpleNamespace
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from delayed_core import run
from exit_core import separate
from rematch_core import Router
from check_rematch136 import check

OUT = ROOT/"v137"


def inspect(m,plans,x):
    window = x.window
    rule = x.flat_rule
    output = OUT/rule/str(window)
    router = Router(window,early=True)
    row = run(m,x.stress,"long",plans,output,separate,lambda names:not names,flat_rule=rule,router=router)
    assert not router.audit
    folder = output/m.pool/row["key"]
    source = ROOT/"v136"/rule/str(window)/m.pool/x.key
    fills = pd.DataFrame(router.trades,columns="date code start minute qty price fee detail".split())
    fills.to_csv(folder/"fills.csv",index=False)
    old = pd.read_csv(source/"daily.csv",index_col="day")
    new = pd.read_csv(folder/"daily.csv",index_col="day")
    assert old.index.equals(new.index) and x.key==row["key"]
    book = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    times = fills.groupby(["date","code","start"]).minute.max()
    full = []
    for a in book.itertuples():
        if abs(a.qty)==a.submit:
            end = times.loc[pd.Timestamp(a.date),a.code,a.minute]
            if a.minute<end<a.minute+10:
                full.append(a.date)
    start = min(full,default="9999")
    pd.testing.assert_frame_equal(old[old.index<start],new[new.index<start],check_exact=True)
    if not full:
        for f in ("orders.csv","daily.csv","fills.csv"):
            assert (source/f).read_bytes()==(folder/f).read_bytes()
    row.update(window=window,flat_rule=rule,relative=row["final"]/x.final-1,fees=fills.fee.sum())
    metrics = check(m,SimpleNamespace(**row),OUT,window)
    row.update(early=len(full),miss=int((new.missing>0).sum()),base_miss=x.miss,
               base_stranded=x.stranded,base_dd=x.dd,base_cagr=x.cagr,base_attempts=x.attempts,
               base_clear=int((old.skipped & old.stranded.eq(0)).sum()),clear=metrics["skipped_clear"],
               min_cash=metrics["low"],executions=metrics["executions"],
               recovered=int(((old.missing>0)&(new.missing==0)).sum()),
               lost=int(((old.missing==0)&(new.missing>0)).sum()))
    assert x.miss-row["recovered"]+row["lost"]==row["miss"]
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    previous = pd.read_csv(ROOT/"v136/results.csv").query("window>0")
    assert len(previous)==48 and not previous.duplicated(["pool","flat_rule","window","key"]).any()
    rows = []
    for label in "ACBDEF":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021])
        for x in previous[previous.pool==label].itertuples():
            rows.append(inspect(m,plans,x))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)

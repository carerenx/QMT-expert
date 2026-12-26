# 离线分钟检查 python Stragety/Impulse/Impulse_v131_exits.py。无交易，见 V131.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿，10点3至90元、涨跌绝对值低于9.3%、有量。
# V128预留一手加2%，卖买各20分钟。卖出分股等待，同股未结不重报，全部旧仓退出且已结才可新买。
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from delayed_core import DELAYS,run
from order_guard import active,guard
from paper_core import propose

OUT = ROOT/"v131"


def separate(account,t,codes,quotes):
    pending = active(account)
    begin = 37+3*account["stress"]
    guard(pending and begin<=t<begin+20,"not a pending sale window")
    return propose(account,t,codes,quotes,age=2,independent_sales=True)


def audit(book,policy):
    late = {"base":(1,1),"cancel":(1,6),"detail":(2,6),"long":(2,11)}[policy]
    concurrent = 0
    days = set()
    until = {}
    for (day,t),g in book.groupby(["date","minute"],sort=False):
        pending = {c:side for c,(date,minute,side) in until.items() if day==date and minute>t}
        assert g.code.is_unique and g.side.nunique()==1
        if pending:
            assert set(pending.values())=={-1} and (g.side==-1).all()
            assert set(g.code).isdisjoint(pending)
            days.add(day)
            concurrent += len(g)
        for x in g.itertuples():
            until[x.code] = (day,t+late[int(abs(x.qty)<x.submit)],x.side)
    return concurrent,len(days)


def compare(row):
    source = ROOT/"v130"/row["pool"]/row["key"]
    new = OUT/row["pool"]/row["key"]
    orders = pd.read_csv(new/"orders.csv",dtype={"code":str})
    concurrent,count = audit(orders,row["policy"])
    old = pd.read_csv(source/"daily.csv",index_col="day")
    daily = pd.read_csv(new/"daily.csv",index_col="day")
    assert old.index.equals(daily.index)
    if not concurrent:
        pd.testing.assert_frame_equal(old,daily,check_exact=True)
        pd.testing.assert_frame_equal(pd.read_csv(source/"orders.csv",dtype={"code":str}),orders,check_exact=True)
    removed = int(((old.stranded>0)&(daily.stranded==0)).sum())
    added = int(((old.stranded==0)&(daily.stranded>0)).sum())
    assert row["stranded"]==(old.stranded>0).sum()+added-removed
    row.update(parallel_orders=concurrent,parallel_days=count,removed=removed,added=added,
               base_stranded=(old.stranded>0).sum(),relative=daily.nav.iloc[-1]/old.nav.iloc[-1]-1)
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
            for policy in DELAYS:
                rows.append(compare(run(m,stress,policy,plans,OUT,separate)))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)

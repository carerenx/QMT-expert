# 离线敏感性检查 python Stragety/Impulse/Impulse_v134_flat.py。无实盘入口，见 V134.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# V131与V132仅空目标延长。偏离参考价超4.5%的一价分钟分别检查双向拒绝、允许上涨卖出、另允许下跌买入。
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from delayed_core import run
from exit_core import separate,audit
from exposure131 import exposure

OUT = ROOT/"v134"


def empty(targets):
    return not targets


def check_fills(m,orders,rule,stress):
    changes = []
    idx = {c:j for j,c in enumerate(m.codes)}
    for x in orders.itertuples():
        i = m.days.get_loc(x.date)
        j = idx[x.code]
        b = m.bars[i,x.minute,j]
        ref = m.reference[i,j]
        restricted = b[1]==b[2] and abs(b[3]/ref-1)>.045
        allowed = not restricted or (rule in ("sell","both") and x.side<0 and b[3]>ref)
        if rule=="both" and x.side>0 and b[3]<ref:
            allowed = True
        qty = 0
        if allowed and b[4]>0 and b[5]>0 and b[2]-.011<=b[5]/b[4]<=b[1]+.011:
            price = min(b[1],max(b[2],b[5]/b[4]))
            if stress:
                price = b[1] if x.side>0 else b[2]
            if (x.side>0 and price<=x.limit+1e-9) or (x.side<0 and price>=x.limit-1e-9):
                cap = int(b[4]*(.01 if stress else .02))
                qty = x.side*(x.submit if x.submit<=cap else cap//100*100)
        assert qty==x.qty
        if qty and restricted:
            changes.append(x.Index)
    return orders.loc[changes]


def inspect(m,plans,mode,stress,policy,rule):
    output = OUT/mode/rule
    extension = empty if mode=="empty" else None
    row = run(m,stress,policy,plans,output,separate,extension,flat_rule=rule)
    folder = output/m.pool/row["key"]
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    audit(orders,policy)
    flat = check_fills(m,orders,rule,stress)
    flat.to_csv(folder/"flat.csv",index=False)
    weights = exposure(m,output,row["key"],plans.rename(index=lambda d:str(d.date())))
    if rule=="strict":
        base = (ROOT/"v131" if mode=="orig" else ROOT/"v132/empty")/m.pool/row["key"]
        for f in ("orders.csv","daily.csv"):
            assert (folder/f).read_bytes()==(base/f).read_bytes()
    else:
        prev = ("strict" if rule=="sell" else "sell")
        base = OUT/mode/prev/m.pool/row["key"]
        old = pd.read_csv(base/"orders.csv",dtype={"code":str})
        new_fills = flat[flat.side==(-1 if rule=="sell" else 1)]
        if new_fills.empty:
            for f in ("orders.csv","daily.csv"):
                assert (folder/f).read_bytes()==(base/f).read_bytes()
        else:
            k = new_fills.index[0]
            pd.testing.assert_frame_equal(old.iloc[:k],orders.iloc[:k],check_exact=True)
            pd.testing.assert_series_equal(old.iloc[k,:6],orders.iloc[k,:6],check_exact=True)
            assert old.iloc[k].qty==0
    row.update(mode=mode,flat_rule=rule,peak=weights.max(),total=weights.sum(),peak_day=weights.idxmax(),
               over20=int((weights>.20).sum()),flat_buy=int((flat.side>0).sum()),flat_sell=int((flat.side<0).sum()),
               miss=int((daily.missing>0).sum()),fees=orders.fee.sum())
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    rows = []
    for label in "ACDEFB":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021])
        for stress in (True,False):
            for policy in ("long","base"):
                for mode in ("orig","empty"):
                    for rule in ("strict","sell","both"):
                        rows.append(inspect(m,plans,mode,stress,policy,rule))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)

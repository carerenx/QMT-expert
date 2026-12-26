# 离线时序审计 python Stragety/Impulse/check_delay130.py。仅核对已生成账本，见 V130.md。
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v130"


def inspect(path,policy,stress):
    trade_gap,cancel_gap = {"base":(1,1),"cancel":(1,6),"detail":(2,6),"long":(2,11)}[policy]
    orders = pd.read_csv(path/"orders.csv",dtype={"code":str})
    daily = pd.read_csv(path/"daily.csv",index_col="day")
    assert len(daily)==1355 and orders.date.isin(daily.index).all()
    for day,g in orders.groupby("date"):
        ready = 0
        for minute,batch in g.groupby("minute"):
            assert minute>=ready and batch.side.nunique()==1 and batch.code.is_unique
            ready = minute+max(cancel_gap if abs(x.qty)<x.submit else trade_gap for x in batch.itertuples())
            if batch.side.iloc[0]<0 and ready>(60 if stress else 57) and daily.loc[day,"missing"]>0:
                assert daily.loc[day,"skipped"]
        if daily.loc[day,"skipped"]:
            assert (g.side<0).all() and ready>(60 if stress else 57)
    assert daily.index[daily.skipped].isin(orders.date).all()
    return dict(orders=len(orders),missed_clear=int((daily.skipped & (daily.stranded==0)).sum()),
                missed_pending=int((daily.skipped & (daily.stranded>0)).sum()))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    results = pd.read_csv(OUT/"results.csv")
    assert len(results)==48 and not results.duplicated(["pool","stress","policy"]).any()
    rows = []
    for x in results.itertuples():
        r = inspect(OUT/x.pool/x.key,x.policy,x.stress)
        assert r["orders"]==x.attempts and r["missed_pending"]+r["missed_clear"]==x.skipped
        rows.append(dict(pool=x.pool,stress=x.stress,policy=x.policy,**r))
    frame = pd.DataFrame(rows)
    print(frame.groupby(["stress","policy"]).sum(numeric_only=True))
    frame.to_csv(OUT/"timing.csv",index=False)

# 离线复核 python Stragety/Impulse/check_carry133.py。核查缺仓来源及原池影响，见 V133.md。
import pandas as pd
from main_data import ROOT


def check():
    rows = pd.read_csv(ROOT/"v133/results.csv")
    assert len(rows)==96 and not rows.duplicated(["mode","pool","key"]).any()
    changes = []
    for x in rows.itertuples():
        a = ROOT/"v132"/x.mode/x.pool/x.key
        b = ROOT/"v133"/x.mode/x.pool/x.key
        for name in ["orders.csv","daily.csv"]:
            if x.pool=="A":
                assert (a/name).read_bytes()==(b/name).read_bytes()
        before = pd.read_csv(a/"daily.csv",index_col="day")
        after = pd.read_csv(b/"daily.csv",index_col="day")
        assert before.index.equals(after.index)
        delta = after.missing-before.missing
        days = list(delta[delta!=0].index)
        if x.pool=="B":
            assert days==["2021-01-06","2021-01-07","2021-01-08"] and (delta.loc[days]==1).all()
            plans = pd.read_csv(ROOT/"v81/B/base/targets.csv",index_col=0,dtype=str)
            assert plans.loc[days].eq("600702").any(axis=1).all()
            assert set(plans.loc[days[0]]) & set(plans.loc["2021-01-05"])=={"600884"}
            for path,expected in [(a,100),(b,0)]:
                book = pd.read_csv(path/"orders.csv",dtype={"code":str})
                traded = book[(book.date<=days[-1])&(book.code=="600702")]
                assert traded.qty.sum()==expected
                if expected:
                    assert len(traded)==1 and traded.iloc[0].date==days[0]
                    changes.append(dict(mode=x.mode,key=x.key,day=days[0],code="600702",
                                        price=traded.iloc[0].price,limit=traded.iloc[0].limit))
        else:
            assert not days
    pd.DataFrame(changes).to_csv(ROOT/"v133/changes.csv",index=False)
    print(rows.groupby(["stress","policy","mode"]).agg(dict(base_days="sum",days="sum",
          base_peak="max",peak="max",base_miss="sum",miss="sum",dd="min",cagr="mean")).round(5))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    check()

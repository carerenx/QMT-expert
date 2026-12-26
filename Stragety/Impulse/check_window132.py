# 离线复核 python Stragety/Impulse/check_window132.py。复核六池缺仓与C池两次峰值，见 V132.md。
from math import ceil
import pandas as pd
from breadth_core import market
from delayed_core import match
from main_data import ROOT
from validation_core import check_lock

OUT = ROOT/"v132"


def accounts():
    old = pd.read_csv(ROOT/"v131/results.csv")
    weights = pd.read_csv(ROOT/"v131/exposure.csv").query("version=='v131'")
    old = old.merge(weights,on=["pool","policy","stress"],validate="one_to_one").assign(mode="orig")
    new = pd.read_csv(OUT/"results.csv")
    rows = pd.concat([old,new],ignore_index=True)
    assert len(rows)==144 and not rows.duplicated(["mode","pool","key"]).any()
    for x in rows.itertuples():
        path = (ROOT/"v131" if x.mode=="orig" else OUT/x.mode)/x.pool/x.key
        daily = pd.read_csv(path/"daily.csv")
        assert len(daily)==1355 and (daily.stranded>0).sum()==x.stranded
        rows.loc[x.Index,"miss"] = (daily.missing>0).sum()
        rows.loc[x.Index,"absent"] = daily.missing.sum()
        rows.loc[x.Index,"vacant"] = ((daily.missing>0)&(daily.targets==daily.missing)).sum()
    rows.to_csv(OUT/"accounts.csv",index=False)
    print(rows.groupby(["stress","policy","mode"]).agg(dict(stranded="sum",total="sum",
          peak="max",miss="sum",over20="sum",dd="min",cagr="mean")).round(5))


def opportunities(m,day,code,stress):
    i = m.days.get_loc(day)
    j = m.codes.index(code)
    ref = m.reference[i,j]
    start = 37+3*stress
    rows = []
    for t in range(start,start+60):
        prev = m.bars[i,t-2,j]
        bar = m.bars[i,t,j]
        limit = ceil(max(ref*.905,prev[3]*.99)*100-1e-8)/100
        cap = int(prev[4]*(.01 if stress else .02))
        fill = match(("",code,-1,100,limit),bar,ref,m.sell_tax[i],stress)[0]
        flat = bar[1]==bar[2] and abs(bar[3]/ref-1)>.045
        rows.append(dict(day=day,code=code,minute=t,late=t>=start+20,
                         flat_up=flat and bar[3]>ref,flat_down=flat and bar[3]<ref,
                         possible=cap>=100 and fill==100))
    return rows


def cases():
    m = market("C")
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    rows = []
    for code in ("600771","603806"):
        rows.extend(opportunities(m,"2021-01-06",code,True))
    for d in m.days[(m.days>="2026-04-15")&(m.days<="2026-04-22")]:
        rows.extend(opportunities(m,str(d.date()),"002580",False))
    table = pd.DataFrame(rows)
    for name,path in [("before",ROOT/"v131/C"),("after",OUT/"all/C")]:
        orders = pd.concat([pd.read_csv(path/f"{s}_long/orders.csv",dtype={"code":str}).query(
            "side<0 and (date=='2021-01-06')" if s else "side<0 and date>='2026-04-15'") for s in (0,1)])
        orders = orders.rename(columns={"date":"day","qty":name})
        cols = ["day","code","minute"]
        table = table.merge(orders[cols+[name]],on=cols,how="left",validate="one_to_one")
    table.to_csv(OUT/"cases.csv",index=False)
    print(table.groupby(["day","code","late"]).agg(dict(possible="sum",flat_up="sum",
          flat_down="sum",before="sum",after="sum")))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    accounts()
    cases()

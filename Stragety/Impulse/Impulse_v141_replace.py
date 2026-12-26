# 离线回放 python Stragety/Impulse/Impulse_v141_replace.py。无实盘入口，见 V141.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 10点3至90元、涨跌绝对值低于9.3%、有量、20日成交额中位至少1亿。
# 排除事后贡献前一或前五，另用截至2023年末前五只从2024年新信号开始排除，按原排名补足，V137到期退出。
import argparse
import pandas as pd
from main_data import ROOT
from breadth_core import market
from validation_core import check_lock
from event_core import schedule
from replacement_core import eligible_events,replace,leaders
from risk_replay_core import paths,compare,BASE

OUT = ROOT/"v141"


def lists(pool):
    folder = ROOT/"v138/strict/10"/pool/"1_long"
    detail = pd.read_csv(folder/"holdings.csv",dtype={"code":str})
    winners = leaders(detail,"2026-08-06")[:5]
    past = leaders(detail,"2023-12-31")[:5]
    assert winners==pd.read_csv(folder/"stock.csv",dtype={"code":str}).code.head(5).tolist()
    return {"full1":winners[:1],"full5":winners,"prior5":past,"late5":winners}


def inspect(m,plans,x,arm,names,changes):
    first = min((e["first"] for e in changes),default="9999")
    row = compare(m,plans,x,OUT,arm,first)
    folder = OUT/arm/x.flat_rule/str(x.window)/x.pool/x.key
    purchases = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    if arm in ("full1","full5"):
        assert not purchases.code.isin(names).any()
    else:
        assert first>="2024-01-01"
        assert not purchases[(purchases.date>=first)&(purchases.side>0)].code.isin(names).any()
    old = pd.read_csv(BASE/x.flat_rule/str(x.window)/x.pool/x.key/"daily.csv",index_col="day")
    new = pd.read_csv(folder/"daily.csv",index_col="day")
    old23 = old.nav.loc[:"2023-12-31"].iloc[-1]
    new23 = new.nav.loc[:"2023-12-31"].iloc[-1]
    if arm=="prior5":
        assert old23==new23
    row.update(excluded=" ".join(names),changes=len(changes),first=first,
               delta=row["cagr"]-x.cagr,base_later=old.nav.iloc[-1]/old23-1,later=new.nav.iloc[-1]/new23-1)
    return row


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--late-only",action="store_true",help="rerun the same-start supplementary arm")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    base = paths()
    results = []
    for label in "ABCDEF":
        m = market(label)
        labels = schedule(m)
        events = eligible_events(m,labels)
        assert len(events)==61 and len([d for d in events if d>="2021"])==60
        for arm,names in lists(label).items():
            if args.late_only and arm!="late5":
                continue
            cutoff = "2024-01-01" if arm in ("prior5","late5") else "2020-01-01"
            plans,changes = replace(labels,events,set(names),cutoff)
            directory = OUT/arm/label
            directory.mkdir(parents=True,exist_ok=True)
            plans.to_csv(directory/"targets.csv")
            pd.DataFrame(changes).to_csv(directory/"changes.csv",index=False)
            for x in base[base.pool==label].itertuples():
                results.append(inspect(m,plans,x,arm,names,changes))
            frame = pd.DataFrame(results)
            if arm=="late5":
                frame[frame.arm=="late5"].to_csv(OUT/"late.csv",index=False)
            else:
                frame[frame.arm!="late5"].to_csv(OUT/"results.csv",index=False)

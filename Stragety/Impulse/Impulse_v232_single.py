# 离线名单核查 python Stragety/Impulse/Impulse_v232_single.py。无交易入口，见V232.md。
# 单池T−11取已知十日收益和波动两榜较好名次前三分之一，T−1只补20日波动前十。
# 对比前夜一次准备。核对10点急跌优先五股12日、急涨五股3日，不变更信号与资格要求。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS
from formation_window_core import LAST
from lead_order_core import combine
from main_data import ROOT
from omission_core import load
from single_watch_core import forecast

OUT = ROOT/"v232"
METHODS = ("start","update","late","equal")


def signals(pool):
    records = []
    for rule in ("strict","sell"):
        log = pd.read_csv(ROOT/"v193"/pool/rule/"minutes.csv",index_col="day",keep_default_na=False)
        fresh = ((log["mode"]=="jump")&(log.left==2))|((log["mode"]=="dip")&(log.left==11))
        records.append(log.loc[fresh,["mode","picks"]])
    pd.testing.assert_frame_equal(*records)
    assert len(records[0])==60 and records[0].index[0]=="2021-01-06"
    return records[0].iloc[1:]


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    assert len(m.codes)==1+dict(E=134,F=123).get(pool,105)
    rows = []
    history = {}
    for day,stamp,previous,orders,first,last in forecast(m):
        stage = "common" if day<=LAST else "later"
        initial = len(orders["start"])
        added = len(orders["update"])-initial
        for method,names in orders.items():
            night = {"start":0,"update":added,"late":initial,"equal":initial+added}[method]
            rows.append(dict(pool=pool,stage=stage,day=day,stamp=stamp,previous=previous,
                             method=method,night=night,size=len(names),watch=" ".join(names)))
        history[day] = (orders,first,last)
    daily = pd.DataFrame(rows)
    assert len(daily)==1345*4 and not daily.duplicated(["day","method"]).any()
    daily.to_csv(OUT/(pool+".csv"),index=False)
    old = pd.read_csv(ROOT/"v185/events.csv",keep_default_na=False)
    ref = old[(old.pool==pool)&(old.method=="projected")&(old.k==10)].set_index(["day","lead"])
    events = []
    for day,record in signals(pool).iterrows():
        data,first,last = history[day]
        for lead,ranks in ((11,first),(1,last)):
            check = ref.loc[(day,lead)]
            assert check.watch.split()==combine(ranks,10) and check.picks==record.picks
        mode = record["mode"]
        actual = record.picks.split()
        assert inputs.ranking[day][:5]==actual and len(set(actual))==5
        for method,watch in data.items():
            missed = [c for c in actual if c not in watch]
            stage = "common" if day<=LAST else "later"
            events.append(dict(pool=pool,stage=stage,day=day,mode=mode,method=method,hit=5-len(missed),
                               complete=int(not missed),missed=" ".join(missed),size=len(watch),
                               depths=" ".join(str(last[mode].index(c)+1) for c in missed),
                               target=record.picks))
    return events


def summarize(events):
    records = pd.concat([pd.read_csv(OUT/(p+".csv")) for p in POOLS])
    keys = ["pool","stage","method"]
    actual = events.groupby(keys)
    summary = actual[["hit","complete"]].sum()
    summary["sessions"] = actual.size()
    summary["dip_lost"] = (5-events.hit).where(events["mode"]=="dip",0).groupby([events[c] for c in keys]).sum()
    summary["jump_lost"] = 5*summary.sessions-summary.hit-summary.dip_lost
    workload = records.groupby(keys).agg(days=("day","size"),night=("night","sum"),mean=("night","mean"),
                                    maximum=("night","max"),size=("size","mean"))
    summary = summary.join(workload,validate="one_to_one")
    assert len(summary)==40
    assert ((summary.sessions==43)&(summary.days==996)).sum()==20
    assert ((summary.sessions==16)&(summary.days==349)).sum()==20
    assert not events.duplicated(["pool","day","method"]).any()
    events.to_csv(OUT/"events.csv",index=False)
    events[(events.hit<5)&(events.method=="update")].to_csv(OUT/"misses.csv",index=False)
    summary.to_csv(OUT/"summary.csv")
    print(summary.xs("update",level="method").round(3).to_string())
    print(summary.groupby(["stage","method"])[["hit","complete","dip_lost","jump_lost","night"]].sum())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        summarize(pd.DataFrame([e for part in workers.map(run,POOLS) for e in part]))

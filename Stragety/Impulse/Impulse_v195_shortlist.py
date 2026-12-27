# 离线回放 python Stragety/Impulse/Impulse_v195_shortlist.py。无实盘入口，见V195.md。
# 周前20日已知收益预排5日两榜前10并集。10点510300十日跌超4%优先高波动五股持12日，
# 三日涨超2.5%取滞后动量五股持3日。限表时按原10点排序递补至五只，跨周不换。
# 3至90元、有量、绝对涨跌低于9.3%、20日成交额中位至少1亿。急跌半仓三日确认才加仓，
# 普通新买限25%，纯退出最多60分钟。新增股份按上市日释放。两套一价卖出，逐分钟回放。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
from capital_core import POOLS
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from omission_core import CASH,load
from paper_session_core import generate
from weekly_order_core import prepare

OUT = ROOT/"v195"
VARIANTS = ("full","week","control","dip_only","jump_only")


def build(inputs,variant,events):
    origin,_,rounds = inputs.experiment
    plans = origin.copy()
    plans.index = plans.index.strftime("%Y-%m-%d")
    m = inputs.market
    schedule = {d:dict(mode="cash",event=None,targets=[]) for d in plans.index}
    audit = []
    for day,mode,i,n,hold in rounds:
        e = events.loc[day]
        start = m.days.get_loc(e["asof"])+1
        assert e["asof"]<e.week_start<=day and e["mode"]==mode
        assert start+e.lead-1==m.days.get_loc(day) and start>=20
        prior = prepare(m.codes,m.close[start-20:start],m.reference[start-20:start],5)
        original = inputs.ranking[day]
        restricted = variant in ("week","control",mode+"_only")
        key = "control" if variant=="control" else "week"
        watch = set(prior[key]) if restricted else set(m.codes[1:])
        eligible = [c for c in original if c in watch]
        assert len(set(eligible))==len(eligible)>=5,(m.pool,variant,day,eligible)
        assert e.picks.split()==original[:5]
        missing = [c for c in original[:5] if c not in watch]
        added = [c for c in eligible[:5] if c not in original[:5]]
        assert missing==(e[key+"_miss"].split() if restricted else []) and len(missing)==len(added)
        assert plans.iloc[i:i+n].values.tolist()==[original[:5]]*n
        plans.iloc[i:i+n] = [eligible[:5]]*n
        for d in plans.index[i:i+n]:
            assert not schedule[d]["targets"]
            schedule[d] = dict(mode=mode,event=day,targets=eligible[:5])
        audit.append(dict(pool=m.pool,variant=variant,day=day,mode=mode,asof=e["asof"],size=len(watch),
                          eligible=len(eligible),picks=" ".join(eligible[:5]),lost=" ".join(missing),
                          added=" ".join(added),changed=len(added),end=plans.index[i+n-1]))
    assert len(audit)==60 and len(schedule)==1355
    return plans,schedule,audit


def compare(path,reference):
    for key in ("fills","orders","daily"):
        def read(folder):
            return pd.read_csv(folder/(key+".csv"),dtype={"code":str})
        result = read(path)
        if key=="daily":
            assert result.iloc[:2].nav.eq(CASH).all() and result.iloc[:2].targets.eq(0).all()
            result = result.iloc[2:].reset_index(drop=True)
        pd.testing.assert_frame_equal(result,read(reference),rtol=0,atol=1e-7,check_dtype=False)


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    data = pd.read_csv(ROOT/"v186/events.csv",keep_default_na=False)
    events = data[data.pool==pool].set_index("day")
    stats = []
    all_events = []
    for variant in VARIANTS:
        plans,schedule,decisions = build(inputs,variant,events)
        all_events.extend(decisions)
        for rule in ("strict","sell"):
            dest = OUT/pool/variant/rule
            dest.mkdir(exist_ok=True,parents=True)
            with TemporaryDirectory(dir=dest) as tmp:
                tables,counts = generate(Path(tmp)/"account.db",m,schedule,"limited",capital=CASH,
                                         flat_rule=rule,verified_listings=True)
            for name,frame in tables.items():
                frame.to_csv(dest/(name+".csv"),index=False)
            counts.to_csv(dest/"minutes.csv",index=False)
            ref = ROOT/"v193"/pool/rule
            old = pd.read_csv(ref/"minutes.csv")
            for col in ("decide","positive","exposure"):
                assert counts[col].tolist()[2:]==old[col].tolist()
            if variant=="full" or not sum(d["changed"] for d in decisions):
                compare(dest,ref)
            arrays,ledger = account_window(pool,inputs.cache,inputs.marks,m.days,inputs.grid,dest,plans,CASH)
            nav = np.r_[CASH,arrays["nav"]]
            close = np.r_[CASH,ledger.close]
            assert abs(close[-1]-nav[-1])<1e-6
            years = (m.days[-1]-m.days[m.days.get_loc(plans.index[0])-1]).days/365.25
            early = close[sum(plans.index<"2024")]
            daily = tables["daily"]
            legs = tables["fills"]
            stats.append(dict(pool=pool,rule=rule,variant=variant,nav=nav[-1],annual=(nav[-1]/CASH)**(1/years)-1,
                              minute_dd=drawdown(nav)[3],close_dd=drawdown(close)[3],
                              largest=(arrays["largest"]/arrays["nav"]).max(),before=early/CASH-1,after=nav[-1]/early-1,
                              changed=sum(d["changed"] for d in decisions),missing=daily.missing.sum(),
                              blocked=daily.blocked.sum(),stranded=daily.stranded.sum(),orders=len(tables["orders"]),
                              fills=len(legs),fees=legs.fee.sum(),gross=(legs.qty.abs()*legs.price).sum()))
            print(pool,variant,rule,round(nav[-1],2),flush=True)
    return stats,all_events


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        cases = list(workers.map(run,POOLS))
    results = pd.DataFrame([r for group,_ in cases for r in group])
    signals = pd.DataFrame([r for _,group in cases for r in group])
    assert len(results)==50 and len(signals)==1500
    assert not signals.duplicated(["pool","variant","day"]).any()
    results.to_csv(OUT/"summary.csv",index=False)
    signals.to_csv(OUT/"targets.csv",index=False)

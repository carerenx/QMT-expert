# 离线核验 python Stragety/Impulse/Impulse_v182_standby.py。无实盘入口，见V182.md。
# 仅复现原历史对照，旧账本未限制新增股份上市日期。修正路径见V193.md。
# 仅对已确认空仓的新模拟账户，最多40日双源方向还原等待计时，不唯一即停止。到期后10点宽基十日跌超4%
# 优先取20日高波动五股持12日，三日涨超2.5%取滞后动量五股持3日。有量、3至90元、绝对涨跌低于9.3%、
# 20日成交额中位至少1亿。急跌先半预算，两起点第三日均转正才在第四日差额追加，普通新买限25%，纯退出60分钟。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from capital_core import POOLS,folder
from main_data import ROOT
from omission_core import CASH,REFERENCES,load
from paired_replay_core import simulate

OUT = ROOT/"v182"


def verify(tables,source,day,end,targets,count):
    daily = tables["daily"]
    minutes = tables["minutes"]
    idle = daily[daily.day<day]
    assert len(idle)>=count and idle.cash.eq(CASH).all() and idle.nav.eq(CASH).all()
    assert idle.targets.eq(0).all() and idle.due.eq(0).all() and not idle.stranded.any()
    assert minutes.initial.eq(count).all()
    assert minutes.standby.tolist()==[max(count-i-1,0) for i in range(len(minutes))]
    assert minutes.loc[minutes.day<day,"orders"].sum()==0
    assert minutes.loc[minutes.day>=day,"picks"].tolist()==targets.loc[day:end,"picks"].tolist()
    for key in ("orders","fills","daily"):
        frame = tables[key].copy()
        if key=="daily":
            frame = frame[frame.day>=day].reset_index(drop=True)
        else:
            frame["date"] = frame.date.dt.strftime("%Y-%m-%d")
            assert frame.date.min()>=day
        old = pd.read_csv(source/(key+".csv"),dtype={"code":str})
        old = old[old.iloc[:,0]<=end].reset_index(drop=True)
        pd.testing.assert_frame_equal(frame,old,check_dtype=False,rtol=0,atol=1e-7)


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    dest = OUT/"checks"/pool
    scenarios = pd.read_csv(ROOT/"v180/dates.csv")
    cases = scenarios[scenarios.advance>0]
    reference = pd.read_csv(ROOT/"v181/recovery.csv",index_col="day")
    goals = pd.read_csv(ROOT/"v177"/pool/"strict/minutes.csv",index_col="day",keep_default_na=False)
    results = []
    assert len(cases)==132
    for item in cases.itertuples():
        first = item.first
        hold = int(goals.loc[item.wait,"left"])+1
        assert hold in (3,12)
        end = str(m.days[m.days.get_loc(item.wait)+hold].date())
        for rule in REFERENCES:
            with TemporaryDirectory(dir=dest) as tmp:
                path = Path(tmp)/"paired.db"
                try:
                    tables = simulate(path,m,rule,first,through=end,recover=True,listing_policy="legacy")
                except ValueError as exc:
                    if str(exc)!="unresolved countdown" or path.exists() or reference.loc[first,"resolved"]:
                        raise
                    results.append(dict(pool=pool,rule=rule,first=first,status="unresolved"))
                    continue
            assert reference.loc[first,"resolved"]
            count = int(reference.loc[first,"ref"])
            source = folder(ROOT/"v180"/rule,item.wait,CASH,pool,"1_long")
            verify(tables,source,item.wait,end,goals,count)
            results.append(dict(pool=pool,rule=rule,first=first,status="verified",initial=count,wait=item.wait,
                                days=len(tables["daily"]),before=int((tables["daily"].day<item.wait).sum()),
                                orders=len(tables["orders"]),fills=len(tables["fills"]),
                                repeats=tables["minutes"].repeats.sum(),refill=tables["minutes"].refill.sum(),
                                end=end,nav=tables["daily"].nav.iloc[-1]))
        if len(results)%40==0:
            print("progress",pool,len(results),flush=True)
    frame = pd.DataFrame(results)
    assert len(frame)==264 and (frame.status=="verified").sum()==256
    frame.to_csv(dest/"accounts.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    groups = [pd.read_csv(OUT/"checks"/pool/"accounts.csv") for pool in POOLS]
    accounts = pd.concat(groups,ignore_index=True)
    assert not accounts.duplicated(["pool","rule","first"]).any()
    assert accounts.groupby("first").status.nunique().eq(1).all()
    accounts.to_csv(OUT/"accounts.csv",index=False)
    print(accounts.groupby("status").size().to_string())

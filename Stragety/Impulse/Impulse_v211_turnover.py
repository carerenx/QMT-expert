# 离线分钟核查 python Stragety/Impulse/Impulse_v211_turnover.py。无交易、联网或补下载，见V211.md。
# 2020年末指数内按年成交额取98、外7，与原105、合成及补七比较。十点510300十日跌超4%优先
# 高波动五股12日，三日涨超2.5%滞后动量五股3日。20日成交额中位至少一亿、价格3至90元、
# 有量且绝对涨跌低于9.3%。急跌先半预算确认后追加，普通新买限25%，无目标退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
from formation_window_core import FIRST,LAST,LABELS,market,members
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from paired_replay_core import simulate

OUT = ROOT/"v211"
CASH = 50000


def same(pool,rule,folder):
    for name in ("daily","minutes","orders","fills"):
        key = name+".csv"
        raw = pd.read_csv(ROOT/"v193"/pool/rule/key,dtype={"code":str},keep_default_na=False)
        label = "date" if "date" in raw else "day"
        actual = pd.read_csv(folder/key,dtype={"code":str},keep_default_na=False)
        pd.testing.assert_frame_equal(actual,raw[raw[label]<=LAST],check_dtype=False,rtol=0,atol=1e-6)


def run(pool):
    (OUT/pool).mkdir(exist_ok=True,parents=True)
    m,cache,marks,grid = market(pool,OUT)
    rows = []
    first = None
    for rule in ("strict","sell"):
        folder = OUT/pool/rule
        folder.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=folder) as tmp:
            frames = simulate(Path(tmp)/"account.db",m,rule,FIRST)
        for name,table in frames.items():
            table.to_csv(folder/(name+".csv"),index=False)
        if pool!="turnover":
            same(pool,rule,folder)
        ledger = frames["daily"].set_index("day")
        log = frames["minutes"]
        goals = pd.DataFrame([r.split() if r else ["cash"]*5 for r in log.picks],index=log.day)
        arrays,_ = account_window(pool,cache,marks,m.days,grid,folder,goals,CASH)
        path = np.r_[CASH,arrays["nav"]]
        np.testing.assert_allclose(path[241::241],ledger.nav,rtol=0,atol=1e-6)
        last = ledger.iloc[-1]
        assert ledger.index[-1]==LAST and ledger.index[0]==FIRST
        assert last.targets==last.stranded==last.due==0 and abs(last.cash-path[-1])<1e-6
        fresh = ((log["mode"]=="dip")&(log.left==11))|((log["mode"]=="jump")&(log.left==2))
        events = log.loc[fresh,["day","mode","picks"]].copy()
        if first is None:
            first = events
        else:
            pd.testing.assert_frame_equal(first,events)
        years = (pd.Timestamp(LAST)-pd.Timestamp("2020-12-31")).days/365.25
        rows.append(dict(pool=pool,rule=rule,cash=last.cash,annual=(last.cash/CASH)**(1/years)-1,
                         minute_dd=drawdown(path)[3],orders=len(frames["orders"]),fills=len(frames["fills"]),
                         fees=log.fees.sum(),missing=ledger.missing.sum(),stranded=ledger.stranded.sum(),
                         recent=last.cash/ledger.loc[:"2023-12-31"].nav.iloc[-1]-1))
        print(rows[-1],flush=True)
    return rows,first


def compare(events):
    original = events["original"].set_index("day")
    rows = []
    for pool,other in events.items():
        current = other.set_index("day")
        assert original["mode"].equals(current["mode"])
        names = set(members(pool))
        for item in original.itertuples():
            day = item.Index
            target = set(item.picks.split())
            picked = set(current.at[day,"picks"].split())
            assert len(target)==len(picked)==5 and picked<=names
            rows.append(dict(pool=pool,day=day,mode=item.mode,inside=len(names&target),
                             actual=len(picked&target),full=target==picked,picks=current.at[day,"picks"],
                             displaced=" ".join(sorted((names&target)-picked))))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(run,LABELS))
    table = pd.DataFrame([r for rows,_ in results for r in rows])
    table.to_csv(OUT/"risk.csv",index=False)
    coverage = compare({p:result[1] for p,result in zip(LABELS,results,strict=True)})
    coverage.to_csv(OUT/"coverage.csv",index=False)
    print(coverage.groupby("pool")[["inside","actual","full"]].sum())

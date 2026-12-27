# 离线研究 python Stragety/Impulse/Impulse_v219_blend.py。无实盘入口，见V219.md。
# 2020年末两表并集内以年成交额、V85合成分名次相加取指数内98，外加成交额前七。
# 十点510300十日跌超4%取高波动五只12日，三日涨超2.5%取滞后动量五只3日。急跌半预算，确认后追加。
# 价格3至90元、有量、涨跌绝对值低于9.3%、20日成交额中位至少1亿。新买上限25%，卖出最长60分钟。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
from formation_window_core import FIRST,LAST,checked_market
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from paired_replay_core import simulate
from rank_union_core import formation,compare

OUT = ROOT/"v219"
CASH = 50000


def run(label):
    names = pd.read_csv(OUT/"members.csv",dtype=str)[label].tolist()
    dest = OUT/label
    dest.mkdir(exist_ok=True)
    m,cache,marks,grid = checked_market(label,OUT,sorted(names))
    rows = []
    for rule in ("strict","sell"):
        folder = dest/rule
        folder.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=folder) as tmp:
            frames = simulate(Path(tmp)/"account.db",m,rule,FIRST,capital=CASH,through=LAST)
        for key,frame in frames.items():
            path = folder/(key+".csv")
            frame.to_csv(path,index=False)
            if label!="blend":
                assert path.read_bytes()==(ROOT/"v211"/label/rule/path.name).read_bytes(),path
        log = frames["minutes"].set_index("day")
        ledger = frames["daily"].set_index("day")
        goals = pd.DataFrame([s.split() if s else ["cash"]*5 for s in log.picks],index=log.index)
        arrays,record = account_window(label,cache,marks,m.days,grid,folder,goals,CASH)
        nav = np.r_[CASH,arrays["nav"]]
        np.testing.assert_allclose(record.close,ledger.nav,rtol=0,atol=1e-6)
        last = ledger.iloc[-1]
        assert ledger.index[0]==FIRST and ledger.index[-1]==LAST and last.nav==last.cash
        assert last.stranded==last.due==last.targets==0
        years = (pd.Timestamp(LAST)-pd.Timestamp("2020-12-31")).days/365.25
        pivot = ledger.loc[:"2023-12-31"].nav.iloc[-1]
        rows.append(dict(pool=label,rule=rule,cash=last.cash,annual=(last.cash/CASH)**(1/years)-1,
                         minute_dd=drawdown(nav)[3],orders=log.orders.sum(),fills=log.fills.sum(),
                         fees=log.fees.sum(),missing=ledger.missing.sum(),stranded=ledger.stranded.sum(),
                         recent=last.cash/pivot-1,early=pivot/CASH-1))
    return rows


def events(label):
    base = ROOT/"v211" if label=="original" else OUT
    groups = []
    for rule in ("strict","sell"):
        log = pd.read_csv(base/label/rule/"minutes.csv",index_col="day",keep_default_na=False)
        fresh = ((log["mode"]=="jump")&(log.left==2))|((log["mode"]=="dip")&(log.left==11))
        groups.append(log.loc[fresh,["mode","picks"]])
    assert len(groups[0])==44
    pd.testing.assert_frame_equal(*groups)
    return groups[0]


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    ranking,members = formation()
    ranking.to_csv(OUT/"ranking.csv")
    members.to_csv(OUT/"members.csv",index=False)
    with ProcessPoolExecutor(max_workers=3) as workers:
        risk = pd.DataFrame([r for result in workers.map(run,members.columns) for r in result])
    risk.to_csv(OUT/"risk.csv",index=False)
    reference = events("original")
    base = events("turn7")
    source = set(pd.read_csv(Path(__file__).with_name("original105.csv"),dtype=str).code)
    assert len(source)==105
    tables = []
    for label in members:
        names = set(members[label])
        result = compare(reference,base,events(label),names)
        tables.append(result.assign(pool=label,shared=len(source&names)))
    coverage = pd.concat(tables,ignore_index=True)
    coverage.to_csv(OUT/"coverage.csv",index=False)
    print(risk.to_string(index=False))
    print(coverage.groupby(["pool","mode","shared"])[["inside","actual","full","gain","loss","different"]].sum())

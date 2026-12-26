"""Paired V137 cash accounts for offline risk studies. No live operations."""
from types import SimpleNamespace
import numpy as np
import pandas as pd
from main_data import ROOT
from delayed_core import run
from exit_core import separate
from rematch_core import Router
from check_rematch136 import check

BASE = ROOT/"v137"


def paths():
    base = pd.read_csv(BASE/"results.csv")
    assert len(base)==48 and not base.duplicated(["pool","flat_rule","window","key"]).any()
    assert set(base.pool)==set("ABCDEF")
    return base


def stats(daily):
    nav = np.r_[30000.,daily.nav.to_numpy()]
    total = (daily.nav-daily.cash-daily.due)/daily.nav
    return dict(dd=min(nav/np.maximum.accumulate(nav)-1),miss=int(daily.missing.gt(0).sum()),
                held=total.mean(),target_exposure=total[daily.targets>0].mean())


def compare(m,plans,x,output,arm,first,limits=None,source=BASE,shortage=None):
    assert plans.index.equals(m.days[m.days.year>=2021]) and len(plans)==1355
    router = Router(x.window,early=True)
    folder = output/arm/x.flat_rule/str(x.window)
    row = run(m,x.stress,"long",plans,folder,separate,lambda names:not names,flat_rule=x.flat_rule,
              router=router,limits=limits,shortage=shortage)
    assert not router.audit and row["key"]==x.key
    original = source/x.flat_rule/str(x.window)/x.pool/x.key
    path = folder/m.pool/x.key
    fills = pd.DataFrame(router.trades,columns="date code start minute qty price fee detail".split())
    fills.to_csv(path/"fills.csv",index=False)
    before = pd.read_csv(original/"daily.csv",index_col="day")
    after = pd.read_csv(path/"daily.csv",index_col="day")
    assert before.index.equals(after.index)
    pd.testing.assert_frame_equal(before[before.index<first],after[after.index<first],check_exact=True)
    if first=="9999":
        for name in ("orders.csv","daily.csv","fills.csv"):
            assert (original/name).read_bytes()==(path/name).read_bytes()
    assert abs(x.final-before.nav.iloc[-1])<1e-5
    row.update(arm=arm,window=x.window,flat_rule=x.flat_rule,relative=row["final"]/x.final-1,
               fees=fills.fee.sum(),base_fees=x.fees,base_attempts=x.attempts,base_cagr=x.cagr)
    audit = check(m,SimpleNamespace(**row),output/arm,x.window,source=source)
    row.update(min_cash=audit["low"],executions=audit["executions"])
    for prefix,frame in [("base_",before),("",after)]:
        metrics = stats(frame)
        row[prefix+"missing_stocks"] = int(frame.missing.sum())
        row[prefix+"one"] = int(((frame.targets==5)&(frame.missing==4)).sum())
        row[prefix+"none"] = int(((frame.targets==5)&(frame.missing==5)).sum())
        assert abs(metrics["dd"]-(x.dd if prefix else row["dd"]))<1e-8
        row.update({prefix+k:v for k,v in metrics.items()})
        early = frame.loc[:"2025-12-31"]
        row[prefix+"dd25"] = stats(early)["dd"]
        row[prefix+"nav25"] = early.nav.iloc[-1]
        row[prefix+"turnover"] = (pd.read_csv((original if prefix else path)/"fills.csv")
                                .eval("abs(qty)*price",engine="python").sum())
    return row

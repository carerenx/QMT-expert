# 离线核验 python Stragety/Impulse/check_launch178.py。无实盘入口，见V178.md。
# 仅复现原历史对照，旧账本未限制新增股份上市日期。修正路径见V193.md。
# 以V177双源模拟从各首日逐日重算首月申报、成交和日账，再核对信号与前后期末分解。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
from capital_core import POOLS,folder,compare
from main_data import ROOT
from omission_core import CASH,REFERENCES,load
from paired_replay_core import simulate

OUT = ROOT/"v178"


def run(pool):
    dest = OUT/"checks"/pool
    inputs = load(pool,OUT/"independent")
    rows = pd.read_csv(dest/"results.csv",dtype={"start":str})
    signals = pd.read_csv(dest/"signals.csv",dtype={"start":str})
    assert len(rows)==6 and not rows.duplicated(["start","flat_rule"]).any()
    assert rows.capital.eq(CASH).all() and rows.stress.all()
    assert rows["first"].eq("2021-01-04").all() and rows["last"].eq("2026-08-06").all()
    assert np.allclose(rows.final/CASH,(1+rows.january)*(1+rows.subsequent),rtol=0,atol=1e-9)
    assert np.allclose(rows.final/CASH,(1+rows.before)*(1+rows.after),rtol=0,atol=1e-9)
    refs = rows[rows.start=="20210106"].set_index("flat_rule")
    out = []
    for start,group in rows.groupby("start"):
        first = str(pd.Timestamp(start).date())
        frame = pd.read_csv(dest/(start+"_targets.csv"),dtype=str,index_col=0)
        assert frame.loc[frame.index<first].eq("cash").all().all()
        jan = frame.loc[first:"2021-01-31"]
        sig = signals[signals.start==start]
        later = sig[sig.day>"2021-01-31"]
        original = signals[(signals.start=="20210106")&(signals.day>"2021-01-31")]
        pd.testing.assert_frame_equal(later.drop(columns="start").reset_index(drop=True),
                                      original.drop(columns="start").reset_index(drop=True))
        for item in group.itertuples():
            rule = item.flat_rule
            ref = refs.loc[rule]
            with TemporaryDirectory(dir=dest) as temp:
                tmp = Path(temp)
                tables = simulate(tmp/"account.db",inputs.market,rule,first,through=jan.index[-1],listing_policy="legacy")
                for name,table in tables.items():
                    table.to_csv(tmp/(name+".csv"),index=False)
                compare(folder(OUT/rule,start,CASH,pool,item.key),tmp,jan.index)
            assert tables["minutes"].picks.tolist()==[" ".join(c for c in row if c!="cash") for row in jan.values]
            assert abs(tables["daily"].nav.iloc[-1]/CASH-1-item.january)<1e-9
            book = pd.read_csv(folder(OUT/rule,start,CASH,pool,item.key)/"daily.csv")
            assert abs(book.nav[book.day<"2024-01-01"].iloc[-1]/CASH-1-item.before)<1e-9
            if start!="20210106":
                total = item.final/ref.final-1
                early = (1+item.january)/(1+ref.january)-1
                late = (1+item.subsequent)/(1+ref.subsequent)-1
                assert abs((1+total)-(1+early)*(1+late))<1e-9
                out.append(dict(pool=pool,start=start,rule=rule,jan=early,later=late,total=total,
                                delta_annual=item.cagr-ref.cagr,delta_dd=item.minute_dd-ref.minute_dd,
                                delta_fees=item.fees-ref.fees,delta_lost=item.lost-ref.lost,
                                delta_early=item.before-ref.before,delta_late=item.after-ref.after))
    print("verified",pool,flush=True)
    return out


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        groups = list(workers.map(run,POOLS))
    summary = pd.DataFrame([row for group in groups for row in group])
    assert len(summary)==20
    summary.to_csv(OUT/"pairs.csv",index=False)

# 离线核验 python Stragety/Impulse/check_skip199.py。独立重建结清段和按比例剔除的误差。见V199.md。
import pandas as pd
from main_data import ROOT
from omission_core import CASH

OUT = ROOT/"v199"
KEYS = ["pool","rule"]


def compare():
    prior = pd.read_csv(ROOT/"v198/blocks.csv")
    baseline = prior[prior.variant=="full"]
    data = pd.read_csv(OUT/"summary.csv")
    for item in data.itertuples():
        scope = baseline[(baseline.pool==item.pool)&(baseline.rule==item.rule)]
        assert len(scope)==52 and scope.loc[scope.gain.idxmax(),"first"]=="2024-09-13"
        path = OUT/item.pool/item.rule
        daily = pd.read_csv(path/"daily.csv",index_col="day")
        fills = pd.read_csv(path/"fills.csv",dtype={"code":str})
        original = pd.read_csv(ROOT/"v193"/item.pool/item.rule/"fills.csv",dtype={"code":str})
        before = float(CASH)
        scale = 1.
        total = 0.
        for event in scope.itertuples():
            day = event.end
            row = daily.loc[day]
            assert row.targets==row.stranded==row.due==0 and abs(row.cash-row.nav)<1e-5
            amount = row.cash-before
            if event.first=="2024-09-13":
                assert abs(amount)<1e-5
                scale = before/event.cash
            if event.first<item.resume:
                assert abs(row.cash-scale*event.cash)<1e-5
            else:
                old = original[original.date.between(event.first,day)]
                new = fills[fills.date.between(event.first,day)]
                assert not new.empty and not old.empty
                error = amount-event.change*scale
                total += error
                assert abs(row.cash-scale*event.cash-total)<1e-5
                yield dict(pool=item.pool,rule=item.rule,first=event.first,end=day,
                           error=error,cumulative=total,expected_gain=event.change*scale,actual_gain=amount,
                           previous_fills=len(old),new_fills=len(new),old_qty=old.qty.abs().sum(),new_qty=new.qty.abs().sum())
            before = row.cash
        assert abs(item.error-total)<1e-5
        assert abs(item.cash-before)<1e-5 and abs(item.simple-scale*item.base)<1e-5


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    results = pd.DataFrame(compare())
    assert results.groupby(KEYS).size().nunique()==1
    results.to_csv(OUT/"drift.csv",index=False)
    print(results.loc[results.error.abs().groupby([results.pool,results.rule]).idxmax(),
                      ["pool","rule","first","error"]].to_string(index=False))

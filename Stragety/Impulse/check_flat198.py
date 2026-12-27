# 离线复核 python Stragety/Impulse/check_flat198.py。由逐信号净贡献独立对平结清段及尾段，见V198.md。
import numpy as np
import pandas as pd
from main_data import ROOT
from omission_core import CASH

OUT = ROOT/"v198"
KEYS = ["pool","rule","variant"]


def earnings():
    ref = pd.read_csv(ROOT/"v194/seats.csv",dtype={"code":str})
    full = ref.groupby(["pool","rule","day"]).pnl.sum()
    nightly = pd.read_csv(ROOT/"v197/seats.csv",dtype={"code":str})
    changes = pd.read_csv(ROOT/"v195/contributions.csv")
    weekly = changes[changes.variant=="week"].set_index(["pool","rule","day"])
    week = full+weekly.added_pnl-weekly.removed_pnl+weekly.shared_delta
    night = nightly.groupby(["pool","rule","day"]).new.sum()
    assert full.index.equals(week.index) and week.index.equals(night.index) and len(full)==600
    return pd.concat({"full":full,"night":night,"week":week},names=["variant"]).reorder_levels(KEYS+["day"]).sort_index()


def check():
    info = pd.read_csv(OUT/"summary.csv").set_index(KEYS)
    ledger = pd.read_csv(OUT/"blocks.csv")
    flat = pd.read_csv(OUT/"calendar.csv",index_col="day").flat
    events = earnings()
    pivots = []
    expected = flat[flat & ~flat.shift(fill_value=True)].index.tolist()
    stock = pd.read_csv(OUT/"inventory.csv",dtype={"code":str})
    values = stock.groupby(KEYS).unrealized.sum()
    for keys,frame in ledger.groupby(KEYS):
        stats = info.loc[keys]
        assert list(frame.end)==expected and stats.cutoff==flat[flat].index[-1]
        assert abs(stats.floating-values.loc[keys])<1e-5
        gains = events.loc[keys]
        assert sum(frame.names.str.split().tolist(),[])+[stats["tail"]]==list(gains.index)
        last = CASH
        for row in frame.itertuples():
            names = row.names.split()
            assert names[0]==row.first and len(names)==row.events
            delta = gains.loc[names].sum()
            assert abs(last-row.opening)<1e-5 and abs(last+delta-row.cash)<1e-5
            assert abs(delta/last-row.gain)<1e-9
            last += delta
        assert abs(last-stats.cash)<1e-5 and abs(gains.iloc[-1]-stats.floating)<1e-5
        assert abs(last+gains.iloc[-1]-stats.final)<1e-5
        best = frame.loc[frame.gain.idxmax()]
        worst = frame.loc[frame.gain.idxmin()]
        rest = np.prod(1+frame.drop(best.name).gain)
        assert abs(rest-1-stats.omit_best)<1e-9
        initial = frame[frame.end<"2024"].iloc[-1]
        pivots.append(dict(zip(KEYS,keys),best_start=best["first"],best_end=best.end,
                           worst_start=worst["first"],worst_end=worst.end,early_last=initial.end,
                           early_cash=initial.cash,early=initial.cash/CASH-1,later=last/initial.cash-1,
                           later_without_best=last/initial.cash/(1+best.gain)-1 if best.end>initial.end else None))
    pivot = pd.DataFrame(pivots).set_index(KEYS)
    assert len(pivot)==30
    pivot.to_csv(OUT/"phases.csv")
    comparisons = []
    for variant in ("week","night"):
        initial = info.xs("full",level=2)
        group = info.xs(variant,level=2)
        for pair,r in group.iterrows():
            base = initial.loc[pair]
            closed = r.cash-base.cash
            end = r.final-base.final
            floated = r.floating-base.floating
            assert abs(closed+floated-end)<1e-5
            comparisons.append(dict(pool=pair[0],rule=pair[1],variant=variant,closed=closed,
                                    tail_change=floated,final=end,flip=closed*end<0))
    result = pd.DataFrame(comparisons)
    result.to_csv(OUT/"delta.csv",index=False)
    print(pivot.best_start.value_counts())
    print(result.groupby("variant").flip.sum())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    check()

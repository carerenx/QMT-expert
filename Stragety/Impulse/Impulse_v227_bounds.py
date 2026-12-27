# 离线核验 python Stragety/Impulse/Impulse_v227_bounds.py。先运行V226，见V227.md。无真实委托。
# 五池保持V193五万元压力路径，首批单笔拒单后依已收终态和分笔估算未到数量、待扣买入上界。
# 未决卖出不计现金，已收全量但缺终态仍为未决。只读复核入口见V225。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from mixed_path_core import collect

OUT = ROOT/"v227"


def run(pool):
    return collect(pool,OUT,bounds=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        result = pd.DataFrame([item for group in workers.map(run,POOLS) for item in group])
    result["waiting"] = result.pending>0
    result["after"] = result.filled_at_or_after>0
    result["before"] = result.filled_before>0
    columns = ["pool","rule","day","side","first","rejected","lag"]
    old = pd.read_csv(ROOT/"v226/branches.csv",dtype={"rejected":str},float_precision="round_trip")
    assert len(old)==12550 and not old.duplicated(columns).any()
    pd.testing.assert_frame_equal(result[old.columns].sort_values(columns).reset_index(drop=True),
                                  old.sort_values(columns).reset_index(drop=True),check_exact=True)
    assert result.pending.eq(result.known+result.unknown).all()
    result["headroom"] = result.ceiling+result.change
    result.loc[result.side<0,"headroom"] = 0.
    assert result.headroom.min()>=-1e-6
    result.to_csv(OUT/"branches.csv",index=False)
    for label in ("rule","pool"):
        summary = result.groupby(["lag","side",label]).agg(
            branches=("day","size"),pending=("pending","sum"),fixed=("known","sum"),unknown=("unknown","sum"),
            narrower=("narrow","sum"),lower_ceiling=("tighter","sum"),maximum=("ceiling","max"),
            max_headroom=("headroom","max"))
        summary.to_csv(OUT/(label+".csv"))
        if label=="rule":
            print(summary.to_string())

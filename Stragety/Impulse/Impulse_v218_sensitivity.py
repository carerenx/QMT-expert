# 离线检查 python Stragety/Impulse/Impulse_v218_sensitivity.py。仅模拟第一批，无交易接口，见V218.md。
# 十点510300十日跌超4%取高波动五只半仓，三日涨超2.5%取滞后动量五只全仓。单只不超25%。
# 两分钟前报价、1%容量。对照首批预留线两侧、三档资金上下1%时的首批分配，未模拟后续成交。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS
from capital_window_core import CAPITALS
from formation_window_core import market
from lot_sensitivity_core import compare_day
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v218"


def run(pool):
    if pool=="turnover":
        (OUT/pool).mkdir(exist_ok=True,parents=True)
        m = market(pool,OUT)[0]
        src = ROOT/"v211"/pool/"strict"
    else:
        m = load(pool,OUT).market
        src = ROOT/"v193"/pool/"strict"
    rows = pd.read_csv(src/"minutes.csv",keep_default_na=False)
    fresh = ((rows["mode"]=="dip")&(rows.left==11))|((rows["mode"]=="jump")&(rows.left==2))
    data = pd.read_csv(ROOT/"v214/events.csv",keep_default_na=False,float_precision="round_trip")
    original = data.loc[data.pool==pool].set_index(["day","capital"])
    assert original.index.is_unique and set(original.index.get_level_values("day"))==set(rows.loc[fresh,"day"])
    assert len(original)==3*fresh.sum() and fresh.sum()==(44 if pool=="turnover" else 60)
    return [v for item in rows[fresh].itertuples() for v in compare_day(m,item,original,CAPITALS)]


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=3) as workers:
        table = pd.DataFrame([row for group in workers.map(run,POOLS+["turnover"]) for row in group])
    assert len(table)==1376 and not table.duplicated(["pool","day","band"]).any()
    table["year"] = table.day.str[:4]
    table["two_plus"] = table.gain>=2
    table["coverage"] = table.gain!=0
    table["both"] = table.expanded&table.reduced
    table.to_csv(OUT/"events.csv",index=False)
    features = ["cross","changed","coverage","two_plus","reduced","both"]
    for group in ("kind","mode","pool","year"):
        stats = table.groupby(["band",group])
        summary = stats[features].sum()
        summary.insert(0,"count",stats.size())
        summary.to_csv(OUT/(group+".csv"))
        if group=="kind":
            print(summary.to_string())
    calendar = table.groupby(["band","day"])[features].agg(["min","max"])
    calendar.to_csv(OUT/"dates.csv")
    print(calendar.groupby(level="band").sum().to_string())

# 离线汇总 python Stragety/Impulse/summary138.py。按首次建仓事件核对跨池盈亏方向，见 V138.md。
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v138"


def summarize():
    paths = pd.read_csv(OUT/"results.csv")
    assert len(paths)==48 and not paths.duplicated(["pool","rule","window","key"]).any()
    events = []
    for x in paths.itertuples():
        path = OUT/x.rule/str(x.window)/x.pool/x.key
        t = pd.read_csv(path/"event.csv")
        assert t.event.is_unique and abs(t.logpart.sum()-x.log_return)<1e-8
        assert abs(t.drawdown.sum()-x.dd)<1e-8
        events.append(t.assign(pool=x.pool,key=x.key,rule=x.rule,window=x.window))
    table = pd.concat(events,ignore_index=True)
    stats = table.groupby(["event","branch"]).logpart.agg(["size","min","max"])
    assert stats.index.get_level_values(0).is_unique
    stats["all_loss"] = (stats["size"]==48)&(stats["max"]<0)
    stats["all_gain"] = (stats["size"]==48)&(stats["min"]>0)
    stats.to_csv(OUT/"cross.csv")
    print(stats[stats.all_loss|stats.all_gain])
    print(paths.groupby(["pool","worst_event"]).size())
    print(paths.assign(top5_share=paths.top5_log/paths.log_return).groupby("pool").top5_share.agg(["min","max"]))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    summarize()

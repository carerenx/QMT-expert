# 离线预排 python Stragety/Impulse/Impulse_v222_review.py。无交易，见V222.md。
# T−11收盘取已知十日收益倍数、日对数收益标准差两榜。两池独有股各取较好名次前三分之一。
# 另限至少一榜进完整105股前十或前五，核对十点新目标中的变动成分，未据此缩池。
from pathlib import Path
import pandas as pd
from change_watch_core import prepare,priorities,assess
from formation_window_core import checked_market,members
from main_data import ROOT
from rank_union_core import formation

OUT = ROOT/"v222"
PAIRS = [("original",p) for p in ("combined","turn7","turnover","blend")]+[("turn7","blend")]


def build():
    confirmed = pd.read_csv(Path(__file__).with_name("V219_pools.csv"),dtype=str)
    pd.testing.assert_frame_equal(confirmed,formation()[1])
    names = {p:set(confirmed[p]) for p in confirmed}
    for key in ("original","combined"):
        names[key] = set(members(key))
    here = Path(__file__).resolve().parent
    assert names["original"]==set(pd.read_csv(here/"original105.csv",dtype=str).code)
    assert names["combined"]==set(pd.read_csv(here/"V210_pools.csv",dtype=str).combined)
    rows = []
    for p in names:
        (OUT/p).mkdir(exist_ok=True,parents=True)
        m = checked_market(p,OUT,sorted(names[p]))[0]
        sides = {a+"_"+b:b if a==p else a for a,b in PAIRS if p in (a,b)}
        for day,stamp,ranks in prepare(m):
            for label,other in sides.items():
                distinct = names[p]-names[other]
                for k,codes in priorities(ranks,distinct).items():
                    rows.append(dict(pair=label,pool=p,other=other,day=day,asof=stamp,size=len(distinct),
                                     cap=k,watch=" ".join(codes)))
        del m
    windows = pd.DataFrame(rows)
    assert not windows.duplicated(["pair","pool","day","cap"]).any()
    assert len(windows)==996*10*3
    windows.to_csv(OUT/"watch.csv",index=False)
    return windows,names


def references(names):
    tables = {}
    for p in names:
        root = ROOT/("v219" if p=="blend" else "v211")/p
        for rule in ("strict","sell"):
            frame = pd.read_csv(root/rule/"minutes.csv",keep_default_na=False,index_col="day")
            fresh = ((frame["mode"]=="jump")&(frame.left==2))|((frame["mode"]=="dip")&(frame.left==11))
            table = frame.loc[fresh,["mode","picks"]]
            assert len(table)==44 and table.index.is_unique
            pd.testing.assert_frame_equal(tables.setdefault(p,table),table)
    for table in tables.values():
        assert table["mode"].equals(tables["original"]["mode"])
    return tables


def compare(windows,names):
    ref = references(names)
    events = windows.loc[windows.day.isin(ref["original"].index)]
    assert len(events)==43*10*3
    rows = []
    for r in events.to_dict("records"):
        p = r["pool"]
        unique = names[p]-names[r["other"]]
        target = ref[p].loc[r["day"]]
        picks = set(target.picks.split())
        assert picks<=names[p]
        rows.append(assess(dict(**r,mode=target["mode"],early=r["day"]<"2024-01-01"),picks,unique))
    audit = pd.DataFrame(rows)
    prior = pd.read_csv(ROOT/"v221/check.csv",keep_default_na=False)
    same = audit[(audit.pair=="turn7_blend")&(audit.cap==105)]
    keys = ["pool","day"]
    cols = ["asof","mode","watch","seats","hit","miss"]
    pd.testing.assert_frame_equal(same.set_index(keys)[cols].sort_index(),prior.set_index(keys)[cols].sort_index())
    return audit


def report(audit):
    audit.to_csv(OUT/"events.csv",index=False)
    keys = ["pair","pool","size","cap"]
    for suffix in ("total","mode","early"):
        by = keys if suffix=="total" else keys+[suffix]
        groups = audit.groupby(by)
        sums = groups[["seats","hit","seen","empty","unused"]].sum()
        sums["sessions"] = groups.size()
        sums["coverage"] = sums.hit/sums.seats
        sums["precision"] = sums.hit/sums.seen
        sums["mean"] = sums.seen/sums.sessions
        sums.to_csv(OUT/(suffix+".csv"))
    paired = audit.groupby(["pair","day","cap"])[["seats","hit","seen","unused"]].sum().reset_index()
    paired["active"] = paired.seats>0
    paired["complete"] = paired.active&(paired.hit==paired.seats)
    paired.to_csv(OUT/"pairs.csv",index=False)
    print(paired.groupby(["pair","cap"])[["seats","hit","seen","active","complete"]].sum())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    windows,names = build()
    report(compare(windows,names))

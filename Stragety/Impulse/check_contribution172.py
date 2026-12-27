# 离线核验 python Stragety/Impulse/check_contribution172.py。无实盘入口，见V172.md。
# 独立核对前段账本、后段空仓重启、两端名单和首次换股，报告两段秩相关与整组缺席影响。
from collections import Counter
import numpy as np
import pandas as pd
from capital_core import POOLS,folder
from main_data import ROOT
from omission_core import REFERENCES,CASH

OUT = ROOT/"v172"


def correlation(g):
    assert len(g)>1 and g.score.nunique()>1 and g.later_score.nunique()>1
    return g.score.rank().corr(g.later_score.rank())


def verify(pool,rule,early,late,prior):
    base = late.loc["base"]
    raw = pd.read_csv(REFERENCES[rule]/"checks"/pool/"orders.csv",index_col="day")
    early_order = raw.loc[raw.index<"2024-01-01"].order.str.split()
    later_order = raw.loc[raw.index>="2024-01-01"].order.str.split()
    assert len(late)==len(early)+3 and set(early.index)|{"base","high","low"}==set(late.index)
    assert late.events.eq(len(later_order)).all() and late.first_event.eq(later_order.index[0]).all()
    assert late["first"].eq("2024-01-02").all() and late["last"].eq("2026-08-06").all()
    assert late.stress.all() and late.capital.eq(CASH).all()
    assert np.allclose(late.later_score,base.final/late.final-1,rtol=0,atol=1e-10)
    assert np.allclose(late.gain,late.final/CASH-1,rtol=0,atol=1e-10)
    book = pd.read_csv(folder(OUT/rule,"base",CASH,pool,"1_long")/"daily.csv",index_col="day")
    opening = book[book.index<later_order.index[0]]
    assert opening.nav.eq(CASH).all() and opening.cash.eq(CASH).all() and opening.targets.eq(0).all()
    early_counts = Counter(c for group in early_order for c in group[:5])
    late_counts = Counter(c for group in later_order for c in group[:5])
    assert early.early_count.to_dict()=={c:early_counts[c] for c in early.index}
    assert early.early_base.nunique()==1
    assert np.allclose(early.early_without/CASH-1,prior.loc[early.index,"before"],rtol=0,atol=1e-9)
    assert np.allclose(early.score,early.early_base/early.early_without-1,atol=1e-10,rtol=0)
    assert late.loc[early.index].changed.to_dict()=={c:late_counts[c] for c in early.index}
    assert (late.replayed==((late.changed>0)|(late.index=="base"))).all()
    assert (late.loc[~late.replayed].final==base.final).all()
    joined = early.join(late[["later_score","changed","gain","minute_dd"]],how="left")
    seen = joined[joined.early_count>0]
    repeat = seen[seen.changed>0]
    positive = seen[seen.score>0]
    summary = dict(pool=pool,rule=rule,first=base.first_event,events=base.events,earlier=len(seen),
                   repeat=len(repeat),rho=correlation(seen),both=correlation(repeat),
                   wins=(positive.later_score>0).sum(),losses=(positive.later_score<0).sum(),
                   flat=(positive.later_score==0).sum())
    for name in ("base","high","low"):
        row = late.loc[name]
        group = set(row.excluded.split()) if name!="base" else set()
        if name!="base":
            sign = -1 if name=="high" else 1
            expected = sorted(seen.index,key=lambda c:(sign*seen.loc[c,"score"],c))[:5]
            assert group==set(expected)
            summary[name+"_returning"] = len(group&set(repeat.index))
            summary[name+"_names"] = row.excluded
            assert row.replaced==sum(late_counts[c] for c in group)
            assert row.changed==sum(bool(set(order[:5])&group) for order in later_order)
        for k in ("gain","minute_dd","lost","fees","changed","replaced","peak","attempts","turnover"):
            summary[name+"_"+k] = row[k]
    return summary,joined.reset_index()


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    prior = pd.read_csv(ROOT/"v170/results.csv",dtype={"excluded":str})
    early = pd.read_csv(OUT/"training.csv",dtype={"code":str})
    late = pd.read_csv(OUT/"results.csv",dtype={"start":str,"excluded":str})
    stats = []
    frames = []
    for pool in POOLS:
        for rule in REFERENCES:
            def rows(df,key):
                return df[(df.pool==pool)&(df.flat_rule==rule)].set_index(key)
            summary,frame = verify(pool,rule,rows(early,"code"),rows(late,"start"),rows(prior,"excluded"))
            stats.append(summary)
            frames.append(frame)
    out = pd.DataFrame(stats)
    out.to_csv(OUT/"summary.csv",index=False)
    pd.concat(frames,ignore_index=True).to_csv(OUT/"paired.csv",index=False)
    print(out[["pool","rule","rho","both","base_gain","high_gain","low_gain"]].round(5).to_string(index=False))

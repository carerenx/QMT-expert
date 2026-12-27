# 离线核对 python Stragety/Impulse/check_ranks168.py。无实盘入口，见 V168.md。
import numpy as np
import pandas as pd
from capital_core import POOLS
from main_data import ROOT

OUT = ROOT/"v168"


def verify(pool,table,chosen):
    order = pd.read_csv(OUT/"checks"/pool/"orders.csv",index_col="day").order.str.split()
    assert len(order)==60 and order.index.is_unique and order.index.is_monotonic_increasing
    assert len(table)==104 and table.start.is_unique and chosen.path.nunique()==104
    assert table.events.eq(60).all() and table.capital.eq(50000).all() and table.stress.all()
    assert table.first.eq("2021-01-04").all() and table["last"].eq("2026-08-06").all()
    assert np.allclose((1+table.before)*(1+table.after),table["final"]/50000,rtol=0,atol=1e-9)
    assert (table.minute_dd+1e-9>=table[["early_dd","late_dd"]].max(axis=1)).all()
    group = chosen.groupby("path")
    assert sorted(group.groups)==sorted(table.start)
    base = group.get_group("original").set_index("day")
    assert base["mode"].value_counts().to_dict()=={"dip":23,"jump":37}
    assert set(table[table.rule=="random"].trial)==set(range(100))
    expected = 0.
    for names in order:
        assert len(set(names))==len(names)>=10
        expected += 25/len(names)
    for x in table.itertuples():
        f = group.get_group(x.start)
        assert f.day.tolist()==order.index.tolist()
        assert f["mode"].tolist()==base["mode"].tolist()
        rng = np.random.default_rng([168,POOLS.index(pool),x.trial])
        for item in f.itertuples():
            current = order[item.day]
            picks = item.picks.split()
            assert len(set(picks))==len(picks)==5 and set(picks)<=set(current)
            assert item.overlap==len(set(picks)&set(current[:5])) and item.eligible==len(current)
            if x.rule=="random":
                selected = rng.choice(current,size=5,replace=False)
                assert set(selected)==set(picks)
            elif x.rule=="next" or x.rule==item.mode:
                assert picks==current[5:10]
            else:
                assert picks==current[:5]
    return expected


def summarize(pool,table,choices):
    expected = verify(pool,table,choices)
    random = table[table.rule=="random"]
    deterministic = table[table.rule!="random"].set_index("rule")
    top = deterministic.loc["original"]
    row = dict(pool=pool,expected_overlap=expected,actual_overlap=choices[choices.path.str.startswith("r")].overlap.sum()/100,
               tie_or_higher=(random.final>=top.final).sum(),both=((random.final>=top.final)&
               (random.minute_dd<=top.minute_dd)).sum(),better_dd=(random.minute_dd<=top.minute_dd).sum(),
               positive=(random.gain>0).sum(),early_better=(random.before>=top.before).sum(),
               late_better=(random.after>=top.after).sum())
    for name in ["cagr","minute_dd","final","before","after","fees","lost","peak","turnover"]:
        for rule in deterministic.index:
            row[rule+"_"+name] = deterministic.loc[rule,name]
        for q in [0,.05,.50,.95,1]:
            row[f"p{round(100*q)}_"+name] = random[name].quantile(q)
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    results = pd.read_csv(OUT/"results.csv")
    picks = pd.read_csv(OUT/"picks.csv")
    assert len(results)==520 and len(picks)==31200
    rows = [summarize(k,results[results.pool==k],picks[picks.pool==k]) for k in POOLS]
    data = pd.DataFrame(rows)
    data.to_csv(OUT/"summary.csv",index=False)
    print(data.iloc[:,:17].round(4).to_string(index=False))

"""Ex-constituent selection at formation, V144.md. No data after 2020."""
from selection_core import score_2020


def candidates(features):
    assert features.index.is_unique
    scored = score_2020(features)
    external = features.loc[~features.index300].sort_index()
    top = external.sort_values("turnover",ascending=False,kind="stable").index[:7].tolist()
    main = scored.index[:98].tolist()
    assert len(set(main+top))==105 and len(top)==7
    return dict(combined=sorted(scored.index[:105]),top98=sorted(main),turn7=sorted(main+top))


def substitutes(features,base):
    outer = features.loc[~features.index300].sort_index()
    order = outer.sort_values("turnover",ascending=False,kind="stable").index[:14].tolist()
    first = set(base["turn7"])
    assert len(order)==14 and first-set(base["top98"])==set(order[:7])
    pools = dict(combined=base["combined"],turn7=base["turn7"])
    for c in order[:7]:
        pools["omit_"+c] = sorted((first-{c})|{order[7]})
    pools["next7"] = sorted(base["top98"]+order[7:])
    assert len(pools)==10 and all(len(set(v))==105 for v in pools.values())
    return pools

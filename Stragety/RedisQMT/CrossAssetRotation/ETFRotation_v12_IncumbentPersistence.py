# -*- coding: utf-8 -*-
"""Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.peer_breadth --incumbent-persistence --output output/analysis/incumbent_persistence_20261125

Keep up to two existing trend positions while price stays above MA20.
A weekly challenger replaces an incumbent only after ranking in the top
two on consecutive weeks. Vacant sleeves use this week's ranking normally.
The original breakout confirmation applies to incremental buys.
See IncumbentPersistence_v12_20261125.md for research scope.
"""


def persistent_targets(ranked, prior_ranked, holdings, history):
    retained = []
    for code in holdings:
        close = history[code].close
        if close.iloc[-1] >= close.tail(20).mean():
            retained.append(code)
    selected = [code for code in ranked if code in retained]
    challenged = [code for code in ranked if code not in selected and code in prior_ranked]
    selected.extend(challenged[:2 - len(selected)])
    for code in sorted(retained):
        if len(selected) == 2:
            break
        if code not in selected:
            selected.append(code)
    for code in ranked:
        if len(selected) == 2:
            break
        if code not in selected:
            selected.append(code)
    return tuple(selected)

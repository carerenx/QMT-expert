# -*- coding: utf-8 -*-
"""Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.peer_breadth --domestic-regime --output output/analysis/domestic_regime_20261125

Route the v12 eligible pool using four completed broad domestic ETF closes
relative to their MA60. Three or four above MA60 permit domestic equity, one
or none block it and release domestic holdings. A tie keeps the prior state.
Commodity, gold and overseas ETFs remain eligible under their own trend rules.
See DomesticRegime_v13_20261125.md for research scope.
"""

BROAD = ('510300.SH', '510500.SH', '159915.SZ', '588000.SH')
DOMESTIC = frozenset((*BROAD, '512880.SH', '512480.SH', '512660.SH',
                      '512010.SH', '159928.SZ', '516160.SH'))


def domestic_regime(history, previously_open):
    breadth = int(sum(history[code].close.iloc[-1] > history[code].close.tail(60).mean() for code in BROAD))
    return (breadth >= 3 or (breadth == 2 and previously_open)), breadth

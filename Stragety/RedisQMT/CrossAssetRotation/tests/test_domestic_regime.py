from types import SimpleNamespace
import json

import pandas as pd

from Stragety.RedisQMT.CrossAssetRotation.ETFRotation_v13_DomesticRegimeRouting import (
    BROAD, domestic_regime,
)


def history(above):
    return {code: SimpleNamespace(close=pd.Series([10.0] * 59 + [11 if i < above else 9]))
            for i, code in enumerate(BROAD)}


def test_broad_vote_has_separate_open_and_close_thresholds():
    assert domestic_regime(history(3), False) == (True, 3)
    assert domestic_regime(history(1), True) == (False, 1)
    assert domestic_regime(history(2), True) == (True, 2)
    assert domestic_regime(history(2), False) == (False, 2)
    assert json.dumps(domestic_regime(history(3), False)) == '[true, 3]'

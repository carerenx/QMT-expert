import pandas as pd

from Stragety.RedisQMT.CrossAssetRotation.ETFRotation_v11_ConcentratedTrendExit import (
    fast_exit_targets,
)


def test_fast_exit_filters_weak_incumbent_even_if_weekly_ranking_keeps_it():
    weak = pd.DataFrame({'close': [10.0] * 9 + [9.0]})
    strong = pd.DataFrame({'close': [10.0] * 9 + [11.0]})
    history = {'weak': weak, 'strong': strong, 'new': weak}
    selected = ('weak', 'new', 'strong')
    assert fast_exit_targets(selected, {'weak', 'strong'}, history) == ('new', 'strong')


def test_average_touch_alone_is_not_an_early_exit():
    history = {'position': pd.DataFrame({'close': [10.0] * 10})}
    assert fast_exit_targets(('position',), {'position'}, history) == ('position',)

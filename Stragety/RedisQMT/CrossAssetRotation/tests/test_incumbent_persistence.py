import pandas as pd

from Stragety.RedisQMT.CrossAssetRotation.ETFRotation_v12_IncumbentPersistence import (
    persistent_targets,
)


def test_new_challenger_waits_to_replace_two_healthy_holdings():
    healthy = pd.DataFrame({'close': [10] * 20})
    history = {'a': healthy, 'b': healthy}
    assert persistent_targets(('c', 'a'), (), ('a', 'b'), history) == ('a', 'b')
    assert persistent_targets(('c', 'a'), ('c',), ('a', 'b'), history) == ('a', 'c')


def test_vacancy_and_ma20_exit_do_not_wait_for_persistence():
    weak = pd.DataFrame({'close': [10] * 19 + [9]})
    healthy = pd.DataFrame({'close': [10] * 20})
    assert persistent_targets(('c', 'a'), (), ('a', 'b'), {'a': healthy, 'b': weak}) == ('a', 'c')

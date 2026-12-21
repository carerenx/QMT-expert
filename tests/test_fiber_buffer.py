from functools import partial
import numpy as np
import pandas as pd
from backtest.fiber_buffer import available, cost
from test_fiber_carry import bars


def test_budget_is_not_a_cash_charge():
    b = bars()
    budget = partial(available,fraction=.05)
    result,trades,curve = cost.run(b,cost.PARAMS,trace=True,strict_volume=True,
                                   cash_start=4100.,budget=budget,end=1)
    assert trades.empty
    assert result.shares.iat[0]==200
    assert curve[-1]==4100.+200*b['close'][0,-1]


def test_vector_and_independent_accounts_match():
    b = bars()
    balances = np.array([4100.,4100.,4300.])
    rates = np.array([0.,.05,.05])
    params = pd.concat([cost.PARAMS]*3,ignore_index=True)
    result = cost.run(b,params,strict_volume=True,cash_start=balances,end=1,
                      budget=partial(available,fraction=rates))
    assert result.shares.tolist()==[300,200,300]
    for i in range(3):
        gate = partial(available,fraction=rates[i]) if rates[i] else None
        single = cost.run(b,cost.PARAMS,strict_volume=True,cash_start=balances[i],end=1,budget=gate)
        assert single.end.iat[0]==result.end.iat[i]
    assert balances.tolist()==[4100.,4100.,4300.]

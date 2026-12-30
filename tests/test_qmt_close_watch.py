import numpy as np
import pandas as pd
import pytest

from tools.qmt_close_watch import follow, screen, shortlist, snapshot


def test_no_backfill_and_no_future_prices():
    days = list(range(61))
    bars = pd.DataFrame(dict(code='a', day=days, close=np.arange(1.,62.), amount=2e8))
    bars.loc[61] = ['a',61,0.,0.]
    result = screen(bars, ['a','b'], days)
    assert result.at['a','eligible']
    assert result.at['a','momentum'] == 55.
    assert not result.at['b','valid']
    bars.loc[10,'amount'] = 0
    assert not screen(bars, ['a'], days).at['a','valid']


@pytest.mark.parametrize('price,expected', [(11.,'突破'),(10.,'未触发'),(7.,'失效')])
def test_previous_thresholds_and_adjustments(price, expected):
    old = pd.DataFrame(dict(last=[9.], high20=[10.], ma20=[8.]), index=['a'])
    bars = pd.DataFrame(dict(day=[1,2], code='a', close=[9.,price], amount=1e8))
    assert follow(old, bars, [1,2]) == ['- a '+expected]
    bars.loc[0,'close'] = 8.
    assert '暂停' in follow(old, bars, [1,2])[0]
    assert '不足' in follow(old, bars.iloc[:1], [1,2])[0]


def test_reject_stale_quotes_and_st():
    class Quotes:
        def get_instrument_detail(self, code):
            return {'InstrumentName':'*ST测试' if code == 'a' else '测试'}

        def get_full_tick(self, codes):
            return {codes[0]:dict(lastPrice=10., timetag='20261229 15:00:00')}

    ranks = pd.DataFrame(dict(eligible=True, last=10.), index=['a','b'])
    assert shortlist(Quotes(), ranks, '20261230', 5000) == []


def test_snapshot_fails_closed_on_mismatch():
    class ReadOnly:
        def call(self, method, *args):
            return {'query_stock_asset':dict(total_asset=5000, cash=4500, frozen_cash=0, market_value=0),
                    'query_stock_positions':[], 'query_stock_orders':[], 'query_stock_trades':[]}[method]

    with pytest.raises(RuntimeError, match='总资产'):
        snapshot(ReadOnly())

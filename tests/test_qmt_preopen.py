from datetime import datetime
from unittest.mock import Mock

import pandas as pd

from tools import qmt_preopen as pre


def test_schedule():
    for when in ('20261229090500', '20261231091459'):
        assert pre.window(datetime.strptime(when, '%Y%m%d%H%M%S'))
    for when in ('20261229090459', '20261229091500', '20270101090500'):
        assert not pre.window(datetime.strptime(when, '%Y%m%d%H%M%S'))


def market():
    bridge = Mock()
    bridge.get_trading_dates.return_value = ['20261225', '20261228']
    bridge.get_instrument_detail.return_value = dict(InstrumentID='601869', TradingDay=20261228,
        PreClose=208.89, PriceTick=.01, DownStopPrice=188, UpStopPrice=229.78)
    bridge.get_last_close.return_value = 208.89
    return bridge


CODE = '601869.SH'
GOOD = {CODE: pd.DataFrame([dict(stime='20261225', close=208.89, volume=10)])}


def test_missing_daily_only_repairs_once_and_rechecks():
    bridge = market()
    rpc = Mock(side_effect=[{}, GOOD, {}])
    attempted = set()
    args = (bridge, rpc, [CODE], '20261228', attempted, True)
    assert not pre.check_market(*args)[CODE]['issue']
    assert pre.check_market(*args)[CODE]['issue']
    bridge.download_history_data2.assert_called_once_with([CODE], '1d', '20261225', '20261225',
        download_timeout_seconds=15, data_wait_seconds=3)


def test_stale_and_ex_dividend_never_overwrite_metadata():
    bridge = market()
    rpc = Mock(return_value=GOOD)
    args = (bridge, rpc, [CODE], '20261228', set(), True)
    bridge.get_instrument_detail.return_value['TradingDay'] = 20261214
    assert pre.check_market(*args)[CODE]['issue']
    bridge.get_instrument_detail.return_value['TradingDay'] = 20261228
    bridge.get_last_close.return_value = 205
    assert pre.check_market(*args)[CODE]['issue']
    bridge.download_history_data2.assert_not_called()


def test_no_calendar_or_no_history():
    bridge = market()
    bridge.get_trading_dates.return_value = []
    rpc = Mock(return_value={})
    assert pre.check_market(bridge, rpc, [CODE], '20261228', set(), True)['SH']['issue']
    rpc.assert_not_called()
    bridge = market()
    assert pre.check_market(bridge, rpc, [CODE], '20261228', set(), False)[CODE]['issue']
    bridge.download_history_data2.assert_not_called()

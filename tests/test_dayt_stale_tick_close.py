import pandas as pd
from types import SimpleNamespace


def test_dated_stale_tick_close_requires_two_verified_consecutive_bars(monkeypatch):
    monkeypatch.syspath_prepend('Stragety/MiniQMT_Stragety')
    from Stragety.MiniQMT_Stragety.DayT.infra.connector import MiniQMTConnector

    dates = ['20261210', '20261211', '20261214', '20261215']
    closes = [250.88, 250.88, 248.98, 249.00]
    frame = pd.DataFrame({
        'open': closes, 'high': closes, 'low': closes, 'close': closes,
        'volume': 1000.0, 'amount': 250000.0,
    }, index=dates)
    connector = MiniQMTConnector()
    connector.xtdata = SimpleNamespace(
        download_history_data=lambda *args, **kwargs: None,
        get_local_data=lambda **kwargs: {'601869.SH': frame.copy()},
        get_trading_dates=lambda *args, **kwargs: dates,
    )
    query = dict(today='20261215', tick_time='20261215093100',
                 now_hms='09:31:00', retries=1, stock_code='601869.SH')
    assert connector.load_daily_snapshot(4, tick_last_close=250.88, **query) is None
    query['allow_stale_tick_last_close'] = True
    snapshot = connector.load_daily_snapshot(4, tick_last_close=250.88, **query)
    assert snapshot['last_complete_date'] == '20261214'
    assert snapshot['verified_last_close'] == 248.98
    assert snapshot['tick_last_close_one_day_stale']
    assert connector.load_daily_snapshot(4, tick_last_close=260.00, **query) is None
    frame = frame.drop('20261211')
    assert connector.load_daily_snapshot(4, tick_last_close=250.88, **query) is None
    frame = frame.drop('20261214')
    assert connector.load_daily_snapshot(4, tick_last_close=250.88, **query) is None

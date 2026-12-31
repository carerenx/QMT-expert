from contextlib import closing
from unittest.mock import Mock
import sqlite3

import pytest

from tools import qmt_signal_queue as q


@pytest.fixture
def db(tmp_path):
    with closing(q.database(tmp_path)) as conn:
        yield conn


def ready(db, key='test'):
    q.send(db, key, 'BUY', '000001.SZ', 100, '10.00')
    q.poll(db)
    return db.execute('SELECT * FROM signals WHERE id=?', (key,)).fetchone()


def test_once(db):
    row = ready(db)
    place = Mock(return_value=123)
    assert q.dispatch(db, row, place) == ('SUBMITTED', '123')
    with pytest.raises(ValueError):
        q.dispatch(db, row, place)
    with pytest.raises(sqlite3.IntegrityError):
        ready(db)
    place.assert_called_once()


def test_unknown_blocks_new_orders(db):
    with pytest.raises(TimeoutError):
        q.dispatch(db, ready(db), Mock(side_effect=TimeoutError))
    assert db.execute('SELECT state FROM signals').fetchone()[0] == 'UNKNOWN'
    place = Mock()
    with pytest.raises(ValueError):
        q.dispatch(db, ready(db, 'next'), place)
    place.assert_not_called()


def test_expiry(db, monkeypatch):
    row = ready(db)
    monkeypatch.setattr(q.time, 'time', lambda: row['created'] + 60)
    place = Mock()
    with pytest.raises(ValueError):
        q.dispatch(db, row, place)
    q.poll(db)
    assert db.execute('SELECT state FROM signals').fetchone()[0] == 'EXPIRED'
    place.assert_not_called()


def test_signal_changed(db):
    row = ready(db)
    with db:
        db.execute("UPDATE signals SET qty=200")
    with pytest.raises(ValueError):
        q.dispatch(db, row, Mock())


@pytest.mark.parametrize('bad', ['0', 'NaN', '-1', '10.0001'])
def test_bad_price(db, bad):
    with pytest.raises(ValueError):
        q.send(db, 'abc', 'BUY', '000001.SZ', 100, bad)


def test_preflight(db, monkeypatch):
    from datetime import datetime
    from decimal import Decimal

    class Clock(datetime):
        @classmethod
        def now(cls):
            return cls(2026, 12, 31, 10, 0, 0)

    monkeypatch.setattr(q, 'datetime', Clock)
    asset = dict(account_id='test', total_asset=10000, cash=10000, frozen_cash=0)
    monkeypatch.setattr(q, 'snapshot', lambda _: (asset, [], [], []))
    monkeypatch.setattr(q, 'observe', lambda *args: (Decimal(10000), 0, 0))
    client = Mock()
    client.call.return_value = dict(account_id='test', account_type='STOCK', allow_order_methods=True,
                                    server_time='2026-12-31 10:00:00')
    md = Mock()
    md.get_instrument_detail.return_value = dict(TradingDay=20261231, DownStopPrice=9, UpStopPrice=11, PriceTick=.01)
    md.get_full_tick.return_value = {'000001.SZ': dict(timetag='20261231 09:59:59', volume=100,
                                                        bidPrice=[9.99], askPrice=[10])}
    row = ready(db)
    q.preflight(row, client, md, True)
    with pytest.raises(ValueError):
        q.preflight(row, client, md, False)
    md.get_instrument_detail.return_value['TradingDay'] = 20261228
    with pytest.raises(ValueError):
        q.preflight(row, client, md, True)

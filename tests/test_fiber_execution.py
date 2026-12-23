"""Offline only. No account config, QMT, or live transport needed."""
from datetime import datetime, timedelta
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj

import pandas as pd
import pytest

from Stragety.MiniQMT_Stragety.DayT.DayT_v0652_FiberCycle import live_cycle
from Stragety.MiniQMT_Stragety.DayT.infra import fiber_execution as ex


class Fake:
    def __init__(self):
        self.clock = datetime(2026, 12, 17, 9, 35, 58, tzinfo=ex.CST)
        self.account = Obj(account_id='test')
        self.trader = self
        self.xtdata = self
        self.orders = []
        self.sent = []
        self.cancelled = []
        self.timeout = False
        self.daily = pd.DataFrame(dict(close=[250., 249.], volume=[100, 111]),
                                  index=['20261215', '20261216'])
        self.actions = pd.DataFrame(dict(interest=[1.06, 1.], stockBonus=0, stockGift=0,
                                         allotNum=0, gugai=0), index=['20261110', '20261216'])
        self.minute = pd.DataFrame(dict(close=[249.], volume=[265]), index=['20261217093500'])
        self.tick = dict(lastPrice=249., lastClose=249., time=self.clock.timestamp() * 1000)

    def sleep(self, seconds):
        self.clock += timedelta(seconds=seconds)

    def get_trading_dates(self, *args):
        return ['20261215', '20261216', '20261217']

    def get_market_data_ex(self, fields, stocks, period, **kwargs):
        assert not kwargs['fill_data'] and kwargs['dividend_type'] == 'none'
        return {ex.CODE: self.daily if period == '1d' else self.minute}

    def get_divid_factors(self, *args):
        return self.actions

    def get_full_tick(self, codes):
        return {ex.CODE: self.tick}

    def query_stock_orders(self, account):
        return self.orders

    def query_stock_positions(self, account):
        return [Obj(stock_code=ex.CODE, account_id='test', volume=300, can_use_volume=150)]

    def query_stock_asset(self, account):
        return Obj(account_id='test', cash=99000.)

    def order_stock(self, account, code, side, size, kind, price, name, remark):
        self.sent.append((code, side, size, kind, price))
        self.orders.append(Obj(stock_code=code, account_id='test', order_remark=remark,
                               order_id=17, order_type=side, order_status=55 if size > 100 else 56,
                               traded_volume=100, order_volume=size, price=price))
        if self.timeout:
            raise TimeoutError
        return 17

    def cancel_order_stock(self, account, order_id):
        assert self.clock.minute == 36
        self.cancelled.append(order_id)
        self.orders[0].order_status = 53
        return 0


@pytest.fixture
def broker(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(ex, 'now', lambda: fake.clock)
    monkeypatch.setattr(ex, '_log', lambda msg: None)
    monkeypatch.setattr(ex.time, 'sleep', fake.sleep)
    monkeypatch.setitem(sys.modules, 'xtquant', Obj(xtconstant=Obj(STOCK_BUY=23, STOCK_SELL=24, FIX_PRICE=11)))
    with TemporaryDirectory() as temp:
        fake.journal = ex.ExecutionJournal(Path(temp) / 'live.json', 'test')
        fake.journal.acquire()
        try:
            yield fake
        finally:
            fake.journal.close()


def test_replay_and_signal_never_send(broker):
    cycle = live_cycle()
    assert len(cycle.closes) == 80 and cycle.invested and not cycle.peak
    prior = cycle.closes[-1]
    ex.session(broker, broker.account, cycle)
    assert cycle.day == '20261216' and cycle.closes[-1] == pytest.approx(prior)
    assert not broker.sent and not broker.cancelled and broker.journal.read() is None


@pytest.mark.parametrize('timeout', [False, True])
def test_partial_fill_restart_and_timeout(broker, timeout):
    broker.timeout = timeout
    broker.query_stock_positions = lambda account: []
    ex.session(broker, broker.account, live_cycle(), broker.journal)
    assert broker.sent == [(ex.CODE, 23, 200, 11, 249.75)]
    assert broker.cancelled == [17]
    assert broker.journal.read()['filled'] == 100
    ex.session(broker, broker.account, live_cycle(), broker.journal)
    assert len(broker.sent) == len(broker.cancelled) == 1


def test_sell_only_settled_lots(broker):
    cycle = live_cycle()
    cycle.peak = 600.
    ex.session(broker, broker.account, cycle, broker.journal)
    assert broker.sent == [(ex.CODE, 24, 100, 11, 248.25)]
    assert broker.journal.read()['status'] == 56 and not broker.cancelled


def test_resume_only_exact_order_even_after_window(broker):
    broker.sleep(3)
    broker.journal.write(dict(day='20261217', side=23, size=200, price=249.75, remark='FC65220261217', done=False))
    broker.orders.append(Obj(stock_code=ex.CODE, account_id='test', order_id=17, order_type=23,
                             order_status=55, order_volume=200, price=249.75, traded_volume=100, order_remark='FC65220261217'))
    broker.orders.append(Obj(stock_code=ex.CODE, account_id='test', order_remark='manual'))
    broker.get_trading_dates = None
    ex.session(broker, broker.account, live_cycle(), broker.journal)
    assert broker.cancelled == [17] and not broker.sent


@pytest.mark.parametrize('problem', ['stale', 'dividend', 'daily', 'account', 'foreign', 'prior', 'reference'])
def test_fail_closed(broker, problem):
    if problem == 'stale':
        broker.tick['time'] -= 11000
    if problem == 'dividend':
        broker.actions.iloc[1, 1] = 1
    if problem == 'daily':
        broker.daily = broker.daily.iloc[:1]
    if problem == 'account':
        broker.account.account_id = 'other'
    if problem == 'foreign':
        broker.orders.append(Obj(stock_code=ex.CODE))
    if problem == 'prior':
        broker.journal.write(dict(day='20261216', done=False))
    if problem == 'reference':
        broker.tick['lastClose'] = 248.
    with pytest.raises((ValueError, RuntimeError)):
        ex.session(broker, broker.account, live_cycle(), broker.journal)
    assert not broker.sent and not broker.cancelled


def test_missing_bar_expires_without_order(broker):
    broker.minute.index = ['20261217093400']
    with pytest.raises(RuntimeError, match='missing'):
        ex.session(broker, broker.account, live_cycle(), broker.journal)
    assert not broker.sent


def test_unknown_submit_keeps_block_across_restarts(broker):
    def missing(*args):
        broker.sent.append(args)
        raise TimeoutError

    broker.order_stock = missing
    for _ in range(2):
        with pytest.raises(RuntimeError, match='unresolved order'):
            ex.session(broker, broker.account, live_cycle(), broker.journal)
    assert not broker.journal.read()['done']
    assert len(broker.sent) == 1 and not broker.cancelled


def test_time_rechecked_after_durable_intent(broker):
    write = broker.journal.write

    def slow_write(state):
        write(state)
        broker.sleep(3)

    broker.journal.write = slow_write
    ex.session(broker, broker.account, live_cycle(), broker.journal)
    assert broker.journal.read()['status'] == 'expired'
    assert not broker.sent


def test_second_live_writer_blocked(broker):
    second = ex.ExecutionJournal(broker.journal.path, 'test')
    with pytest.raises(RuntimeError, match='another process'):
        second.acquire()

# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_qmt253.py. No real account or data."""
import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from check_qmt253 import strategy


class Feed:
    do_back_test = False
    last = True
    stale = False
    day = "20261229"

    def __init__(self):
        self.dates = pd.bdate_range(end=self.day, periods=21).strftime("%Y%m%d").tolist()
        self.reads = []

    def run_time(self, *args):
        self.timer = args

    def is_last_bar(self):
        return self.last

    def get_trading_dates(self, code, start, end, count, period):
        assert (code, start, end, count, period) == ("510300.SH", "", self.day, 21, "1d")
        return self.dates

    def get_market_data_ex(self, fields, names, period, start_time, end_time, count,
                           dividend_type, fill_data, subscribe):
        assert not fields and count == -1 and dividend_type == "none" and not fill_data
        self.reads.append((period, start_time, end_time, len(names)))
        if period == "1d":
            assert not subscribe and end_time == self.dates[-2] and start_time == self.dates[0]
            data = pd.DataFrame(dict(close=10., preClose=10., amount=1e8), index=self.dates[:-1])
            return dict.fromkeys(names, data)
        assert period == "1m" and subscribe
        if start_time != end_time:
            return {}
        result = {}
        for name in names:
            price = 9.5 if name == "510300.SH" else 10.
            label = self.day + "095900" if self.stale else start_time
            result[name] = pd.DataFrame(dict(close=price, low=price, high=price, volume=1000, amount=price*1e5),
                                        index=[label])
        return result

    def get_full_tick(self, names):
        return {c: dict(lastClose=10.) for c in names}


class TestNative(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = patch("os.path.expanduser", return_value=self.tmp.name)
        self.root.start()
        self.addCleanup(self.root.stop)
        self.q = strategy()
        self.q._log = Mock()
        self.q.get_trade_detail_data = Mock(side_effect=AssertionError("unexpected account access"))
        self.q.passorder = Mock(side_effect=AssertionError("unexpected order"))
        self.q.cancel = Mock(side_effect=AssertionError("unexpected cancel"))
        self.c = Feed()

    def tick(self, h, m):
        self.q.cycle(self.c, datetime.datetime(2026, 12, 29, h, m, 2))

    def test_preopen_plan_limits_and_restart(self):
        self.tick(9, 35)
        directory = Path(self.tmp.name) / "Impulse253" / "OBSERVE"
        page = directory / "20261229_watch.html"
        path = page.with_suffix(".json")
        original = path.read_bytes()
        plan = json.loads(original)
        self.assertAlmostEqual(plan["below"], 9.6)
        self.assertAlmostEqual(plan["above"], 10.25)
        self.assertEqual(plan["dip"], self.q.STOCKS)
        self.assertEqual(plan["jump"], self.q.STOCKS)
        self.assertIn("平安银行", page.read_text(encoding="utf-8"))
        self.assertIsNone(self.q.load_last(self.c.day))
        self.q.init(self.c)
        self.tick(9, 50)
        self.assertEqual(original, path.read_bytes())
        self.assertTrue(all(end < self.c.day + "100000" for period, start, end, n in self.c.reads))
        self.q.get_trade_detail_data.assert_not_called()

    def test_watch_excludes_illiquid_and_preserves_hold(self):
        dates = self.c.dates[:-1]
        prior = {c: [(10., 10., 1e8)] * 20 for c in self.q.CODES}
        prior["000001"] = [(10., 10., 1e8 - 1)] * 20
        old = dict(day=dates[-1], left=4, targets=self.q.STOCKS[:5])
        plan = self.q.watch_plan(self.c.day, dates, prior, 4., old)
        self.assertEqual(plan["excluded"], ["000001"])
        self.assertEqual(plan["carry"], old["targets"])
        self.assertIn("持有期延续", self.q.watch_page(plan))
        self.assertNotIn("000001", plan["dip"])
        with self.assertRaises(ValueError):
            self.q.watch_plan(self.c.day, self.c.dates[1:], prior, 4., old)

    def test_live_no_early_observation_files(self):
        self.q.MODE = "LIVE"
        self.q.ACCOUNT = "mock"
        self.q.LIVE_CAPITAL = 50000.
        self.tick(9, 35)
        self.assertFalse(list(Path(self.tmp.name).rglob("*watch*")))
        self.q.get_trade_detail_data.assert_not_called()

    def test_default_observation_timing_and_restart(self):
        q = self.q
        q.check()
        q.init(self.c)
        self.assertEqual(self.c.timer[:2], ("pulse_timer", "3nSecond"))
        self.assertFalse(self.c.reads)
        self.tick(9, 36)
        self.tick(10, 1)
        self.assertIsNone(q.load_last(self.c.day))
        self.tick(10, 2)
        self.assertEqual(q.load_last(self.c.day)["targets"], q.STOCKS[:5])
        review = Path(self.tmp.name) / "Impulse253" / "OBSERVE" / "20261229_result.html"
        self.assertIn("尚无首批试算", review.read_text(encoding="utf-8"))
        self.tick(10, 9)
        self.assertIsNone(q.load_last(self.c.day)["preview"])
        self.tick(10, 10)
        before = q.load_last(self.c.day)
        self.assertEqual(len(before["preview"]["orders"]), 5)
        self.assertIn("10:09 报价试算", review.read_text(encoding="utf-8"))
        self.assertIn("核对到第 5 名", review.read_text(encoding="utf-8"))
        self.assertFalse(before["orders"])
        self.assertEqual(self.c.reads[-1], ("1m", "20261229100900", "20261229100900", 5))
        q.init(self.c)
        self.tick(10, 10)
        self.assertEqual(q.load_last(self.c.day), before)
        for transport in [q.get_trade_detail_data, q.passorder, q.cancel]:
            transport.assert_not_called()

    def test_backtest_old_bar_and_missed_window(self):
        self.c.do_back_test = True
        self.tick(10, 2)
        self.c.do_back_test = False
        self.c.last = False
        self.tick(10, 2)
        self.assertFalse(self.c.reads)
        self.c.last = True
        with self.assertRaisesRegex(ValueError, "错过"):
            self.tick(10, 5)
        self.assertIsNone(self.q.load_last(self.c.day))

    def test_stale_quote_can_be_retried_inside_window(self):
        self.c.stale = True
        with self.assertRaisesRegex(ValueError, "缺少指定分钟"):
            self.tick(10, 2)
        self.assertIsNone(self.q.load_last(self.c.day))
        self.c.stale = False
        self.tick(10, 4)
        self.assertEqual(self.q.load_last(self.c.day)["mode"], "dip")

    def test_unit_conversion_and_anomaly(self):
        q = self.q
        row = dict(volume=1200, low=10, high=10, close=10, amount=12000)
        self.assertEqual(q.quote_from(row, 10)["volume"], 1200)
        row["amount"] *= 100
        self.assertEqual(q.quote_from(row, 10)["volume"], 120000)
        row["amount"] += 3000
        self.assertTrue(q.quote_from(row, 10)["outside"])
        row["amount"] = 0
        with self.assertRaises(ValueError):
            q.quote_from(row, 10)

    def test_confirmed_split_and_odd_exit(self):
        q = self.q
        old = dict(positions={"600570": 200})
        with self.assertRaises(ValueError):
            q.carry_shares(old, "20220818", {"600570": 260})
        q.CONFIRMED_SHARES["20220818", "600570"] = (200, 260, "20220819")
        locks = q.carry_shares(old, "20220818", {"600570": 260})
        self.assertEqual(locks["600570"], ["20220819", 60])
        state = dict(day="20220819", opening={"600570": 60}, positions={"600570": 60}, refs={"600570": 31.},
                     orders={}, targets=[], last=39, halt="", exhausted=[])
        quotes = {"600570": dict(ref=31., close=31., volume=10000)}
        self.assertEqual(q.propose(state, 40, quotes, 0., {"600570": 0}), [])
        self.assertEqual(q.propose(state, 41, quotes, 0., {"600570": 60})[0]["qty"], 60)

    def fake_live(self):
        q = self.q
        q.MODE = "LIVE"
        q.LIVE_CAPITAL = 50000.
        q.ACCOUNT = "mock"
        self.data = dict(ACCOUNT=[SimpleNamespace(m_dAvailable=58000.)], POSITION=[], ORDER=[], DEAL=[])
        q.get_trade_detail_data = lambda account, kind, name: list(self.data[name])
        q.passorder = Mock()
        q.cancel = Mock(return_value=True)
        q.init(self.c)
        self.tick(10, 2)

    def test_live_requires_configuration_and_empty_start(self):
        q = self.q
        q.MODE = "LIVE"
        with self.assertRaises(ValueError):
            q.init(self.c)
        q.MODE = "OBSERVE"
        with self.assertRaises(ValueError):
            q.query("ACCOUNT")
        with self.assertRaisesRegex(ValueError, "代码变化"):
            q.carry_shares(None, self.c.day, {"000001": 100})

    def test_no_reconstruction_after_missing_first_minute(self):
        self.fake_live()
        self.tick(10, 11)
        self.q.passorder.assert_not_called()
        self.assertIsNone(self.q.load_last(self.c.day)["budget"])

    def test_missing_receipt_restart_and_timeout(self):
        self.fake_live()
        q = self.q
        self.tick(10, 10)
        self.assertEqual(q.passorder.call_count, 5)
        self.assertEqual(q.load_last(self.c.day)["idle"], 8000)
        q.init(self.c)
        self.tick(10, 10)
        self.tick(10, 11)
        self.tick(10, 22)
        state = q.load_last(self.c.day)
        self.assertEqual(len(q.outstanding(state)), 5)
        self.assertIn("超时", state["halt"])
        self.assertEqual(q.passorder.call_count, 5)

    def test_crash_during_send_never_reissues(self):
        self.fake_live()
        q = self.q
        q.passorder.side_effect = RuntimeError("未知送达状态")
        with self.assertRaises(RuntimeError):
            self.tick(10, 10)
        state = q.load_last(self.c.day)
        self.assertEqual(len(state["orders"]), 1)
        self.assertTrue(state["halt"])
        self.tick(10, 11)
        self.assertEqual(q.passorder.call_count, 1)
        self.assertEqual(len(list(Path(self.tmp.name).rglob("*.json"))), 1)

    def pending(self):
        self.fake_live()
        self.tick(10, 10)
        state = self.q.load_last(self.c.day)
        order = list(state["orders"].values())[0]
        row = SimpleNamespace(m_strRemark=order["key"], m_strInstrumentID=order["code"],
                              m_nVolumeTotalOriginal=order["qty"], m_dLimitPrice=order["limit"],
                              m_strOrderSysID="123", m_nOrderStatus=50, m_nVolumeTraded=0)
        self.data["ORDER"].append(row)
        return row

    def test_cancel_ack_first_then_duplicate_fill(self):
        row = self.pending()
        self.tick(10, 11)
        self.tick(10, 11)
        self.q.cancel.assert_called_once_with("123", "mock", "STOCK", self.c)
        row.m_nOrderStatus = 53
        row.m_nVolumeTraded = 100
        self.tick(10, 12)
        key = row.m_strRemark
        self.assertIn(key, self.q.outstanding(self.q.load_last(self.c.day)))
        deal = SimpleNamespace(m_strRemark=key, m_nVolume=100, m_dPrice=10., m_dComssion=5.,
                               m_strInstrumentID=row.m_strInstrumentID, m_strTradeID="t", m_strOrderSysID="123")
        self.data["DEAL"] = [deal, deal]
        self.tick(10, 13)
        state = self.q.load_last(self.c.day)
        self.assertEqual(state["positions"], {row.m_strInstrumentID: 100})
        self.assertNotIn(key, self.q.outstanding(state))
        self.assertEqual(self.q.passorder.call_count, 5)

    def test_rejection_stops_new_orders(self):
        row = self.pending()
        row.m_nOrderStatus = 57
        self.tick(10, 11)
        self.assertIn("废单", self.q.load_last(self.c.day)["halt"])

    def test_wrong_side_or_external_order(self):
        row = self.pending()
        row.m_strOptName = "证券卖出"
        with self.assertRaisesRegex(ValueError, "方向"):
            self.tick(10, 11)
        row.m_strRemark = "other"
        with self.assertRaisesRegex(ValueError, "未识别"):
            self.tick(10, 12)

    def test_sending_bad_quote_never_dispatches(self):
        self.fake_live()
        self.c.stale = True
        with self.assertRaisesRegex(ValueError, "指定分钟"):
            self.tick(10, 10)
        self.q.passorder.assert_not_called()
        self.assertTrue(self.q.load_last(self.c.day)["halt"])


if __name__ == "__main__":
    unittest.main()

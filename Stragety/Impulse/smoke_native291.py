# -*- coding: utf-8 -*-
# python -I -B -S Stragety/Impulse/smoke_native291.py [报告路径]。仅标准库和构造行情，见V291.md。
from datetime import datetime, timedelta
from hashlib import sha256
import json
import os
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import traceback


SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "MyPy-Q", "QMT_宽基脉冲_v291_起始计时模拟.py")
DIGEST = "2ade499e1faf8a146367fd9cd2683a1a136e83824ce43b763aa35b23f43bf75a"


class Frame(SimpleNamespace):
    def __len__(self):
        return len(self.index)

    def itertuples(self):
        return [SimpleNamespace(close=10., low=9.99, high=10.01, preClose=10., amount=2e8, volume=5000) for day in self.index]


class Demo:
    do_back_test = False

    def __init__(self, root):
        self.root = str(root)
        self.date = datetime(2026, 3, 30)
        self.calendar = [(self.date-timedelta(days=n)).strftime("%Y%m%d") for n in range(28, -1, -1)
                         if (self.date-timedelta(days=n)).weekday() < 5]
        self.day = self.calendar[-1]
        self.reload()

    def reload(self):
        with open(SOURCE, "rb") as f:
            raw = f.read().replace(b"\r\n", b"\n")
        if sha256(raw).hexdigest() != DIGEST:
            raise ValueError("paper script differs")
        self.q = ModuleType("paper")
        exec(compile(raw, SOURCE, "exec"), self.q.__dict__)
        self.q._log = lambda text: None
        self.q.check()
        fs = SimpleNamespace(join=os.path.join, dirname=os.path.dirname, expanduser=lambda _: self.root)
        self.q.os = SimpleNamespace(path=fs, makedirs=os.makedirs, listdir=os.listdir, fsync=os.fsync, replace=os.replace)
        self.q.observed_at = lambda: self.now
        self.q.init(self)

    def is_last_bar(self):
        return True

    def run_time(self, name, frequency, start, exchange):
        assert name == "pulse_timer" and frequency == "3nSecond" and exchange == "SH"

    def get_trading_dates(self, symbol, start, end, count, period):
        assert len(self.calendar) == count == 21 and end == self.day
        return self.calendar

    def get_market_data_ex(self, fields, codes, period, start_time, end_time, count, dividend_type,
                           fill_data, subscribe):
        if period == "1d":
            assert end_time == self.calendar[-2] and not subscribe
            return {k: Frame(index=self.calendar[:-1]) for k in codes}
        if period == "1m" and not subscribe:
            assert self.t == 6 and codes == ["510300.SH"]
            days = self.calendar[-12:-1]
            assert start_time == days[0]+"093000" and end_time == days[-1]+"150000"
            times = list(range(570, 691)) + list(range(781, 901))
            labels = [day+"%02d%02d00" % (v//60, v % 60) for day in days for v in times]
            return {codes[0]: Frame(index=labels)}
        if start_time != end_time:
            return {}
        assert end_time == self.q.stamp(self.day, 30 if self.t == 33 else self.t-2)
        frames = {}
        for symbol in codes:
            px = 10.4 if symbol == "510300.SH" else 10.
            row = dict(close=px, low=px-.01, high=px+.01, amount=500000*px, volume=5000)
            frames[symbol] = Frame(index=[end_time], iloc=[row])
        return frames

    def get_full_tick(self, codes):
        return {k: dict(timetag=self.now.strftime("%Y%m%d %H:%M:%S"), lastPrice=10., lastClose=10.,
                        askPrice=[10.01, 10.02, 10.03, 10.04, 10.05], bidPrice=[9.99, 9.98, 9.97, 9.96, 9.95],
                        askVol=[2, 3, 4, 5, 6], bidVol=[1, 2, 3, 4, 5], volume=5000) for k in codes}

    def pulse(self, t):
        self.t = t
        self.now = self.date+timedelta(minutes=569+t, seconds=3)
        self.q.pulse_timer(self)
        assert not self.q._RUNTIME.get("error"), self.q._RUNTIME

    def run(self):
        for t in (6, 33, 40, 41):
            self.pulse(t)
        s = self.q.load_last(self.day)
        assert not s["positions"] and len(s["orders"]) == 5
        self.reload()
        self.pulse(41)
        assert s == self.q.load_last(self.day)
        self.pulse(42)
        self.pulse(43)
        s = self.q.load_last(self.day)
        assert s["clock"]["origin"]["source"] == "ten"
        assert s["clock"]["qualified"] and not s["clock"]["plain"]
        assert s["clock"]["first"] == self.day
        assert s["done"] and not s["halt"] and s["mode"] == "jump"
        assert all(o["depth_check"]["lots"] == 3 and o["final"] == 900 for o in s["orders"].values())
        assert len(s["positions"]) == 5 and set(s["positions"].values()) == {900}
        page = self.q.path_for(self.day)[:-5]+".html"
        with open(page, encoding="utf8") as f:
            assert f.read() == self.q.paper_page(s)
        return dict(runtime=sys.version.split()[0], digest=DIGEST, synthetic=True, restart=True,
                    source=s["clock"]["origin"]["source"], qualified=s["clock"]["qualified"],
                    count=len(s["orders"]), cash=s["cash"], holdings=s["positions"], day=s["day"])


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("assertions needed")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            result = Demo(tmp).run()
    except Exception:
        result = dict(error=traceback.format_exc())
    text = json.dumps(result, ensure_ascii=True)
    if len(sys.argv) > 1:
        with open(sys.argv[1], "x", encoding="ascii") as output:
            output.write(text)
    else:
        print(text)
    sys.exit(int("error" in result))

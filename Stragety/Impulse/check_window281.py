# -*- coding: utf-8 -*-
# 离线核验 python Stragety/Impulse/check_window281.py。V281.md。
# 按V280定时器模拟连续账户，逐笔比较原基准及合成跨窗案例，不连接终端。
from hashlib import sha256
import importlib.util
import json
from types import SimpleNamespace

import pandas as pd

from check_latency280 import compare
from check_timer280 import OUT as BASELINE, TimerCounter, run
from main_data import ROOT
from observation_core import require


OUT = ROOT/"v281"
SCRIPT = "bf2da1d38f14fa34cd1b6eedd2e10ea4b30905cd59a7a5dddcdaf24b59e6b3a3"


def model():
    from pathlib import Path
    path = Path(__file__).resolve().parents[1]/"MyPy-Q"/"QMT_宽基脉冲_v281_逐笔时窗.py"
    require(sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == SCRIPT, "wrong script")
    spec = importlib.util.spec_from_file_location("impulse281", path)
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    require(q.NAME == "Impulse281" and q.MODE == "OBSERVE" and not q.ACCOUNT and q.LIVE_CAPITAL == 0,
            "expected unconfigured copy")
    return q


class WindowCounter(TimerCounter):
    load_script = staticmethod(model)

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        require(context is self and (kind, account, price_type, name, quick) == (1101, "mock", 11, self.model.NAME, 1),
                "unexpected interface")
        require(op in (23, 24) and key not in self.orders, "order repeated")
        state = self.read_state()
        order = state["orders"][key]
        code = symbol[:6]
        require(symbol == self.model.symbol(code) and code in self.model.STOCKS and order["code"] == code,
                "unexpected code")
        require(order["price_check"]["status"] == "unknown" and "depth_check" not in order, "invented book")
        require(self.model.same_window(state["day"], order["start"], self.now), "late order")
        quote = state["evidence"][str(self.t)]["quotes"][code]
        side = 1 if op == 23 else -1
        require((qty, price, side) == (order["qty"], order["limit"], order["side"]), "order differs")
        require(not quote["outside"] and quote["volume"] ==
                self.m.bars[self.i, self.t-2, self.indices[code], 4], "volume or amount")
        require(qty > 0 and (side == 1 or qty <= self.free[code]), "quantity")
        self.orders[key] = SimpleNamespace(m_strRemark=key, m_strInstrumentID=code, m_nVolumeTotalOriginal=qty,
                                           m_dLimitPrice=price, m_strOrderSysID="S"+key, m_nOrderStatus=50,
                                           m_nVolumeTraded=0, side=side)
        self.router.place(self.t, (key, code, side, qty, price), "strict", self.events)

    def run_day(self, i):
        result = super().run_day(i)
        record = json.loads(self.ledger.read_bytes())
        require(not record.get("window_misses"), "miss in normal case")
        for row in record["orders"].values():
            expected = self.model.stamp(self.today, row["start"]-1)[:12]
            require("".join(v for v in row["call_check"] if v.isdigit())[:12] == expected, "wrong check")
        return result


def check():
    OUT.mkdir(exist_ok=True, parents=True)
    times = compare(WindowCounter)
    times.to_csv(OUT/"latency.csv", index=False)
    print(times.to_string(index=False), flush=True)
    require(times.sent.tolist() == [5, 0, 0, 0, 1] and times.sent.equals(times.recorded)
            and not times.after_minute.any() and not times.on_time.iloc[1], "clock mismatch")
    run(OUT, WindowCounter)
    for name in ("timer.csv", "sessions.csv"):
        reference = pd.read_csv(BASELINE/name)
        actual = pd.read_csv(OUT/name)
        pd.testing.assert_frame_equal(actual, reference, check_exact=True)
    print("V280 daily and annual results identical")


if __name__ == "__main__":
    check()

# -*- coding: utf-8 -*-
# python -I -B -S Stragety/Impulse/smoke_native302.py [报告路径]。见V302.md。仅合成时钟及行情。
import json
import os
import sys
import tempfile
import traceback
from types import ModuleType

HERE = os.path.dirname(os.path.abspath(__file__))
fixture = ModuleType("fixture")
fixture.__file__ = os.path.join(HERE, "smoke_native291.py")
with open(fixture.__file__, "rb") as fixture_file:
    exec(compile(fixture_file.read(), fixture.__file__, "exec"), fixture.__dict__)
fixture.SOURCE = os.path.join(os.path.dirname(HERE), "MyPy-Q", "QMT_宽基脉冲_v302_逐日计时模拟.py")
fixture.DIGEST = "3009f2665431c0551dec692c94877961a82a77794c43bde2c1ec59fe285a09cb"


class Mixed(fixture.Demo):
    def get_market_data_ex(self, fields, codes, period, start_time, end_time, count, dividend_type, fill_data,
                           subscribe):
        data = super().get_market_data_ex(fields, codes, period, start_time, end_time, count, dividend_type,
                                          fill_data, subscribe)
        if not subscribe:
            frame = data["510300.SH"]
            if period == "1m":
                frame.index = frame.index[-241:]
            original = frame.itertuples
            def values():
                items = original()
                items[-2 if period == "1m" else -1].high = 10.30
                return items
            frame.itertuples = values
        return data

    def run(self):
        for t in (6, 33, 40, 41):
            self.pulse(t)
        first = self.q.load_last(self.day)
        self.reload()
        self.pulse(41)
        assert self.q.load_last(self.day) == first
        for t in (42, 43):
            self.pulse(t)
        s = self.q.load_last(self.day)
        clock = s["clock"]
        origin = clock["origin"]
        assert origin["source"] == "mixed" and origin["needed"] == origin["used"] == self.calendar[-2:-1]
        assert clock["qualified"] and s["done"] and not s["halt"] and len(s["orders"]) == 5
        assert sorted(s["positions"].values()) == [900]*5
        return dict(runtime=sys.version.split()[0], synthetic=True, source=origin["source"], used=origin["used"],
                    checked=clock["qualified"], cash=s["cash"], restart=True, holdings=s["positions"])


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory() as tmp:
            plain = fixture.Demo(tmp).run()
        with tempfile.TemporaryDirectory() as tmp:
            partial = Mixed(tmp).run()
        assert plain["cash"] == partial["cash"] and plain["holdings"] == partial["holdings"]
        result = dict(full=plain, mixed=partial)
    except Exception:
        result = dict(error=traceback.format_exc())
    text = json.dumps(result, ensure_ascii=True)
    if len(sys.argv) == 2:
        with open(sys.argv[1], "x", encoding="ascii") as stream:
            stream.write(text)
    else:
        print(text)
    sys.exit(int("error" in result))

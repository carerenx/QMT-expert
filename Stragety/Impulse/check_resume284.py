# -*- coding: utf-8 -*-
# 离线 python Stragety/Impulse/check_resume284.py，逐日定时器和逐股首批中断对照见V284.md。
# 只加载默认观察版本到模拟柜台，基线走临时账本，独立分支用内存账本。
from hashlib import sha256
import importlib.util
from pathlib import Path

import pandas as pd

from check_latency280 import compare
from check_retry283 import Resume, run as run_branches
from check_timer280 import run as run_timer
from check_window281 import OUT as PREVIOUS, WindowCounter
from main_data import ROOT
from observation_core import require


OUT = ROOT/"v284"
SCRIPT = "81916977bee3f59b99a205bf34a0495f5888fa411b6030c1925fa57989e663d6"


def model():
    path = Path(__file__).resolve().parents[1]/"MyPy-Q"/"QMT_宽基脉冲_v284_未送重算.py"
    require(sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == SCRIPT, "wrong script")
    spec = importlib.util.spec_from_file_location("impulse284", path)
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    require(q.NAME == "Impulse284" and q.MODE == "OBSERVE" and not q.ACCOUNT and q.LIVE_CAPITAL == 0,
            "expected unconfigured copy")
    return q


class NativeTimer(WindowCounter):
    load_script = staticmethod(model)


def normal():
    OUT.mkdir(exist_ok=True, parents=True)
    times = compare(NativeTimer)
    times.to_csv(OUT/"latency.csv", index=False)
    require(times.sent.tolist() == [5, 0, 0, 0, 1] and times.sent.equals(times.recorded)
            and not times.after_minute.any() and not times.on_time.iloc[1], "clock mismatch")
    run_timer(OUT, NativeTimer)
    for name in ("timer.csv", "sessions.csv", "latency.csv"):
        reference = pd.read_csv(PREVIOUS/name)
        actual = pd.read_csv(OUT/name)
        pd.testing.assert_frame_equal(actual, reference, check_exact=True)
    print("normal V281 cases, timer, and sessions matched")


class NativeBranches(Resume):
    load_script = staticmethod(model)

    def install(self):
        # Use native skip_window and dispatch. Only the broker and clock are simulated.
        require(self.model.skip_window.__module__ == "impulse284", "unexpected override")

    def verify_omissions(self, orders, missing):
        super().verify_omissions(orders, missing)
        if self.cut is None:
            return
        state = self.read_state()
        miss = state["window_misses"][0]
        eligible = miss.get("eligible", {})
        links = {k: o for k, o in state["orders"].items() if "replaces_unsent" in o}
        require(set(eligible) == (set(missing) if self.cut else set()), "eligibility")
        require(len(links) == len(self.retry_at), "wrong number of links")
        for order in links.values():
            code = order["code"]
            original = "I" + state["day"] + ("%02d" % self.start) + code
            require(order["side"] == 1 and order["start"] == self.retry_at[code]
                    and original == order["replaces_unsent"] and original not in state["orders"]
                    and eligible[code] == dict(key=original, budget=self.budget_at_cut[code]), "lineage")


def interrupted():
    target = OUT/"branches"
    run_branches(target, NativeBranches)
    for name in ("cases", "summary", "names", "qty"):
        reference = Path(__file__).with_name("V283_" + name + ".csv")
        require(reference.read_text(encoding="utf8") == (target/(name+".csv")).read_text(encoding="utf8"),
                "V283 differs " + name)
    print("all four V283 tables and all native order links matched")


if __name__ == "__main__":
    normal()
    interrupted()

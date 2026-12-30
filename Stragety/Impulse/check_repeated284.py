# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_repeated284.py。见V284.md。离线检查首日每个买入批次都跨分钟。
from datetime import timedelta
from pathlib import Path

import pandas as pd

from check_partial282 import baseline, branch, describe
from check_resume284 import OUT, NativeBranches, model
from check_retry283 import deviation
from observation_core import require
from selection_core import assemble_pool, market_cache


class Repeated(NativeBranches):
    def second(self, minute):
        if self.cut and self.start <= minute < self.start + 20:
            return 59
        return 3

    def submit(self, op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        super().submit(op, kind, account, symbol, price_type, price, qty, name, quick, key, context)
        if op == 23 and self.cut and self.t > self.start:
            require(self.now.second == 59, "timing")
            self.now += timedelta(seconds=1)

    def verify_crossings(self, misses):
        require(len(set(m["minute"] for m in misses)) == len(misses), "repeated minute")
        orders = self.read_state()["orders"]
        for m in misses:
            require(len(m["entered"]) == 1 and m["unsent"] and m["step"] == "before_save", "wrong cut")
            key = m["entered"][0]
            require(orders[key]["start"] == m["minute"] and orders[key]["side"] == 1, "wrong order")

    def step(self, i, prior, cut=None):
        result = super().step(i, prior, cut)
        if cut:
            buys = [o for o in result["orders"] if o.side == 1]
            require(len(buys) == len(set(o.minute for o in buys)), "more than one call")
            ledger = self.read_state()
            result["crossings"] = len(ledger["window_misses"])
            crossings = ledger["window_misses"]
            details = []
            for o in buys:
                skipped = next((m["unsent"] for m in crossings if m["minute"] == o.minute), [])
                bar = self.m.bars[i, o.minute-2, self.indices[o.code]]
                last_report = max((f.detail for f in result["fills"] if f.start == o.minute and f.code == o.code),
                                  default=None)
                details.append(dict(day=result["day"], code=o.code, start=o.minute, limit=o.limit,
                                    capacity=int(bar[4]*.01)//100*100, submit=o.submit, filled=o.qty,
                                    fill_price=o.price, fee=o.fee, last_detail=last_report,
                                    skipped=" ".join(skipped), allocation=result["allocation"][o.code],
                                    left_close=ledger["budget"][o.code]))
            result["details"] = details
        return result


def run(output=OUT, counter_type=Repeated):
    root = output/"repeated"
    root.mkdir(exist_ok=True, parents=True)
    codes = model().STOCKS
    cache = market_cache(codes, root)
    require(len(cache[0]) == 106 and len(cache[1]) == 1437, "coverage")
    print("audited", len(cache[0]), cache[1][0], cache[1][-1], flush=True)
    market = assemble_pool("original", codes, cache[0], cache[1])
    counter = counter_type(market)
    paths = baseline(counter)
    base = paths[0]
    single = pd.read_csv(Path(__file__).with_name("V283_cases.csv")).query("sent==1").set_index("day")
    rows = []
    details = []
    for i, seed in paths[1].items():
        trial = branch(counter, base, seed, i, 1)
        item = trial[i]
        day = item["day"]
        details.extend(item["details"])
        old = single.loc[day]
        missing = sorted(set(item["missed"])-set(item["retry"]))
        changes = {c: item["pos"].get(c, 0)-base[i]["pos"].get(c, 0)
                   for c in set(item["pos"]) | set(base[i]["pos"])}
        result = describe(base, trial, 1)
        wait = max(item["retry"].values(), default=item["minute"])-item["minute"]
        rows.append(dict(day=day, phase=item["phase"], mode=item["mode"], first=item["minute"],
                         cuts=item["crossings"], delayed=len(item["missed"]), attempted=len(item["retry"]),
                         latest_delay=wait, missing=" ".join(missing), lost=result["lost"],
                         changes=" ".join(f"{c}={v:+d}" for c, v in sorted(changes.items()) if v),
                         single_error=old.retry_error, error=deviation(counter, i, item["pos"], base[i]["pos"]),
                         single_cash=old.after_cash, cash_delta=result["cash_at_exit_diff"],
                         stranded=result["stranded_diff"], shift=result["last_held_shift"], end=result["end"],
                         settled=result["settled"], common=str(result["end"]) == str(old.end)))
    pd.DataFrame(details).to_csv(output/"calls.csv", index=False, float_format="%.6f")
    frame = pd.DataFrame(rows)
    frame.to_csv(output/"repeated.csv", index=False, float_format="%.6f")
    require(len(frame) == 56 and frame.settled.all() and frame.common.all(), "check common settlement")
    print(frame.groupby("phase")[["delayed", "attempted", "lost", "cuts"]].sum())
    print(frame.loc[frame.error.ne(0)].to_string(index=False))
    print("medians", frame.single_cash.abs().median(), frame.cash_delta.abs().median(),
          "largest", frame.cash_delta.abs().max(), "delay", frame.latest_delay.max())


if __name__ == "__main__":
    run()

# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_revision256.py. Offline, no broker. See V256.md."""
from decimal import Decimal
import json
import subprocess
import sys

import pandas as pd

from check_preopen255 import EARLY, PARENT, prior_data, verify_or_seal
from check_qmt253 import strategy
from observation_core import require
from overlap_check_core import compare, FIELDS
from paired_journal_core import COLUMNS
from pretrade_quote_core import differences, digest, universe
from single_sheet_core import DAY, load
from snapshot255 import CODES, HERE, RAW
from watch_review_core import sources

ROOT = RAW.parents[1]
OUT = ROOT / "v256"
IDS = {38: "9ae823241c8f2a39d3c65ab43cded0b97cd353a4c1939ba901397226aa45525e",
       39: "e0948256d01294edcba5f1095835d1c43b57a8222a0fd2f9edec7692a9f3f13e"}


def records(scope):
    result = {}
    for index, expected in IDS.items():
        body = (ROOT / "v203" / DAY / str(index) / "record.json").read_bytes()
        record = json.loads(body)
        context = record["context"]
        require(digest(body) == expected and context["parent"] == PARENT and context["scope"] == scope
                and context["index"] == index and context["day"] == DAY, "changed pretrade snapshot")
        result[index] = dict(record=record, differences=differences(record, RAW))
    return result


def revise(rows, named):
    """One comparison per security, not per duplicated appearance in the two scenario groups."""
    checks = []
    for index, entry in rows.items():
        seen = set()
        require(index in IDS, "unknown snapshot")
        for row in entry["differences"]:
            c = row["code"]
            early = row["early"]
            later = row["final"]
            label = early["label"]
            require(row["age"] in (2, 3) and label == later["label"] and label == str(1000 + index-30 + 2-row["age"])
                    and (c, label) not in seen, "wrong or repeated label")
            seen.add((c, label))
            if c == "510300":
                continue
            keys = ("close", "volume", "turnover", "lots", "buy", "sell")
            changes = {k: int(Decimal(str(early[k])) != Decimal(str(later[k]))) for k in keys}
            require(set(row["changed"]) == {k for k in keys if changes[k]}, "wrong revision")
            checks.append(dict(received=str(1000+index-30), label=label, code=c, **changes))
        require(len(seen) == len(named)*2 and {c for c, label in seen} == set(named), "missing data")
    require(set(rows) == set(IDS), "incomplete comparison")
    return pd.DataFrame(checks)


def native_signal(q, prior, quote, mode):
    dates = [d.replace("-", "") for d in prior["dates"]]
    prices = {c: dict(close=quote["close"][j], ref=quote["reference"][j], volume=quote["volume"][j])
              for j, c in enumerate(CODES)}
    if mode != "cash":
        scale = Decimal(".94" if mode == "dip" else "1.06")
        prices[q.ETF]["close"] = float(scale * Decimal(str(prices[q.ETF]["ref"])))
    history = {c: [(prior["close"][i][j], prior["reference"][i][j], prior["turnover"][i][j])
                   for i in range(20)] for j, c in enumerate(CODES)}
    return q.new_day(None, DAY.replace("-", ""), dates, history, prices, {})


def check_native(frame, prior, pair, scope):
    q = strategy()
    for quote in pair.values():
        empty = native_signal(q, prior, quote, "cash")
        require(empty["mode"] == "cash" and not q.propose(empty, 41, {}, 50000., {}), "unexpected live signal")
        for (mode, age, version), part in frame.groupby(["mode", "age", "version"]):
            state = native_signal(q, prior, quote, mode)
            require(state["targets"] == scope["groups"][mode] == part.code.tolist(), "target order")
            ticks = {row.code: dict(close=row.close, ref=state["refs"][row.code], volume=row.volume)
                     for row in part.itertuples()}
            orders = {o["code"]: o for o in q.propose(state, 41, ticks, 50000., {})}
            require(len(orders) == part.submitted.sum(), "number of orders")
            for row in part.itertuples():
                require(abs(state["budget"][row.code] - row.slot) < 1e-6, "budget")
                require(q.limit_price(ticks[row.code], 1) == row.limit, "limit mismatch")
                require(orders.get(row.code, {}).get("qty", 0) == row.qty, "quantity mismatch")


def contrasts(frame):
    details = []
    require(len(frame) == 60 and set(frame["mode"]) == {"dip", "jump"}
            and set(frame["age"]) == {2, 3} and set(frame.version) == {"t08", "t09", "next_day"}
            and not frame.duplicated(["mode", "age", "code", "version"]).any(), "invalid scenario set")
    for (mode, age), sample in frame.groupby(["mode", "age"]):
        after = sample[sample.version == "next_day"].set_index("code")
        require(len(sample) == 15 and len(after) == 5, "missing version")
        if age == 2:
            # 10:09 is unchanged when the *other* bar (10:08) is varied.
            require(sample[sample.version == "t08"].set_index("code").drop(columns="version").equals(
                sample[sample.version == "t09"].set_index("code").drop(columns="version")), "10:09 changed")
        for stamp in (["t09"] if age == 2 else ["t08", "t09"]):
            before = sample[sample.version == stamp].set_index("code")
            require(before.index.equals(after.index) and len(before) == 5, "unmatched comparison")
            row = dict(mode=mode, age=age, label=1011-age, received=1000+int(stamp[1:]))
            for key in FIELDS:
                difference = before[key] != after[key]
                if key == "slot":
                    difference = (before[key] - after[key]).abs() > 1e-6
                row[key] = int(difference.sum())
            details.append(row)
    return pd.DataFrame(details)


def run():
    if not __debug__ or len(sys.argv) != 1:
        raise ValueError("offline check, no arguments")
    verify_or_seal()
    proof = subprocess.run([sys.executable, str(HERE/"Impulse_v238_partial.py")], capture_output=True,
                           check=True, timeout=240, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    meta = json.loads(proof.stdout)
    require(meta["read_only"] and not meta["orders_allowed"] and meta["close"] == "missed"
            and not meta["advance_allowed"] and meta["mode"] == "cash", "requires missed close")
    seed = load()
    prior = seed[0]
    quotes = sources(EARLY, DAY, CODES)
    scope = universe(dict(prepared=seed[2], observed=dict(mode="cash", targets=[], carried=False)), *quotes)
    archive = records(scope)
    checks = revise(archive, scope["codes"])
    bars = [dict(day=d, minute=240, codes=CODES, **{k: prior[k][i] for k in COLUMNS})
            for i, d in enumerate(prior["dates"])]
    # Existing comparison uses the internal name "close" for its third vector. Here it is next-day only.
    frame = pd.DataFrame(compare(DAY, bars, quotes[0], scope, archive, True))
    frame["version"] = frame.version.replace("close", "next_day")
    keys = ["mode", "age", "code", "version"]
    require(len(frame) == 60 and not frame.duplicated(keys).any(), "incomplete results")
    old = pd.read_csv(ROOT/"v237"/"morning"/"scenarios.csv", dtype={"code": str}, float_precision="round_trip")
    pd.testing.assert_frame_equal(frame[frame.version != "next_day"].set_index(keys).sort_index(),
                                  old.set_index(keys).sort_index(), check_exact=True)
    check_native(frame, prior, quotes[0], scope)
    report = contrasts(frame)
    summary = checks.groupby(["received", "label"]).sum(numeric_only=True).reset_index()
    require(prior_data()["state"]["mode"] == "cash" and records(scope) == archive, "inputs changed")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, table in [("fields", summary), ("batch", report), ("details", frame), ("checks", checks)]:
        table.to_csv(OUT/(name+".csv"), index=False)
    print(summary.to_string(index=False))
    print(report.to_string(index=False))
    print(frame.loc[frame.groupby(["mode", "age", "code"]).qty.transform("nunique") > 1].to_string(index=False))


if __name__ == "__main__":
    run()

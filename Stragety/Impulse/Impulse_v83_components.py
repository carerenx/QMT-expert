# 离线复核：python Stragety/Impulse/Impulse_v83_components.py。无实盘入口，见 V83.md。
# V72 原池与五外部池。10点广度55/35%切换；突破早盘涨超3%、相对强度超1.10，续持须>0.88。
# 弱市3/10日跌超3/5%后，早盘增长倍数>0.97者按反弹分选一股，最多8天。每侧40分钟、参与率5%。
# 分别关闭一条分支、随机化合格候选排名、滞后市场开关或完整计划。固定名单及阈值。
# 补充检查：同一命令追加 --cross，先生成常规结果。互换开关并逐次限制原池单日新开仓。
# 续持敏感性：同一命令追加 --hold，在常规结果后对照0、0.84、0.88、0.92、1和不续持。
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import main_core as core
from breadth_core import market

ROOT = Path(__file__).resolve().parents[2]/"output"/"impulse"
OUT = ROOT/"v83"
FAMILIES = ("random_bull", "random_dip", "random_both", "lag_gate")


def lag(values, length, fill):
    result = np.full_like(values, fill)
    result[length:] = values[:-length]
    return result


class Signals:
    def __init__(self, m):
        study = core.Release(m)
        study.initialize()
        self.gate = study.gates["wide20"]
        self.panic = study.hits[3] | study.hits[10]
        raw = study.strength((5,10,20))
        self.keep = study.mask & (raw > .88)
        self.bull = np.where(study.liquid & (study.bounce > 1.03) & (raw > 1.1), raw, -1.)
        self.dip = np.where(study.liquid & (study.bounce > .97), study.bounce**1.5/study.past[5], -1.)
        self.days = m.days

    def plan(self, variant="fixed", random=None, shift=0):
        gate = self.gate
        panic = self.panic
        bull = self.bull
        dip = self.dip
        if shift:
            gate = lag(gate, shift, False)
            panic = lag(panic, shift, False)
        if variant == "all_bull":
            gate = np.ones_like(gate)
        if variant == "all_dip":
            gate = np.zeros_like(gate)
        if variant in ("random_bull","random_both"):
            bull = np.where(bull>0, random[0], -1.)
        if variant in ("random_dip","random_both"):
            dip = np.where(dip>0, random[1], -1.)
        keep = self.keep & gate[:, None]
        if variant == "no_keep":
            keep[:] = False
        plan = core.rotate(bull, keep, gate, 30, None)
        if variant == "only_dip":
            plan[:, :-1] = -1
        if variant == "only_bull":
            return plan
        pick = dip.argmax(axis=1)
        end = 0
        for i in np.flatnonzero(~gate & panic & (pick>0)):
            if i < end:
                continue
            end = i
            while end < min(len(gate), i+8) and not gate[end]:
                end += 1
            plan[i:end, :-1] = pick[i]
        return plan


def stats(m, plan, start=2021, stop=None):
    nav = core.replay(m, plan, start, 100000, 40, "normal", stop=stop, return_curve=True,
                      execution="directional", participation=.05)
    path = np.r_[100000,nav]
    years = (nav.index[-1]-m.days[m.days.get_loc(nav.index[0])-1]).days/365.25
    return {"cagr":(path[-1]/100000)**(1/years)-1, "dd":(path/np.maximum.accumulate(path)-1).min()}


def evaluate(m, plan, variant, trial=0):
    row = dict(pool=m.pool, variant=variant, trial=trial, **stats(m,plan))
    late = stats(m, plan, 2024)
    row["late"] = late["cagr"]
    row["late_dd"] = late["dd"]
    return row


def fixed_tests(m, s, fixed, folder):
    for label in ("fixed","only_bull","only_dip","no_keep","all_bull","all_dip","delay1","delay2","delay5"):
        if label.startswith("delay"):
            plan = lag(fixed, int(label[-1]), -1)
            plan[:, -1] = 30
        else:
            plan = s.plan(label)
        row = evaluate(m, plan, label)
        row["early"] = stats(m, plan, stop=m.days.searchsorted("2024"))["cagr"]
        if label in ("fixed","only_bull","only_dip"):
            for case in ("normal","adverse"):
                result = core.execute(m, plan, folder/label, 40, .05, scenario=case)
                row[case] = result["cagr"]
                if case == "normal":
                    row["fills"] = result["trades"]
                    np.testing.assert_allclose(row["normal"], row["cagr"])
            if m.pool == "A" and label == "fixed":
                for file in (folder/label).glob("*.csv"):
                    assert file.read_bytes() == (ROOT/"v72/fixed"/file.name).read_bytes()
        yield row


def run(pool):
    m = market(pool)
    assert len(m.days) == 1598 and m.days[0] == pd.Timestamp("2020-01-02")
    assert m.days[-1] == pd.Timestamp("2026-08-06")
    folder = OUT/pool
    folder.mkdir(exist_ok=True, parents=True)
    s = Signals(m)
    fixed = s.plan()
    np.testing.assert_array_equal(fixed, core.fixed(m))
    pd.Series(m.codes[1:], name="code").to_csv(folder/"codes.csv", index=False)
    table = pd.DataFrame(fixed_tests(m, s, fixed, folder))
    table.to_csv(folder/"fixed.csv", index=False)
    print(pool, table.cagr.round(4).tolist(), flush=True)
    choices = pd.DataFrame(dict(gate=s.gate, panic=s.panic, bull=(s.bull>0).sum(axis=1),
                                dip=(s.dip>0).sum(axis=1), target=fixed[:, -2]),index=m.days)
    choices.loc["2021":].to_csv(folder/"choices.csv", index_label="date")
    rng = np.random.default_rng(83001+"ABCDEF".index(pool))
    controls = []
    for k in range(50):
        scores = rng.random((2, *s.bull.shape))+1
        for family in FAMILIES[:3]:
            plan = s.plan(family, random=scores)
            np.testing.assert_array_equal(plan[:, -2]>0, fixed[:, -2]>0)
            controls.append(evaluate(m, plan, family, k))
        shift = 20+4*k
        controls.append(evaluate(m, s.plan(shift=shift), "lag_gate", shift))
    pd.DataFrame(controls).to_csv(folder/"controls.csv", index=False)
    print(pool, "done", flush=True)


def aggregate():
    pools = "ABCDEF"
    lists = [pd.read_csv(OUT/p/"codes.csv", dtype=str).code.tolist() for p in pools]
    codes = sum(lists, [])
    assert len(set(codes)) == len(codes) == 715
    for file in ("fixed.csv","controls.csv"):
        table = pd.concat([pd.read_csv(OUT/p/file) for p in pools], ignore_index=True)
        table.to_csv(OUT/file, index=False)
    fixed = pd.read_csv(OUT/"fixed.csv").query('variant=="fixed"').set_index("pool")
    rows = []
    for key, g in table.groupby(["pool","variant"]):
        assert len(g)==50 and g.trial.is_unique
        row = dict(pool=key[0], family=key[1])
        for field in ("cagr","late"):
            values = g[field]
            reference = fixed.loc[key[0], field]
            row[field] = reference
            row[field+"_median"] = values.median()
            row[field+"_max"] = values.max()
            row[field+"_beat"] = int((values>reference+1e-10).sum())
            row[field+"_equal"] = int((abs(values-reference)<1e-10).sum())
            row[field+"_delta"] = reference-values.median()
        row["consistent"] = min(row["cagr_delta"],row["late_delta"])>1e-10
        rows.append(row)
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT/"summary.csv", index=False)
    print(summary.pivot(index="pool",columns="family",values="consistent"))


def skip_one(m, plan):
    ledger = pd.read_csv(OUT/"A/fixed/2021_100000_40_normal.csv", dtype={"code":str}, parse_dates=["date"])
    grouped = dict(list(ledger.groupby("date")))
    shares = np.zeros(len(m.codes))
    events = []
    for i, date in enumerate(m.days):
        shares = np.floor(shares*m.split[i]+1e-8)
        if date not in grouped:
            continue
        for order in grouped[date].itertuples():
            j = m.codes.index(order.code)
            if order.qty>0 and shares[j]==0:
                assert shares.sum()==0 and plan[i,-2]==j
                events.append((i,j))
            shares[j] += order.qty
            assert shares[j]>=0
    rows = []
    for i, j in events:
        trial = plan.copy()
        targets = trial[i,:-1]
        targets[targets==j] = -1
        result = evaluate(m, trial, "missed")
        result.update(date=m.days[i], code=m.codes[j], next_day_same=bool(i+1<len(plan) and plan[i+1,-2]==j))
        rows.append(result)
    frame = pd.DataFrame(rows)
    assert frame.date.is_unique
    frame.to_csv(OUT/"missed.csv",index=False)
    print("missed",len(frame),frame.cagr.describe(),flush=True)


def cross(pool):
    m = market(pool)
    s = Signals(m)
    reference = s.plan()
    actual = pd.read_csv(OUT/pool/"fixed.csv", index_col="variant").loc["fixed"]
    rows = []
    for other in "ABCDEF":
        context = pd.read_csv(OUT/other/"choices.csv", parse_dates=["date"], index_col=0)
        start = m.days.searchsorted("2021")
        assert context.index.equals(m.days[start:])
        assert context.gate.dtype == bool and context.panic.dtype == bool
        # Include the original source's warm-up switch history for any episode spanning January.
        warm = pd.read_csv(OUT/other/"warm.csv", index_col=0, parse_dates=[0])
        all_days = pd.concat([warm,context[["gate","panic"]]])
        assert all_days.index.equals(m.days)
        s.gate = all_days.gate.to_numpy(dtype=bool)
        s.panic = all_days.panic.to_numpy(dtype=bool)
        plan = s.plan()
        row = evaluate(m,plan,other)
        row["adverse"] = core.replay(m,plan,2021,100000,40,"adverse",execution="directional",participation=.05)
        if pool==other:
            np.testing.assert_array_equal(plan,reference)
            for key in ("cagr","dd","late","adverse"):
                np.testing.assert_allclose(row[key],actual[key],atol=1e-10,rtol=0)
        rows.append(row)
    pd.DataFrame(rows).to_csv(OUT/pool/"cross.csv",index=False)
    if pool == "A":
        skip_one(m,reference)
    print("cross",pool,flush=True)


def warm(pool):
    # Only the first 243 sessions are used here. Market validates the entire source before use.
    m = market(pool)
    s = Signals(m)
    table = pd.DataFrame({"gate":s.gate, "panic":s.panic}, index=m.days)
    table.loc[:"2020"].to_csv(OUT/pool/"warm.csv", index_label="date")
    print("warm",pool,flush=True)


def hold(pool):
    m = market(pool)
    signals = Signals(m)
    raw = core.Release(m)
    strength = raw.strength((5,10,20))
    baseline = pd.read_csv(OUT/pool/"fixed.csv",index_col="variant")
    rows = []
    for level in [0., .84, .88, .92, 1., None]:
        name = "none" if level is None else f"{level:.2f}"
        if level is not None:
            signals.keep = raw.mask & (strength>level)
            plan = signals.plan()
        else:
            plan = signals.plan("no_keep")
        row = evaluate(m, plan, name)
        if level is None or level == .88:
            ref = baseline.loc["no_keep" if level is None else "fixed"]
            for key in ["cagr","dd","late"]:
                np.testing.assert_allclose(row[key],ref[key],rtol=0,atol=1e-11)
        normal = core.execute(m, plan, OUT/pool/"hold"/name, 40, .05)
        row["adverse"] = core.replay(m, plan, 2021, 100000, 40, "adverse", execution="directional")
        row["turnover"] = normal["turnover"]
        row["fills"] = normal["trades"]
        row["fees"] = normal["fees"]
        rows.append(row)
    pd.DataFrame(rows).to_csv(OUT/pool/"hold.csv", index=False)
    print("hold", pool, flush=True)


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=2) as executor:
        if "--hold" in sys.argv:
            list(executor.map(hold, "ABCDEF"))
            pd.concat([pd.read_csv(OUT/p/"hold.csv",dtype={"variant":str}) for p in "ABCDEF"]).to_csv(OUT/"hold.csv",index=False)
        elif "--cross" in sys.argv:
            list(executor.map(warm, "ABCDEF"))
            list(executor.map(cross, "ABCDEF"))
            pd.concat([pd.read_csv(OUT/p/"cross.csv") for p in "ABCDEF"]).to_csv(OUT/"cross.csv",index=False)
        else:
            list(executor.map(run, "ABCDEF"))
            aggregate()

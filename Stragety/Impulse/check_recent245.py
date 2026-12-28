# -*- coding: utf-8 -*-
# 离线核对 python Stragety/Impulse/check_recent245.py。V244、V245回放后执行，见V245.md。
# 校验每年新建账户的历史等待、空仓、实际命令、逐笔成交、年末现金与权益，拆分继承和重开的差额。
import pandas as pd

from block_reset_core import CAPITAL, CUTOFF
from capital_core import BASE
from execution_review_core import folder, get, verify
from main_data import ROOT
from selection_core import assemble_pool, market_cache
from supplement_report_core import equal

OUT = ROOT / "v245"


def audit(m, row):
    source = folder(row.pool, row.rule, row.age, row.rest)
    sub = OUT / source.relative_to(ROOT / "v244") / str(row.year)
    reference = get(source, "minutes").set_index("day")
    log = get(sub, "minutes").set_index("day")
    dates = m.days[(m.days.year >= row.year) & (m.days <= CUTOFF)].strftime("%Y-%m-%d").tolist()
    assert len(dates) == row.days and dates[0] == row.first
    daily, trades, _ = verify(m, row, directory=sub, first=row.first, sessions=row.days)
    assert list(log.index) == dates
    prior = reference.iloc[reference.index.get_loc(row.first)-1]
    assert prior.left == row.wait and log.initial.eq(row.wait).all()
    assert log.standby.tolist() == [max(0, row.wait-n) for n in range(1, row.days+1)]
    open_cash = daily.loc[daily.index < row.first_event]
    assert open_cash.cash.eq(CAPITAL).all() and open_cash.nav.eq(CAPITAL).all() and open_cash.targets.eq(0).all()
    assert trades.date.min() >= row.first_event
    expected = reference.loc[dates[row.wait]:CUTOFF]
    for key in ("picks", "mode", "left", "decide", "positive", "exposure"):
        pd.testing.assert_series_equal(log[key].iloc[row.wait:], expected[key], check_dtype=False, check_exact=True)
    bought = ((log["mode"] == "jump") & (log.left == 2)) | ((log["mode"] == "dip") & (log.left == 11))
    assert bought.sum() == row.events and log[bought].index[0] == row.first_event
    old = get(source, "daily").set_index("day")
    equal(old.at[CUTOFF, "cash"]/old.at[prior.name, "nav"]-1, row.prior)
    equal(daily.at[CUTOFF, "cash"]/CAPITAL-1, row.gain)
    history = []
    opening = CAPITAL
    for year, part in daily.groupby(daily.index.str[:4]):
        history.append(dict(pool=row.pool, rule=row.rule, age=row.age, rest=row.rest, launch=row.year,
                            year=year, opening=opening, end=part.nav.iloc[-1], gain=part.nav.iloc[-1]/opening-1,
                            missing=part.missing.sum(), stranded=part.stranded.sum()))
        opening = part.nav.iloc[-1]
    return history


def comparison(data):
    result = []
    assert not data.duplicated(["pool", "rule", "age", "rest", "year"]).any()
    for (year, rule, age, rest), chunk in data.groupby(["year", "rule", "age", "rest"]):
        assert set(chunk.pool) == {"original", "turn7"}
        assert chunk.first_event.nunique() == chunk.events.nunique() == 1
        a = chunk[chunk.pool == "original"].iloc[0]
        b = chunk[chunk.pool == "turn7"].iloc[0]
        result.append(dict(year=year, rule=rule, age=age, rest=rest, first_event=a.first_event, events=a.events,
                           original=a.cash, turn7=b.cash, lead=b.cash-a.cash, prior_gap=b.prior-a.prior,
                           new_gap=b.gain-a.gain, original_dd=a.dd, turn7_dd=b.dd, dd_delta=b.dd-a.dd,
                           both=b.cash>a.cash+1e-6 and b.dd<=a.dd+1e-10))
    assert len(result) == 24
    return pd.DataFrame(result)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    data = get(OUT, "risk")
    control = OUT / "audit"
    control.mkdir(exist_ok=True)
    members = pd.read_csv(BASE / "members.csv", dtype=str)
    combined = sorted(set(members.turn7.dropna()) | set(members.original.dropna()))
    assert len(combined) == 144
    cache, days = market_cache(combined, control)
    m = assemble_pool("union", combined, cache, days)
    reports = pd.DataFrame([y for row in data.itertuples() for y in audit(m, row)])
    assert len(reports) == 96
    pairs = comparison(data)
    reports.to_csv(OUT / "years.csv", index=False)
    pairs.to_csv(OUT / "pairs.csv", index=False)
    print(pairs.round(5).to_string(index=False))
    print("Orders", data.orders.sum(), "fills", data.fills.sum(), "late", data.late.sum())
